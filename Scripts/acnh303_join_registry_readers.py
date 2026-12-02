#!/usr/bin/env python3
"""Verify registry factories and classify read-side status methods; inventory payload access candidates."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x377e994:(144,"4eb69ddc03cc86d52e633bc5df55af228319c5780b699fa236d4b66ce7ab92c2"),
0x377ea24:(144,"fca97ea3df749c7d2165c33ba250ca80628552f9fbad3674b7486c096285c97d"),
0x377eab4:(144,"7a95490e3d29d60b60fcf8218e2428cb6fe172a25eddd093da410950ce587c58"),
0x3774084:(164,"091101eab14c9cebcde3ebafc748eb495851c47a85ca3ae2979b7b2d363db6e3"),
0x3774128:(164,"266cd3b5c56de9e70c5ab3c1a2c81cca4947b3f7d623a26297d29e94c0e6b4b3"),
0x377581c:(16,"2b98cd0abc7b7e5c3a95bef60f91b35cd601796fa2cfa923c19dcf9d68c37032"),
0x3779090:(144,"007ea5e5ca749e40484d88ee1f26f503f0e77190dd265675fbbdb2ad6b62f366"),
0x3779120:(144,"c03a0df74069780c807625daeaf2a3532f336c663e4141cf29c636ba2e4bf652"),
0x3779908:(16,"0e3d58b685fcfc0199b0e058b2da3f489b4658b4f92e7f2a2241d32b3836be81"),
0x3781da8:(164,"fa1c5126c99f1c362d0470c1d1940bd5c5e9fb20949d4991b306b4ab723d7790"),
0x3781e4c:(144,"93b17f561b529e95d02b0e657d953a5aeda599c0eb149fd216188edc59bf9297"),
0x3781f88:(16,"fef365c0bc4fc2a7125c76b043731b21a4eac2b48913df238705bf3a1b1fd830")}
SLOTS={0x4a606f8:0x377e994,0x4a60700:0x377ea24,0x4a60708:0x377eab4,
0x4a601b0:0x3774084,0x4a601b8:0x3774128,0x4a601c0:0x377581c,
0x4a603f8:0x3779090,0x4a60400:0x3779120,0x4a60408:0x3779908,
0x4a609b0:0x3781da8,0x4a609b8:0x3781e4c,0x4a609c0:0x3781f88}
SOURCES={"derived/3.0.3/ghidra12.2/c/a7/0387a7d0.c":"d571297a321eddac7f6a2c805937cc36bc1c25fb",
"derived/3.0.3/ghidra12.2/c/a6/0387a6b0.c":"56b1931f528dba5ac1a42c3974e2b6dcd6ea1312",
"derived/3.0.3/ghidra12.2/c/b2/0029b264.c":"5b316019fd9e90064d23ee500b0994108f19ca0d"}
OFFSETS={0x5130,0x5180,0x5bec,0x5d5c,0x20d8,0x20e0,0x2110,0x2310,0x6438,0x6440,0x649c,0x661c}
HELPERS={0x377a7d0,0x377a6b0,0x19b264}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    for path,h in SOURCES.items():
        b=(a.root/path).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=h:raise ValueError("source drift "+path)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    for q,t in SLOTS.items():
        if resolve(q)!=t:raise ValueError("slot drift "+hex(q))
    targets=set(SLOTS.values())|HELPERS
    edges=[];candidates=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            d=w&0x3ffffff
            if d&0x2000000:d-=0x4000000
            t=x+d*4
            if t in targets:edges.append({"site":hex(x),"target":hex(t)})
        # Exact unsigned immediate load/store or ADD offset candidates only.
        # No receiver provenance implied; split ADD sequences not covered.
        if w&0xff000000==0x91000000:
            off=((w>>10)&0xfff)<<(12 if w&(1<<22) else 0);kind="ADD"
        elif w&0x3b000000==0x39000000 and not (w&(1<<26)):
            off=((w>>10)&0xfff)<<(w>>30);kind="unsigned_memory"
        else:continue
        if off in OFFSETS:
            candidates.append({"site":hex(x),"offset":hex(off),"kind":kind,"base_reg":(w>>5)&31,"word":hex(w)})
    # Limit full disassembly to positive factory/status windows; record all candidate RVAs.
    data={"schema":"acnh303-join-registry-readers-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"verified_slots":len(SLOTS),"source_blobs":SOURCES,"direct_edges":edges,"payload_offset_candidates":candidates,"helper_windows":{hex(x):window(x,0x180) for x in sorted(HELPERS)},"runtime_verified":False,"production_eligible":False,"limits":"Exact offset candidates are not confirmed payload consumers. No proof of runtime lifetime or identity equality; no live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_REGISTRY_READERS",json.dumps({"ranges":len(RANGES),"slots":len(SLOTS),"sources":len(SOURCES),"edges":len(edges),"candidates":len(candidates)}))
if __name__=="__main__":main()
