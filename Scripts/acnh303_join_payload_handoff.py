#!/usr/bin/env python3
"""Pin owner handoff call sites and extract actual wrapper/leaf virtual dispatch."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x3773e24:(20,"58d9cda5fde16ee61b97af6b6af454cf3f0a4e20daf686f55f98a1e45a46ef54"),
0x3778f04:(20,"fab0acfdb1782e5869b011806e59efa4e399ab4e77595dfe28f85d5c05424cbf"),
0x3781a2c:(20,"6329c1b222a20f9f3bc215b394fd4d09d91725de4c3444b023280d5cdf5aaf15")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/a4/0387a470.c":"70255daa8ecb554112484ef449c6e162757b5e65",
"derived/3.0.3/ghidra12.2/c/a9/0029a934.c":"59b8d1d89bf1229c0673f899d683fa05cdba4e8e",
"derived/3.0.3/ghidra12.2/c/38/002938cc.c":"96f37a945647334c2ead59fbc3b0ff3039ca485d",
"derived/3.0.3/ghidra12.2/c/bd/002cbdf0.c":"a28596d0b7d587ef9df171e1477ed5442a552266",
"derived/3.0.3/ghidra12.2/c/46/002446f8.c":"9dc669c206eb949f23cc15bd2cc0aceddc30e282",
"derived/3.0.3/ghidra12.2/c/d6/0022d674.c":"7714f13f9aece28cc91235036281176e46d8f293"}
# Ghidra constructor exports install GOT target +0x10 or direct address point.
WRAPPERS=[(1,0x4ace3a8,None,0x1cbdf0),(0,0x4acd540,None,0x1446f8),(2,None,0x4740970,0x12d674)]
CONTROLS={(0x3773e34,0x377a470),(0x3778f14,0x377a470),(0x3781a3c,0x377a470)}
HELPERS={0x377a470:"handoff",0x19a934:"submit_gate",0x1938cc:"lower_dispatch",0x1cbdf0:"wrapper1_ctor",0x1446f8:"wrapper0_ctor",0x12d674:"wrapper2_ctor",0x209f4c:"leaf1_ctor",0x14cf50:"leaf0_ctor",0x140814:"leaf2_ctor"}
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
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("handoff drift "+hex(x))
    tables=[];targets=set(HELPERS)
    for typ,got,direct,ctor in WRAPPERS:
        v=direct if got is None else resolve(got)
        if not isinstance(v,int):raise ValueError("wrapper GOT unresolved")
        if got is not None:v+=0x10
        slots=[]
        for off in range(0,0x40,8):
            q=v+off;t=resolve(q)
            ok=isinstance(t,int) and start<=t<end and t%4==0
            slots.append({"offset":hex(off),"slot":hex(q),"raw":checked(q,8).hex(),"target":hex(t) if isinstance(t,int) else None,"window":window(t,0x80) if ok else []})
            if ok:targets.add(t)
            if off==0x10 and not ok:raise ValueError("wrapper +10 unresolved")
        tables.append({"type":typ,"got":hex(got) if got is not None else None,"address_point":hex(v),"ctor":hex(ctor),"slots":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            lo=max(start,x-0x20);hi=min(end,x+0x40)
            edges.append({"site":hex(x),"target":hex(t),"window":window(lo,hi-lo)})
    if not CONTROLS<={(int(e["site"],16),int(e["target"],16)) for e in edges}:raise ValueError("handoff controls missing")
    data={"schema":"acnh303-join-payload-handoff-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"source_blobs":SOURCES,"wrapper_tables":tables,"direct_edges":edges,"helper_windows":{name:window(x,0x180) for x,name in HELPERS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Wrapper vptr identities from pinned constructors; bounded windows and static call edges only. Downstream receiver +60 and returned leaf +18 dynamic binding remain open. No live identity data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_PAYLOAD_HANDOFF",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"tables":len(tables),"edges":len(edges)}))
if __name__=="__main__":main()
