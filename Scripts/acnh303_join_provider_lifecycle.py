#!/usr/bin/env python3
"""Verify provider publication and inventory configuration factories and refresh edges."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/8a/00298af4.c":"9bf562ddc797a4495638b892aa926eb9d11bb024",
"derived/3.0.3/ghidra12.2/c/26/00232630.c":"c657b13b089022deb444d3c773dac3d43d82e1b1",
"derived/3.0.3/ghidra12.2/c/09/0023094c.c":"814535fc8833ffdc4609bb02362a196be4c2d687",
"derived/3.0.3/ghidra12.2/c/2d/00232d28.c":"131bc09bf716a87d91553a21b59f3938738805f3",
"derived/3.0.3/ghidra12.2/c/2d/00232d58.c":"a8e464ba799b8d0e3449b9d1ff9572a40f18df9e",
"derived/3.0.3/ghidra12.2/c/f2/0023f234.c":"63e1d7373f2fdf8b70c243c93dbc5d61a4d4cc20",
"derived/3.0.3/ghidra12.2/c/2c/00232c2c.c":"b17dd10782225eda010d337d96230d8d16a00abe",
"derived/3.0.3/ghidra12.2/c/2c/00232c24.c":"c3af30a1c6c318cbb8f1d9ee138b7ded9c80e64b"}
RANGES={0x198d10:(152,"e715293ebfae313b67e71c340ec8c447de51b0337dfc56823d1c36fa611f099b"),
0x132630:(120,"1f211f5ba314e17106dac7274ccebf60cd2b79237040f19fbb0b1350fb5c3d0f")}
CONFIGS={0:0x4748e20,1:0x4742100,2:0x47409c0}
OFFSETS=(0x1a8,0x1e8,0x238)
HELPERS={0x13094c:0x80,0x132d28:0x30,0x132d58:0x10,0x132c2c:0x10,0x132c24:0x10,0x132630:0x78,0x140d34:0x80,0x140b90:0x80}
CONTROLS={(0x13265c,0x140d34),(0x132678,0x140b90),(0x132684,0x140d34)}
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
    tables=[];targets=set(HELPERS)
    for mode,v in CONFIGS.items():
        slots=[]
        for off in OFFSETS:
            q=v+off;t=resolve(q);ok=isinstance(t,int) and start<=t<end and t%4==0
            if off==0x238 and not ok:raise ValueError("provider factory unresolved "+hex(q))
            if ok:targets.add(t)
            slots.append({"offset":hex(off),"slot":hex(q),"target":hex(t) if isinstance(t,int) else None,"raw":checked(q,8).hex(),"relocation":rel.get(q),"window":window(t,min(0x180,end-t)) if ok else []})
        tables.append({"mode":mode,"configuration_vptr":hex(v),"slots":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:edges.append({"site":hex(x),"target":hex(t)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("copy controls missing")
    for f,span in ((0x13094c,0x80),(0x132d28,0x30)):
        for t in (0x140b90,0x140d34):
            if not any(f<=x<f+span and target==t for x,target in actual):raise ValueError("refresh control missing "+hex(f))
    data={"schema":"acnh303-join-provider-lifecycle-v1","source_blobs":SOURCES,"verified_ranges":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"configuration_tables":tables,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"publication":window(0x198d10,152),"runtime_verified":False,"production_eligible":False,"limits":"Static provider creation and refresh candidates; no proof of returned provider VPtr, complete function boundaries, request generation, identity equality, or arrival. No live data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_PROVIDER_LIFECYCLE",json.dumps({"sources":len(SOURCES),"ranges":len(RANGES),"slots":sum(len(t["slots"]) for t in tables),"edges":len(edges)}))
if __name__=="__main__":main()
