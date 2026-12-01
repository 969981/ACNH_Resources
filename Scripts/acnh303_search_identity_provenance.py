#!/usr/bin/env python3
"""Verify repeated search-record groups and locate static projection callers."""
import argparse,json,struct
from pathlib import Path

# Main RVA, verified from artifact 15457452675. Complete short projections.
PROJECTIONS={"ordinary_1":(0x1c51d98,0x2b4),"ordinary_2":(0x1c5204c,0x2d0),"cloud_1":(0x1c5188c,0x2d0)}
ENDS=tuple(range(0x3c,0x101,0x1c))
TARGETS={0x1cbebf0:"projection_dispatch",0x1cbe5e4:"ordinary_reader",0x1cbe988:"cloud_reader",
         0x1c51d98:"ordinary_projection_1",0x1c5204c:"ordinary_projection_2",0x1c5188c:"cloud_projection_1",
         0x1c19de0:"active_save_profile_export",0x1cd9ec4:"profile_constructor",0x2569430:"save_identity_compare",
         0x3292528:"selection_status_writer",0x3359e80:"open_list_request",0x1c4c680:"join_submit"}

def verify_groups(start,b):
    words=struct.unpack("<"+"I"*(len(b)//4),b); hits=[]
    for i in range(len(words)-3):
        for off in ENDS:
            load=0xb9400000|((off//4)<<10)|(2<<5)|8
            if words[i]!=load:continue
            store=0xb9000000|((off//4)<<10)|8
            if words[i+1:i+3]!=(0x7100091f,0x1a9f3108) or words[i+3] not in (store,store|32):
                raise ValueError("unexpected validation sequence at "+hex(start+i*4))
            hits.append({"rva":hex(start+i*4),"record_start":hex(off-24),"tail":hex(off),
                         "destination_register":(words[i+3]>>5)&31,"bytes":b[i*4:i*4+16].hex()})
    if len(hits)!=16 or any(sum(x["tail"]==hex(o) for x in hits)!=2 for o in ENDS):
        raise ValueError("expected eight groups in both paths")
    return hits

def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    groups={k:verify_groups(x,checked(x,n)) for k,(x,n) in PROJECTIONS.items()}
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        at=start+i*4;t=at+d*4
        if t in TARGETS:
            lo=max(start,at-0x40);hi=min(end,at+0x84)
            edges.append({"site":hex(at),"target":hex(t),"name":TARGETS[t],"kind":"BL" if w&0x80000000 else "B","window":window(lo,hi-lo)})
    if not any(e["site"]=="0xc76b7c" and e["target"]=="0x1c4c680" for e in edges):raise ValueError("join positive control")
    if not any(e["site"]=="0x1cbec60" and e["target"]=="0x1cbe5e4" for e in edges):raise ValueError("reader positive control")
    refs=[{"slot":hex(q),"target":hex(r["addend"]),"name":TARGETS[r["addend"]]} for q,r in rel.items()
          if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and r.get("addend") in TARGETS]
    data={"schema":"acnh303-search-identity-provenance-v1","groups":groups,"direct_edges":edges,
          "static_relocations":refs,"runtime_verified":False,"production_eligible":False,
          "limits":"Static direct references only; bounded windows, no reaching-definition proof, no target or participant identities collected."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_IDENTITY",json.dumps({"groups":sum(map(len,groups.values())),"direct_edges":len(edges),"static_relocations":len(refs)}))
if __name__=="__main__":main()
