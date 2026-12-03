#!/usr/bin/env python3
"""Bounded static inventory of parser root slots and candidate child-pointer writers."""
import argparse, hashlib, json, re
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/f9/0024f908.c":"9d45ea3bec5997b516b9e14bd328dd0636202460",
"derived/3.0.3/ghidra12.2/c/fa/0024fa94.c":"b990ea80c861bed03927de93fb75935493d76d16",
"derived/3.0.3/ghidra12.2/c/f9/0024f9f8.c":"981141658776ae1395a673ee11313049c460c01b",
"derived/3.0.3/ghidra12.2/c/67/00256710.c":"edbcccf01c6525ef786b45a80670a98bf34e3381"}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    for path,h in SOURCES.items():
        b=(a.root/path).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=h:
            raise ValueError("source drift "+path)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    def window(x,n):
        if not start<=x<end: return []
        n=min(n,end-x)
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"op":i.mnemonic,"args":i.op_str} for i in cs.disasm(b,x)]
    root=resolve(0x4acba10)
    if root!=0x4b603b8:raise ValueError("root drift")
    vptr=0x4743390
    slots={hex(off):resolve(vptr+off) for off in range(0,0x48,8)}
    for off in ("0x0","0x20","0x30","0x40"):
        t=slots[off]
        if not isinstance(t,int) or not start<=t<end:raise ValueError("unresolved required root slot "+off)
    known={0x14f908:0xf0,0x14f9f8:0x9c,0x14fa94:0x40,0x156710:0x40,0x15b4e8:0x180,0x15b394:0x154}
    for t in slots.values():
        if isinstance(t,int) and start<=t<end:known.setdefault(t,0x180)
    first={x:window(x,n) for x,n in known.items()}
    # A bounded linear window may contain adjacent functions. No CFG/provenance claim.
    def direct_calls(w):
        for i in w:
            if i["op"]=="bl":
                try:t=int(i["args"].lstrip("#"),0)
                except ValueError:continue
                if start<=t<end:yield t
    children=sorted({t for w in first.values() for t in direct_calls(w)}-set(first))
    second={x:window(x,0x100) for x in children}
    # Pair stores at +0x10 can also cover +0x18; report as candidates only.
    def candidates(w):
        out=[]
        for j,i in enumerate(w):
            if i["op"].startswith(("str","stur","stp")) and re.search(r"\[[^\]]+,\s*#(?:0x18|24|0x10|16)\]",i["args"]):
                out.append({"instruction":i,"context":w[max(0,j-5):j+4]})
        return out
    allwin=first|second
    data={"schema":"acnh303-parser-child-dispatch-v1","sources":SOURCES,
          "parser_root":hex(root),"root_vptr_candidate":hex(vptr),
          "root_slots":{k:hex(v) if isinstance(v,int) else None for k,v in slots.items()},
          "windows":{hex(k):v for k,v in allwin.items()},
          "candidate_stores":{hex(k):c for k,w in allwin.items() if (c:=candidates(w))},
          "direct_callee_count":len(children),
          "limits":"Bounded linear windows may cross functions. Candidate stores do not establish receiver aliasing, concrete child type, or transform implementation. Root vptr is sourced from C export; relocation slots checked independently. No runtime proof.",
          "runtime_verified":False,"production_eligible":False}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_PARSER_CHILD_DISPATCH",json.dumps({"sources":len(SOURCES),"slots":data["root_slots"],"windows":len(allwin),"candidate_functions":len(data["candidate_stores"])}))
if __name__=="__main__":main()
