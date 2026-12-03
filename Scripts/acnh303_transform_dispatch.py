#!/usr/bin/env python3
"""Resolve registered transform object's address point and inspect dispatch targets."""
import argparse,json,struct,hashlib
from pathlib import Path
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    def window(x,n):
        if not start<=x<end:return []
        n=min(n,end-x)
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"op":i.mnemonic,"args":i.op_str} for i in cs.disasm(b,x)]
    ctor=window(0x1471c0,0xbc);by={int(i["rva"],16):i for i in ctor}
    for q,op,args in [(0x147230,"mov","x1, x19"),(0x14723c,"ldr","x0, [x8]"),(0x147240,"bl","#0x15048c"),(0x14720c,"str","x8, [x19]")]:
        if (by[q]["op"],by[q]["args"])!=(op,args):raise ValueError("constructor drift "+hex(q))
    if resolve(0x4acba10)!=0x4b603b8:raise ValueError("root drift")
    tables={}
    for label,got in [("concrete",0x4acd570),("base",0x4acd928)]:
        v=resolve(got)
        if not isinstance(v,int):raise ValueError("unresolved vtable GOT "+label)
        vp=v+0x10
        slots={hex(k):hex(t) for k in range(0,0x1e8,8) if isinstance(t:=resolve(vp+k),int) and start<=t<end}
        tables[label]={"got":hex(got),"address_point":hex(vp),"slots":slots}
    wanted=(0x98,0xa8,0xf0,0x160,0x168,0x1e0)
    concrete=tables["concrete"]["slots"]
    if any(hex(k) not in concrete for k in wanted):raise ValueError("concrete dispatch unresolved")
    targets={0x1471c0,0x15048c,0x1504c0,0x157414,0x14727c}
    calls=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        x=start+i*4;t=x+4*sx(w&0x3ffffff,26)
        if t in targets:calls.append({"site":hex(x),"target":hex(t),"window":window(max(start,x-0x80),0x180)})
    if not any(r["site"]=="0x147240" and r["target"]=="0x15048c" for r in calls):raise ValueError("registration call absent")
    native={0x1471c0:0xbc,0x15048c:0x34,0x1504c0:0x40,0x14727c:0x98,0x157414:0x260}
    for k in wanted:native.setdefault(int(concrete[hex(k)],16),0x240)
    data={"schema":"acnh303-transform-dispatch-v1","tables":tables,"selected":{hex(k):concrete[hex(k)] for k in wanted},"calls":calls,"native":{hex(q):window(q,n) for q,n in native.items()},"runtime_verified":False,"production_eligible":False,"limits":"Construction-time table and registration receiver established by static evidence; runtime vptr replacement, exact allocation and algorithm semantics not assumed. Bounded windows may cross functions."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_TRANSFORM_DISPATCH",json.dumps({"concrete":tables["concrete"]["address_point"],"base":tables["base"]["address_point"],"selected":data["selected"],"calls":len(calls)}))
if __name__=="__main__":main()
