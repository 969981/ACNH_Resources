#!/usr/bin/env python3
"""R15E: three-room source inventory and native asset extraction.
No substitute meshes, runtime material selection or world coordinate claims.
"""
import argparse, collections, hashlib, json, re, struct, subprocess
from pathlib import Path
from acnh303_media_l3 import find_leaf,NCA
from room_r14h_support_geometry import decode
from acnh303_round24_real_skeleton import read_model_leaf
from room_r14e_metadata_geometry import inspect
PINS={"VillagerRoomCore.v2-static.json":"aae7ba7c12c8e0e6b0ff9e8524bfb23ba3c5e9e1d873d011c402bc80c1de6bcb","FurniturePlacementCore.v1.json":"9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2"}
PILOTS=("ant00","cat23","squ17")
PREFIX=NCA+"/1/Model/"
SUFFIX=".Nin_NX_NVN.zs"
VAR=re.compile(r"(?:(?:Re)?(?:Body|Pattern|Color|Fabric)\d+)(?:[_A-Za-z0-9]*)?")
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def load(p):
    b=p.read_bytes();assert sha(b)==PINS[p.name],p;return json.loads(b)
def inventory(inputs,out):
    rooms=load(inputs/"VillagerRoomCore.v2-static.json")
    byid={r["item_id"]:r for r in load(inputs/"FurniturePlacementCore.v1.json")}
    pilots=[];names=set()
    for room in rooms:
        if room["npc"] not in PILOTS:continue
        raw=next(iter(room["raw"]["NpcRoom"].values()))
        # Identity is exact packed ID; field interpretation inferred from item names.
        surfaces={k:{"id":raw[h]["5bc12308"],"model":byid[raw[h]["5bc12308"]]["model"],"source_field":h} for k,h in (("floor","bc0eb310"),("wall","3503db35"))}
        rows=[dict(ordinal=p["ordinal"],item_id=p["item_id"],model=p["model"],layer=p["layer"],packed_item_hex=p["packed_item_hex"],rotation=p["rotation"],free_param_u32=p["free_param_u32"]) for p in room["placements"] if not p["is_room_marker"]]
        names.update(r["model"] for r in rows)
        pilots.append(dict(npc=room["npc"],placements=rows,surfaces=surfaces))
    assert sum(len(r["placements"]) for r in pilots)==43 and len(names)==41
    surfaces={s["model"] for r in pilots for s in r["surfaces"].values()};assert len(surfaces)==6
    targets=names|surfaces|{"RoomMdlFloor6x6","RoomMdlWall","RoomMdlEntranceNml2m"}
    tree={}
    for line in subprocess.check_output(["git","ls-tree","-r","HEAD","--",PREFIX],text=True).splitlines():
        meta,path=line.split("\t",1)
        if path.endswith(SUFFIX):tree[path[len(PREFIX):-len(SUFFIX)]]=(path,meta.split()[2])
    records=[]
    for name in sorted(targets):
        hits=[]
        for stem,(path,blob) in tree.items():
            tail=stem[len(name):]
            if stem==name or (stem.startswith(name) and (VAR.fullmatch(tail) or tail.startswith("_"))):
                hits.append(dict(stem=stem,path=path,git_blob=blob,role="base" if stem==name else "variant_candidate"))
        records.append(dict(model=name,kind="placement" if name in names else "surface" if name in surfaces else "shell_candidate",sources=sorted(hits,key=lambda r:r["path"])))
    save(out/"pilot_rooms.json",pilots);save(out/"asset_inventory.json",records)
    return records
def audit(inputs,out):
    rec=inventory(inputs,out);rawdir=out/"raw";rawdir.mkdir(exist_ok=True);results=[]
    for r in rec:
        for s in r["sources"]:
            p=Path(s["path"]);b=p.read_bytes();assert hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()==s["git_blob"],p
            result=dict(model=r["model"],kind=r["kind"],**s,source_sha256=sha(b),leaves=[])
            for j,l in enumerate(find_leaf(b,s["path"])):
                if l["format"]=="bntx":
                    t=l["data"];assert t[:4]==b"BNTX" and struct.unpack_from("<I",t,0x1c)[0]==len(t)
                    q=rawdir/(s["stem"]+"-"+str(j)+".bntx");q.write_bytes(t)
                    result["leaves"].append(dict(format="bntx",member=l["source_member"],origin_type=l.get("origin_type"),bntx=dict(file=q.name,sha256=sha(t),size=len(t))))
                    continue
                if l["format"]!="bfres":
                    result["leaves"].append(dict(format=l["format"],member=l["source_member"],sha256=sha(l["data"]),size=len(l["data"])))
                    continue
                f=l["data"];name=s["stem"]+"-"+str(j);dest=rawdir/(name+".bfres");dest.write_bytes(f)
                m=dict(format="bfres",file=dest.name,sha256=sha(f),member=l["source_member"])
                try:
                    info=inspect(f);m["fres_metadata"]=info
                    if info["model_count"]:
                        try:m["skeleton"]=read_model_leaf(f,l["source_member"])
                        except Exception as e:m["skeleton_error"]=str(e)
                        try:
                            shapes,parts=decode(f);m["geometry"]=shapes
                            # Raw vertex decoding alone is not rest-pose rendering.
                        except Exception as e:m["geometry_error"]=str(e)
                except Exception as e:m["metadata_error"]=str(e)
                ep=struct.unpack_from("<Q",f,0xb8)[0]
                if ep and ep+16<=len(f):
                    off,n=struct.unpack_from("<QQ",f,ep)
                    if off+n<=len(f) and f[off:off+4]==b"BNTX":
                        t=f[off:off+n];assert struct.unpack_from("<I",t,0x1c)[0]==len(t)
                        q=rawdir/(name+".bntx");q.write_bytes(t);m["bntx"]=dict(file=q.name,sha256=sha(t),size=len(t))
                result["leaves"].append(m)
            results.append(result)
    save(out/"asset_evidence.json",results)
    report=dict(targets=len(rec),placement_targets=41,surface_targets=6,shell_targets=3,base_found=sum(any(s["role"]=="base" for s in r["sources"]) for r in rec),missing=[r["model"] for r in rec if not r["sources"]],sources=len(results),fres_leaves=sum(m["format"]=="bfres" for r in results for m in r["leaves"]),bntx=sum("bntx" in m for r in results for m in r["leaves"]),geometry_raw_decoded=sum("geometry" in m for r in results for m in r["leaves"]),runtime_verified=False)
    save(out/"report.json",report);print(json.dumps(report))
    assert report["fres_leaves"]>0
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["prepare","audit"]);p.add_argument("--inputs",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if a.mode=="prepare":
        for path in sorted({s["path"] for r in inventory(a.inputs,a.out) for s in r["sources"]}):print("/"+path)
    else:audit(a.inputs,a.out)
