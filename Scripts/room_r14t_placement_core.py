#!/usr/bin/env python3
"""R14T static placement catalog. Explicit ordinary-instance profile; no live height claims."""
import argparse,csv,collections,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
import acnh303_r100_nso_decode as dec
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from room_r14r_support_2d import occupied,support_rect,wall_project,wall_unproject
BASE=0x100000
NCA=Path("e10617820db06889e1638499478da0de_NCA/1/Bcsv")
def sha(b):return hashlib.sha256(b).hexdigest()
def read_csv(p):
    with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def f32(x):return struct.unpack("<f",struct.pack("<f",x))[0]
def wall_origin(t,b):
    x,z,X,Z=b
    if x>X or z>Z:raise ValueError("invalid inclusive bounds")
    a,c,A,C=f32(x*5),f32(z*5),f32(X*5+5),f32(Z*5+5)
    if t==2:return a,40.,c
    if t==3:return a,40.,C
    if t==4:return A,40.,f32(C-.01)
    if t==5:return f32(A-.01),40.,c
    return 0.,0.,0.
def independent_cells(w,d,rot,kind,sz):
    # Construct base cells then rotate inside the occupancy grid.
    if kind in (1,5):cells={(x,z) for x in range(w) for z in range(d)}
    elif kind==2:cells={(x,z) for x in range(w//2) for z in range(d)}
    elif kind==3:cells={(x,z) for x in range(w-w//2,w) for z in range(d)}
    elif kind==4:cells={(x,z) for x in range(w) for z in range(d-d//2,d)}
    elif kind==6:return {(1,1),(1,2),(2,1),(2,2)} if sz==2 else set()
    else:return set()
    for _ in range(rot):
        cells={(d-1-z,x) for x,z in cells};w,d=d,w
    return cells
def main(root,enumdir,out):
    out.mkdir(parents=True,exist_ok=True)
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root);es=parse_elf(elf)
    assert min(s["vaddr"] for s in es)&~0xfff==0
    def read(va,n):
        b=raw(va-BASE,n);assert len(b)==n and get_bytes_va(elf,es,va-BASE,n)==b
        return b
    def ptr(va):
        r=rel[va-BASE];assert r["type"]=="RELR" and r["symbol"]==0
        b=read(va,8);assert int.from_bytes(b,"little")==r["addend"]
        return r["addend"]+BASE
    def cstr(va):
        b=bytearray()
        for j in range(256):
            v=read(va+j,1)
            if v==b"\0":return b.decode("utf8")
            b.extend(v)
        raise ValueError("unterminated")
    p=root/"UnPack/1/Bcsv";kind=read_csv(p/"ItemKind.csv");size=read_csv(p/"ItemSize.csv")
    assert len(kind)==189 and len(size)==28
    kraw=(root/NCA/"ItemKind.bcsv").read_bytes();sraw=(root/NCA/"ItemSize.bcsv").read_bytes()
    kmap={};kind_table=ptr(0x04bb8f90)+0x830
    for i,r in enumerate(kind):
        assert int(r["_row_index"])==i
        o=int(r["_row_offset_raw"]);d=kraw[o:o+152];assert len(d)==152
        name=r["hash_87BF00E8"]
        assert name==cstr(ptr(kind_table+i*8))==d[53:85].split(b"\0",1)[0].decode("ascii")
        can=int(r["hash_90BC0855"]);special=int(r["hash_D223F25C"])
        assert d[36]==can and d[42]==special and can in (0,1) and special in (0,1)
        kmap[zlib.crc32(name.encode())]=(i,name,can,special,sha(d))
    assert len(kmap)==189
    labels=json.loads((enumdir/"enum_tables.json").read_text("utf8"))
    for i,r in enumerate(size):
        assert int(r["_row_index"])==i and r["hash_87BF00E8"]==labels["size_flag1"][i]["label"]
        o=int(r["_row_offset_raw"]);d=sraw[o:o+80];assert len(d)==80
        assert d[14]==int(r["hash_16B8F524"]) and d[15]==int(r["hash_BCB13DAF"])
    items=json.loads((enumdir/"item_enum.json").read_text("utf8"))
    support=json.loads((enumdir/"support_enum.json").read_text("utf8"))
    params=read_csv(p/"ItemParam.csv");b=(root/NCA/"ItemParam.bcsv").read_bytes()
    assert sha(b)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert len(items)==len(params)==11178
    outrows=[];byid={};checks=0;excluded=collections.Counter()
    for i,r in zip(items,params):
        o=int(r["_row_offset_raw"]);d=b[o:o+548]
        ident=int(r["hash_54706054"]);kc=int(r["hash_5270EB75"])
        assert i["id"]==ident and i["row"]==int(r["_row_index"]) and int.from_bytes(d[112:116],"little")==kc
        assert i["place_exact"] and i["size_exact"]
        ki,kn,can,special,ks=kmap[kc];sz=i["size_enum"];k=i["place_enum"];q=size[sz]
        w,h=int(q["hash_16B8F524"]),int(q["hash_BCB13DAF"])
        # Restrict exact ordinary-profile inference to ordinary Ftr kind, no special flag,
        # no known hardcoded override, flags byte 0 and valid row.
        ordinary=ki==0 and special==0 and ident!=0x396b and can==1
        rm=(1 if k in (10,11,12) else 3 if k==13 else 2 if k==14 else 0) if ordinary else None
        profile=dict(instance_flags_byte=0,valid_row=True,kind_can_ftr=bool(can),eligible_01ae59b0=bool(can),
                     ordinary_profile=ordinary,rotation_mode=rm)
        occ=None;rects=None
        if rm is not None:occ=[list(occupied(w,h,r,rm)) for r in range(4)]
        if 1<=k<=6:
            if ordinary:
                rects=[]
                for r in range(4):
                    rect=support_rect(w,h,r,k,eligible=True,rotation_mode=rm,size_enum=sz)
                    if rect is None:rects.append(None);continue
                    x,z,X,Z=rect;W,H=occ[r]
                    assert 0<=x<=X<W and 0<=z<=Z<H,(ident,r,rect,occ[r])
                    # For odd dimensions original half-selection is floor-sized;
                    # independent rotation check only on even split dimension.
                    if (k in (1,5,6) or (k in (2,3) and w%2==0) or (k==4 and h%2==0)):
                        cell={(a,c) for a in range(x,X+1) for c in range(z,Z+1)}
                        assert cell==independent_cells(w,h,r,k,sz),(ident,r,k,cell,independent_cells(w,h,r,k,sz))
                        checks+=1
                    rects.append(list(rect))
            else:excluded[kn]+=1
        row=dict(item_id=ident,model=i["name"],itemparam_row=i["row"],itemparam_sha256=sha(d),kind_enum=ki,kind_label=kn,kind_row_sha256=ks,
            place_enum=k,place_label=i["place_label"],size_enum=sz,size_label=i["size_label"],size_config_id=int(q["hash_54706054"]),half_cells=[w,h],
            ordinary_instance_profile=profile,occupancy_by_rotation=occ,support_rect_by_rotation=rects,native_support_height=None,runtime_verified=False)
        assert ident not in byid;byid[ident]=row;outrows.append(row)
    pilot=[dict(model=m["model"],placement=byid[m["items"][0]["id"]] if len(m["items"])==1 else None) for m in support]
    wall_checks=0
    for bounds in [(0,0,15,15),(-3,2,7,10),(11,12,11,12)]:
        for t in (2,3,4,5):
            x,y,z=wall_origin(t,bounds);assert y==40
            for u in (0,2.5,20,65):
                px,pz=wall_unproject(t,u,x,z,bounds[0],bounds[1])
                assert abs(wall_project(t,px,pz,x,z,bounds[0],bounds[1])-u)<1e-6
                wall_checks+=1
    def save(name,o):(out/name).write_text(json.dumps(o,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")
    save("FurniturePlacementCore.v1.json",outrows);save("FurnitureSupportCore.v1-static.json",pilot)
    db=sqlite3.connect(out/"FurniturePlacementCore.v1.sqlite3")
    db.executescript("CREATE TABLE placement(item_id INTEGER PRIMARY KEY,model TEXT,kind_enum INTEGER,place_enum INTEGER,size_enum INTEGER,can_ftr INTEGER,ordinary_profile INTEGER,record_json TEXT NOT NULL); CREATE INDEX placement_kind ON placement(kind_enum,place_enum);")
    db.executemany("INSERT INTO placement VALUES(?,?,?,?,?,?,?,?)",[(r["item_id"],r["model"],r["kind_enum"],r["place_enum"],r["size_enum"],int(r["ordinary_instance_profile"]["kind_can_ftr"]),int(r["ordinary_instance_profile"]["ordinary_profile"]),json.dumps(r,separators=(",",":"))) for r in outrows]);db.commit()
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert db.execute("SELECT COUNT(*) FROM placement").fetchone()[0]==11178;db.close()
    def count_rect(r):return sum(x is not None for x in (r["support_rect_by_rotation"] or []))
    report=dict(items=len(outrows),kinds=len(kmap),sizes=len(size),can_ftr_count=sum(r["ordinary_instance_profile"]["kind_can_ftr"] for r in outrows),
        ordinary_profile_count=sum(r["ordinary_instance_profile"]["ordinary_profile"] for r in outrows),
        support_type_count=sum(1<=r["place_enum"]<=6 for r in outrows),support_rect_items=sum(count_rect(r)>0 for r in outrows),
        support_rect_rotations=sum(count_rect(r) for r in outrows),pilot_unique=sum(m["placement"] is not None for m in pilot),
        pilot_rect_items=sum(m["placement"] is not None and count_rect(m["placement"])>0 for m in pilot),
        pilot_rect_rotations=sum(count_rect(m["placement"]) for m in pilot if m["placement"] is not None),excluded_support_kinds=dict(excluded),
        support_independent_cell_checks=checks,wall_roundtrips=wall_checks,kind_bcsv_sha256=sha(kraw),size_bcsv_sha256=sha(sraw),
        native_support_height_verified=0,runtime_verified=False)
    save("report.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--enumdir",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.enumdir.resolve(),a.out.resolve())
