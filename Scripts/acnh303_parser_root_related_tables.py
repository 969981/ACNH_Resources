#!/usr/bin/env python3
"""Find candidate related parser vtables and root-reference instruction windows."""
import argparse,json,struct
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
        x=max(start,x);n=min(n,end-x)
        if n<=0:return []
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"op":i.mnemonic,"args":i.op_str} for i in cs.disasm(b,x)]
    root=0x4b603b8;vp=0x4743390
    expected={0:0x14fab8,8:0x14fad0,0x10:0x150bfc,0x18:0x14fbcc,0x20:0x14fc98,0x28:0x14fdc4,0x30:0x14fe10,0x38:0x14fc9c,0x40:0x14fcd4}
    if resolve(0x4acba10)!=root or any(resolve(vp+k)!=v for k,v in expected.items()):raise ValueError("root evidence drift")
    # Shared nontrivial functions at the same offset, not shared RET stubs.
    anchors={k:expected[k] for k in (0,8,0x18,0x28,0x38,0x40)}
    votes={}
    for q in rel:
        t=resolve(q)
        for off,v in anchors.items():
            if t==v:votes.setdefault(q-off,set()).add(off)
    tables={q:sorted(v) for q,v in votes.items() if len(v)>=2}
    if vp not in tables:raise ValueError("root table not found")
    slots={q:{hex(off):hex(t) for off in range(0,0xa8,8) if isinstance(t:=resolve(q+off),int) and start<=t<end} for q in tables}
    aliases={q for q in rel if resolve(q)==root}|{root}
    # Include table header addresses (address point minus 16), whose ADD may be followed by +16.
    targets=aliases|set(tables)|{q-16 for q in tables}|{0x4a60a08,0x4a609f8}
    pages={q&~0xfff for q in targets};refs=[];calls=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+4*sx(w&0x3ffffff,26)
            if t in {0x14fa94,0x14fae8,0x14fd00,0x159460,0x15c750}:calls.append({"site":hex(x),"target":hex(t),"window":window(x-0x40,0xc0)})
        if w&0x9f000000!=0x90000000:continue
        rd=w&31;page=(x&~0xfff)+(sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21)<<12)
        if page not in pages:continue
        for delta in range(4,0x24,4):
            if x+delta>=end:break
            z=struct.unpack_from("<I",code,i*4+delta)[0]
            if (z>>5)&31!=rd:continue
            op=z&0xffc00000
            if op==0x91000000:t=page+((z>>10)&0xfff)
            elif op in (0xf9400000,0xf9000000):t=page+((z>>10)&0xfff)*8
            else:continue
            if t in targets:refs.append({"site":hex(x),"use":hex(x+delta),"target":hex(t),"window":window(x-0x40,0x240)})
    native={0x14fa94:0x24,0x14fbcc:0xac,0x14fc9c:0x38,0x14fcd4:0x2c,0x14fd00:0xc4,0x159460:8,0x15c750:0x40}
    data={"schema":"acnh303-parser-root-related-tables-v1","tables":{hex(q):{"shared_offsets":[hex(x) for x in v],"slots":slots[q]} for q,v in tables.items()},"single_anchor_candidates":{hex(q):[hex(x) for x in v] for q,v in votes.items() if len(v)==1},"refs":refs,"calls":calls,"native":{hex(q):window(q,n) for q,n in native.items()},"runtime_verified":False,"production_eligible":False,"limits":"Shared slot patterns and bounded ADRP candidates are not proof of derived type, receiver provenance, or exact function boundary; tables with no shared anchor are not enumerated."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_PARSER_ROOT_RELATED_TABLES",json.dumps({"tables":list(data["tables"]),"single_anchor_candidates":len(data["single_anchor_candidates"]),"references":len(refs),"calls":len(calls)}))
if __name__=="__main__":main()
