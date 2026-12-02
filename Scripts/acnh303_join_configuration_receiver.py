#!/usr/bin/env python3
"""Pin configuration input provenance and extract the actual configuration +1C8 methods."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x198f54:(32,"715899a629b91f5d819088d8f87ceccce2c87d29c907bf04f7fd66b29509e84d"),
0x377a040:(44,"05672bbc15e7b29e227be70566c9bef24505cf40e37107a9939fcab9a0150c58"),
0x3773af8:(48,"01c21e8f275b3706c41e26cd96064f2c2520c9966aadf009f1dd7c8d3c5ef19e"),
0x3778bfc:(20,"eda951faa03120a23c319a04551f3e33237f940708d509f39e94478e612cfab4"),
0x37817f4:(24,"24e55d3a1f44e0799f200a0df8887d4231a5bf3cd5e67a3d00983fb2a52e205f")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/27/038727a0.c":"b2b694d2ce0354bea7e0676349735f215cf10ef9",
"derived/3.0.3/ghidra12.2/c/83/03878390.c":"d8d10d2f470721c3fa24834c667458d4028b794b",
"derived/3.0.3/ghidra12.2/c/12/038812e0.c":"2953deef934fd36f7b2e093ada4a7f5a1eba844b",
"derived/3.0.3/ghidra12.2/c/ed/002ced00.c":"d86eef3c46c44ee57d3a6eb2c997b462dcce6544",
"derived/3.0.3/ghidra12.2/c/48/00244844.c":"c01d1e52a026569face063af11509b72d979708b",
"derived/3.0.3/ghidra12.2/c/d6/0022d6f4.c":"c90853441a4bb8f64d517468892a3ae33326bbc0"}
CONFIGS=[(0,0x37727a0,0x400,0x1ced00,0x4748e20),(1,0x37812e0,0x40,0x144844,0x4742100),(2,0x3778390,0x268,0x12d6f4,0x47409c0)]
OFFSETS=[0x1b0,0x1b8,0x1c0,0x1c8,0x1d0,0x1d8,0x240]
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
    tables=[];targets={0x377a040,0x198af4}
    for mode,owner,off,ctor,v in CONFIGS:
        slots=[]
        for o in OFFSETS:
            t=resolve(v+o)
            ok=isinstance(t,int) and start<=t<end and t%4==0
            if o==0x1c8 and not ok:raise ValueError("configuration +1c8 unresolved")
            if ok:targets.add(t)
            slots.append({"offset":hex(o),"slot":hex(v+o),"target":hex(t) if isinstance(t,int) else None,"window":window(t,min(0x180,end-t)) if ok else []})
        targets.add(ctor)
        tables.append({"mode":mode,"owner_ctor":hex(owner),"configuration_offset":hex(off),"configuration_ctor":hex(ctor),"vptr_from_source":hex(v),"ctor_window":window(ctor,0x40),"slots":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            lo=max(start,x-0x30);hi=min(end,x+0x40)
            edges.append({"site":hex(x),"target":hex(t),"window":window(lo,hi-lo)})
    controls={(0x3773b24,0x377a040),(0x3778c0c,0x377a040),(0x3781808,0x377a040),(0x377a0bc,0x198af4)}
    if not controls<={(int(e["site"],16),int(e["target"],16)) for e in edges}:raise ValueError("configuration edges missing")
    data={"schema":"acnh303-join-configuration-receiver-v1","source_blobs":SOURCES,"range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"tables":tables,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"runtime_verified":False,"production_eligible":False,"limits":"Source-backed constructor VPtr candidates and relocated bounded method windows. Actual receiver +60 and runtime identity/lifetime remain unproved. No live data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_CONFIGURATION_RECEIVER",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"tables":len(tables),"slots":sum(len(t["slots"]) for t in tables),"edges":len(edges)}))
if __name__=="__main__":main()
