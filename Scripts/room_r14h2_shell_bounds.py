#!/usr/bin/env python3
"""R14H2 raw shell and rejected geometry evidence. No room dimension/runtime mapping claim."""
import hashlib,json,struct,subprocess
from pathlib import Path
from acnh303_media_l3 import find_leaf,NCA
from room_r14h_support_geometry import decode
from acnh303_round24_real_skeleton import read_model_leaf
from acnh_formats import detect,decompress,parse_sarc,parse_bcsv

PIN={"RoomTexFloorPanel00":"04c88059633b851549ab3a3bf7cb8b2e4f180d1c","RoomTexWallMoss00":"2fbfc1aa2217f5b698d501c8e523f7144e30b550","RoomMdlFloor6x6":"56ffd5514f034f4eea5e984cbe60ac431bf7d0e1","RoomMdlWall":"5108af224f66c487a9e5ebd1632f1940bcd43cba"}
FAILED=["FtrFishHirame","FtrFishMaguro","FtrFishSuzuki","FtrWashingmachineDrum"]
PARAM={"RoomFloorParam":54,"RoomWallParam":164}
sha=lambda b:hashlib.sha256(b).hexdigest()
gitsha=lambda b:hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["prepare","audit"]);a=p.parse_args()
    out=Path("room-r14h2-output");out.mkdir(exist_ok=True)
    rows=[];candidates=[]
    for line in subprocess.check_output(["git","ls-tree","-r","HEAD","--",NCA+"/1/Model",NCA+"/1/Bcsv"],text=True).splitlines():
        h,path=line.split("\t",1);stem=Path(path).name.split(".")[0]
        if stem in PIN or stem in FAILED or stem in PARAM:
            rows.append({"name":stem,"path":path,"git_blob":h.split()[2]})
        elif stem.startswith(("RoomMdlFloor","RoomMdlWall","RoomTexWallMoss00","RoomTexFloorPanel00")):
            candidates.append({"name":stem,"path":path,"git_blob":h.split()[2]})
    if a.mode=="prepare":
        assert set(PIN)|set(FAILED)|set(PARAM)<=set(r["name"] for r in rows)
        save(out/"inventory.json",rows);save(out/"shell_candidates.json",candidates)
        print("\n".join("/"+r["path"] for r in rows));return
    d=out/"raw";d.mkdir(exist_ok=True)
    results=[]
    for row in rows:
        name=row["name"];raw=Path(row["path"]).read_bytes()
        assert gitsha(raw)==row["git_blob"]
        if name in PIN:assert row["git_blob"]==PIN[name]
        row.update(source_sha256=sha(raw),source_size=len(raw),runtime_verified=False,leaves=[])
        (d/(name+".source")).write_bytes(raw)
        for i,l in enumerate(find_leaf(raw,row["path"])):
            b=l["data"];fmt=l["format"];rec={"format":fmt,"member":l["source_member"],"sha256":sha(b),"size":len(b)}
            if fmt=="bcsv" and name in PARAM:
                meta,records=parse_bcsv(b)
                rec["source_row_index"]=PARAM[name];rec["source_record"]=records[PARAM[name]]
                rec["field_metadata"]=meta
            if fmt=="bfres":
                p=d/(name+"-"+str(i)+".bfres");p.write_bytes(b);rec["file"]=p.name
                rec["geometry_model_count"]=struct.unpack_from("<H",b,0xdc)[0]
                if rec["geometry_model_count"]:
                    try:rec["skeleton"]=read_model_leaf(b,l["source_member"])
                    except Exception as e:rec["skeleton_error"]=str(e)
                    rec["bbox_diagnostics"]=[]
                    try:rec["geometry"],_=decode(b,rec["bbox_diagnostics"])
                    except Exception as e:rec["geometry_error"]=str(e)
                ep=struct.unpack_from("<Q",b,0xb8)[0]
                if ep and ep+16<=len(b):
                    off,n=struct.unpack_from("<QQ",b,ep)
                    if off+n<=len(b) and b[off:off+4]==b"BNTX":
                        t=b[off:off+n]
                        assert struct.unpack_from("<I",t,0x1c)[0]==len(t)
                        q=d/(name+"-"+str(i)+".bntx");q.write_bytes(t)
                        rec["bntx"]={"file":q.name,"sha256":sha(t),"size":len(t)}
            row["leaves"].append(rec)
        results.append(row)
    save(out/"evidence.json",results)
    print("R14H2",json.dumps({"source_count":len(results),"bfres_count":sum(l["format"]=="bfres" for r in results for l in r["leaves"]),"bntx_count":sum("bntx" in l for r in results for l in r["leaves"]),"param_rows":[{"name":r["name"],"record":l.get("source_record")} for r in results for l in r["leaves"] if "source_record" in l],"bbox_diagnostics":[{"name":r["name"],"shapes":l.get("bbox_diagnostics"),"error":l.get("geometry_error")} for r in results if r["name"] in FAILED for l in r["leaves"] if l["format"]=="bfres"],"runtime_verified":False}))
if __name__=="__main__":main()
