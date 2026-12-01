#!/usr/bin/env python3
"""R14S2: recover enum labels from original relocation slots and reproduce static cache values."""
import argparse,csv,hashlib,json,re,zlib,collections
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
import acnh303_r100_nso_decode as dec
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
BASE=0x100000
def sha(b):return hashlib.sha256(b).hexdigest()
def main(root,out):
    out.mkdir(parents=True,exist_ok=True)
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root)
    es=parse_elf(elf);assert min(s["vaddr"] for s in es)&~0xfff==0
    def matched(va,n):
        b=raw(va-BASE,n);assert len(b)==n and get_bytes_va(elf,es,va-BASE,n)==b,hex(va)
        return b
    def ptr(va):
        r=rel[va-BASE];b=matched(va,8)
        assert r["type"]=="RELR" and r["symbol"]==0 and int.from_bytes(b,"little")==r["addend"]
        return r["addend"]+BASE
    def labels(va,n):
        rows=[]
        for i in range(n):
            p=ptr(va+i*8);b=bytearray()
            for j in range(256):
                c=matched(p+j,1)
                if c==b"\0":break
                b.extend(c)
            else:raise ValueError("unterminated label")
            rows.append(dict(index=i,slot_va=hex(va+i*8),string_va=hex(p),label=b.decode("utf8"),crc32=zlib.crc32(b)))
        assert len({r["crc32"] for r in rows})==n
        return rows
    tables={"place_flag1":labels(0x04a1e430,15),"place_flag0":labels(0x04a1e5c8,15),
            "size_flag1":labels(0x04a2c6c0,28),"size_flag0":labels(ptr(0x04bbfe50)+0x108,28)}
    p=root/"UnPack/1/Bcsv/ItemParam.csv";b=p.read_bytes()
    assert sha(b)=="ff4637555a07a649070b19677b3c633c853d3ada7c784bb4de4cf35ca5ba26f0"
    rom=(root/"e10617820db06889e1638499478da0de_NCA/1/Bcsv/ItemParam.bcsv").read_bytes()
    assert sha(rom)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    schema=json.loads((p.parent/"ItemParam.json").read_text("utf8"));cols={x["crc32"]:x["offset"] for x in schema["columns"]}
    flag=bool(rom[0xb]);suffix="flag1" if flag else "flag0"
    pmap={r["crc32"]:r for r in tables["place_"+suffix]};smap={r["crc32"]:r for r in tables["size_"+suffix]}
    names=json.loads(re.search(r"^SUPPORT = (\[.*\])$", (root/"Scripts/room_r14d_native_support.py").read_text("utf8"),re.M)[1])
    with p.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    assert len(rows)==11178
    items=[]
    for r in rows:
        ident=int(r["hash_54706054"]);off=int(r["_row_offset_raw"]);d=rom[off:off+548]
        assert len(d)==548 and int.from_bytes(d[cols["54706054"]:cols["54706054"]+2],"little")==ident
        vals={}
        for k in ("9DCEA17E","E06FB090"):
            v=int(r["hash_"+k]);assert int.from_bytes(d[cols[k]:cols[k]+4],"little")==v
            vals[k]=v
        pl=pmap.get(vals["9DCEA17E"]);sz=smap.get(vals["E06FB090"])
        items.append(dict(id=ident,name=r["hash_3FEBC642"],row=int(r["_row_index"]),place_crc=vals["9DCEA17E"],size_crc=vals["E06FB090"],place_enum=pl["index"] if pl else 0,place_label=pl["label"] if pl else None,size_enum=sz["index"] if sz else 0,size_label=sz["label"] if sz else None,place_exact=pl is not None,size_exact=sz is not None))
    support=[dict(model=n,items=[i for i in items if i["name"]==n]) for n in names]
    # Read actual size writer start (hash construction) and original wall jump bytes.
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    windows={}
    for va,n in [(0x01a7d9a8,0x1e8),(0x01a88720,0x4e0),(0x01a88c00,0x4e0),(0x01a8da80,0x5e0),(0x01a8e060,0x400)]:
        b=matched(va,n);windows[hex(va)]=[dict(va=hex(i.address),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str) for i in cs.disasm(b,va)]
    wall=matched(0x04175adf,4)
    def save(n,o):(out/n).write_text(json.dumps(o,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    save("enum_tables.json",tables);save("support_enum.json",support);save("item_enum.json",items);save("windows.json",windows)
    result=dict(bcsv_header=rom[:28].hex(),domain_flag=flag,selected_domain=suffix,place_exact=sum(i["place_exact"] for i in items),size_exact=sum(i["size_exact"] for i in items),support_unique=sum(len(m["items"])==1 for m in support),support_place_exact=sum(len(m["items"])==1 and m["items"][0]["place_exact"] for m in support),support_size_exact=sum(len(m["items"])==1 and m["items"][0]["size_exact"] for m in support),support_place_distribution=dict(collections.Counter(m["items"][0]["place_enum"] for m in support if len(m["items"])==1)),wall_jump_table=wall.hex(),wall_targets=[hex(0x0153edbc+x*4) for x in wall],runtime_verified=False,native_height_verified=0)
    save("report.json",result);print(json.dumps(result))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.out.resolve())
