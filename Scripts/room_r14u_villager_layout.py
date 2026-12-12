#!/usr/bin/env python3
"""R14U: extract hashed room BYML from original SARC and join static placement data."""
import argparse,csv,json,hashlib,collections,struct,sqlite3,zlib
from pathlib import Path
from acnh_formats import parse_sarc
PACK=Path("e10617820db06889e1638499478da0de_NCA/1/Pack/StaticParam.pack")
def sha(b):return hashlib.sha256(b).hexdigest()
def key(s):return "%08x"%zlib.crc32(s.encode())
def parse(b):
    assert b[:2] in (b"YB",b"BY")
    order="little" if b[:2]==b"YB" else "big";fmt="<" if order=="little" else ">"
    def read(p,n):
        if p<0 or p+n>len(b):raise ValueError(f"bounds {p:x}+{n}")
        return b[p:p+n]
    def u(p,n=4):return int.from_bytes(read(p,n),order)
    def strings(p):
        if not p:return []
        assert u(p,1)==0xc2
        return [b[p+u(p+4+4*i):].split(b"\0",1)[0].decode("utf8") for i in range(u(p+1,3))]
    names,ss=strings(u(4)),strings(u(8))
    def val(t,v,trail=()):
        if t in (0xc0,0xc1,0x20,0x21):
            assert v not in trail and len(trail)<64 and u(v,1)==t
            n=u(v+1,3);assert n<100000;tt=trail+(v,)
            if t==0xc0:
                p=(v+4+n+3)&~3
                return [val(u(v+4+i,1),u(p+4*i),tt) for i in range(n)]
            if t==0xc1:
                return {names[u(v+4+8*i,3)]:val(u(v+7+8*i,1),u(v+8+8*i),tt) for i in range(n)}
            stride=8 if t==0x20 else 12;ks=stride-4
            types=v+4+stride*n
            return {f"{u(v+4+stride*i,ks):0{ks*2}x}":val(u(types+i,1),u(v+4+stride*i+ks),tt) for i in range(n)}
        if t==0xd0:return bool(v)
        if t==0xd1:return struct.unpack(fmt+"i",v.to_bytes(4,order))[0]
        if t==0xd2:return struct.unpack(fmt+"f",v.to_bytes(4,order))[0]
        if t==0xd3:return v
        if t in (0xd4,0xd5,0xd6):return struct.unpack(fmt+{0xd4:"q",0xd5:"Q",0xd6:"d"}[t],read(v,8))[0]
        if t==0xa0:return ss[v]
        if t==0xff:return None
        raise ValueError(f"unsupported node {t:02x} value {v:x}")
    p=u(12);return val(u(p,1),p)
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")
def main(root,placement,out):
    out.mkdir(parents=True,exist_ok=True)
    data=(root/PACK).read_bytes();assert sha(data)=="4a3d6530d6430b6b967467f16784f91700a3cd8baad5f5b28fe3c6cfe4983298"
    manifest,members=parse_sarc(data);sources={}
    for name,b in members:
        if name.startswith(("Param/NpcRoom/","Param/NpcHouse/")) and name.endswith(".byml"):
            group=name.split("/")[1];stem=Path(name).stem.lower().removeprefix("npcnml")
            sources.setdefault((group,stem),[]).append((name,b))
    save(out/"member_manifest.json",[dict(path=n,sha256=sha(b),size=len(b),header=b[:24].hex()) for a in sources.values() for n,b in a])
    with (root/"UnPack/1/Bcsv/NmlNpcParam.csv").open(encoding="utf-8-sig",newline="") as f:
        ids=[r["hash_48EF0398"][6:].lower() for r in csv.DictReader(f)]
    assert len(ids)==len(set(ids))==417
    db=sqlite3.connect(placement);catalog={r[0]:json.loads(r[1]) for r in db.execute("SELECT item_id,record_json FROM placement")};db.close();assert len(catalog)==11178
    F=key("mFtrList[]");I=key("mItemSaveParam");P=key("mItemNameParam.u64");X=key("mUnitX.u8");Z=key("mUnitZ.u8");L=key("mLayer.u8")
    rooms=[];items=[];errors=[];layers=collections.Counter();join=collections.Counter()
    for npc in ids:
        r={"npc":npc,"source":{},"raw":{},"placements":[],"runtime_verified":False}
        for group in ("NpcHouse","NpcRoom"):
            found=sources.get((group,npc),[])
            if len(found)!=1:errors.append([npc,group,"missing_or_ambiguous",len(found)]);continue
            n,b=found[0];r["source"][group]={"path":n,"sha256":sha(b),"size":len(b)}
            try:r["raw"][group]=parse(b)
            except Exception as e:errors.append([npc,group,type(e).__name__,str(e),b[:64].hex()]);continue
        rootnode=r["raw"].get("NpcRoom",{})
        rr=next((v for k,v in rootnode.items() if int(k,16)==zlib.crc32(npc.encode())),None) if isinstance(rootnode,dict) else None
        for group,node in r["raw"].items():
            if not isinstance(node,dict) or len(node)!=1 or int(next(iter(node)),16)!=zlib.crc32(npc.encode()):errors.append([npc,group,"root_crc_mismatch"])
        if not isinstance(rr,dict) or not isinstance(rr.get(F),list):
            errors.append([npc,"NpcRoom","missing_native_root_or_furniture_list"]);rooms.append(r);continue
        for i,a in enumerate(rr[F]):
            try:
                packed=int(a[I][P])&0xffffffffffffffff;ident=packed&65535
                x,z,l=(int(a[k]) for k in (X,Z,L));flags=(packed>>16)&255
                row=catalog.get(ident);layers[l]+=1;join["matched" if row else "missing"]+=1
                p=dict(npc=npc,ordinal=i,item_id=ident,packed_item_hex=f"{packed:016x}",unit_x=x,unit_z=z,layer=l,system_param=flags,additional_param=(packed>>24)&255,free_param_u32=packed>>32,rotation=flags&3 if row and row["ordinary_instance_profile"]["kind_can_ftr"] else None,
                       model=row["model"] if row else None,place_enum=row["place_enum"] if row else None,size_enum=row["size_enum"] if row else None,half_cells=row["half_cells"] if row else None,occupancy=None,support_rect=None,parent_candidates=[],parent_verified=False,native_y=None,raw=a)
                # Restrict to normal furniture and the known relevant flag gates; preserve other instances.
                if row and row["ordinary_instance_profile"]["ordinary_profile"] and not flags&0x3c:
                    rot=flags&3;occ=row["occupancy_by_rotation"]
                    if occ:p["occupancy"]=occ[rot]
                    rs=row["support_rect_by_rotation"]
                    if rs and rs[rot]:
                        a0,b0,a1,b1=rs[rot];p["support_rect"]=[x+a0,z+b0,x+a1,z+b1]
                r["placements"].append(p);items.append(p)
            except Exception as e:errors.append([npc,"placement",i,type(e).__name__,str(e),a])
        for p in r["placements"]:
            if p["layer"]!=1 or not p["occupancy"]:continue
            x,z=p["unit_x"],p["unit_z"];w,d=p["occupancy"]
            for q in r["placements"]:
                if q["layer"]!=0 or not q["support_rect"]:continue
                a,b,c,e=q["support_rect"]
                if a<=x and b<=z and x+w-1<=c and z+d-1<=e:p["parent_candidates"].append(q["ordinal"])
        rooms.append(r)
    save(out/"VillagerRoomCore.v1.json",rooms);save(out/"placements.json",items);save(out/"errors.json",errors)
    def summary(r):
        p=r["placements"];return dict(npc=r["npc"],placements=len(p),layers=dict(collections.Counter(x["layer"] for x in p)),matched=sum(x["model"] is not None for x in p),upper=sum(x["layer"]==1 for x in p),upper_unique=sum(x["layer"]==1 and len(x["parent_candidates"])==1 for x in p),upper_ambiguous=sum(x["layer"]==1 and len(x["parent_candidates"])>1 for x in p))
    pilot=[summary(r) for r in rooms if r["npc"] in ("ant00","cat23","squ17")]
    save(out/"pilot.json",[r for r in rooms if r["npc"] in ("ant00","cat23","squ17")])
    report=dict(pack_sha256=sha(data),pack_members=len(manifest),house_source_members=sum(len(v) for (g,n),v in sources.items() if g=="NpcHouse"),room_source_members=sum(len(v) for (g,n),v in sources.items() if g=="NpcRoom"),villagers=len(rooms),house_parsed=sum("NpcHouse" in r["raw"] for r in rooms),room_parsed=sum("NpcRoom" in r["raw"] for r in rooms),placements=len(items),layer_counts=dict(layers),joins=dict(join),parent_unique_candidates=sum(x["layer"]==1 and len(x["parent_candidates"])==1 for x in items),parent_ambiguous=sum(x["layer"]==1 and len(x["parent_candidates"])>1 for x in items),errors=len(errors),pilot=pilot,runtime_verified=False)
    save(out/"report.json",report);print(json.dumps(report))
    assert report["room_parsed"]==417 and report["house_parsed"]==417 and not errors and items
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--placement",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.placement.resolve(),a.out.resolve())
