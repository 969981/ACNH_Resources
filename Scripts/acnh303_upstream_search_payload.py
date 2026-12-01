#!/usr/bin/env python3
"""Pin upstream search-record extraction paths and inspect candidate native virtual tables."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={0x3b0960c:(144,"53aca2ccedf26860f51ea47d3aa34284d623e592a513642e7cf263832b83ff03"),
0x3b0969c:(140,"b426e949fcdd81a29aa2145a264ba97c53b45acfbafbaff909b779184dc14676"),
0x3b09728:(172,"d116ded6527156168dc6c4f8966f8d056cd1ac0275d54a80eccfbee4407455c8")}
GOT={"mode0_constructor":0x4aceae8,"mode2_constructor":0x4acd4a0,"mode1_constructor":0x4acd5c8}
TARGETS={0x209f4c:"mode0_ctor",0x20a148:"mode0_copy",0x20a388:"mode0_byte_getter",0x140814:"mode2_ctor",0x140d14:"mode2_copy",0x14cf50:"mode1_ctor",0x14d5dc:"mode1_copy"}
CONTROLS={0x3b09610:0x209f4c,0x3b0961c:0x20a148,0x3b09694:0x20a388,0x3b096a0:0x140814,0x3b096ac:0x140d14,0x3b0972c:0x14cf50,0x3b09738:0x14d5dc}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("extraction body drift "+hex(x))
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t]})
    if not all(any(e["site"]==hex(x) and e["target"]==hex(t) for e in edges) for x,t in CONTROLS.items()):raise ValueError("constructor edge drift")
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    tables={}
    for name,q in GOT.items():
        t=resolve(q);slots=[]
        if isinstance(t,int):
            # Constructor stores GOT-loaded address +0x10. This is a candidate
            # local-object vptr, not proof of the dynamic X23 receiver.
            for off in (0x38,0x40,0x48,0x68,0x80):
                s=t+0x10+off;v=resolve(s);ok=isinstance(v,int) and start<=v<end and v%4==0
                slots.append({"offset":hex(off),"slot":hex(s),"target":hex(v) if ok else None,
                              "relocation":rel.get(s),"window":window(v,min(0x180,end-v)) if ok else []})
        tables[name]={"got":hex(q),"relocation":rel.get(q),"slots":slots}
    data={"schema":"acnh303-upstream-search-payload-v1","paths":[{"rva":hex(x),"size":n,"sha256":h,"window":window(x,n)} for x,(n,h) in BODIES.items()],
          "context":window(0x3b09100,0xa00),"constructor_tables":tables,"direct_edges":edges,
          "runtime_verified":False,"production_eligible":False,
          "limits":"Three extraction blocks, not full function CFG. Constructor vtables are candidates, dynamic receiver X23 and host payload producer still unresolved. No live identities collected."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_UPSTREAM_SEARCH_PAYLOAD",json.dumps({"paths":len(BODIES),"body_bytes":sum(n for n,h in BODIES.values()),"edges":len(edges),"controls":len(CONTROLS),"tables":len(tables),"resolved":sum(s["target"] is not None for t in tables.values() for s in t["slots"])}))
if __name__=="__main__":main()
