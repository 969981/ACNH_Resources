#!/usr/bin/env python3
"""Reconcile search buffer selection and inventory static callback address formation."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
 0x3b09150:(84,"7123d3e03f85abe3fc3e01bae28e1d653c7cbec2098a18d8c026d9c5b4a606c2"),
 0x3b09278:(304,"dbd5a26b98216245cba01256b87985104b7f291f700f8a36870a4147f1b1a709"),
 0x3b09430:(76,"233c23d401c27c63a842014243fe3ff23f22857e4664d20ecadd2c83ac14a5e6")}
ANCHORS={0x1b9efac:"813e40f9",0x1b9efb8:"28804039",0x1b9efc4:"88000034292043293f80003928240329",
0x1b9f000:"88000034292043293f80003928240329",0x1b9f050:"04ebff97",0x1b9f058:"68d21cb9",
0x1b9fce4:"813e40f9",0x1b9fcf0:"2880403988000034292043293f80003928240329",
0x1b9fd3c:"c9e7ff97",0x1b9fd54:"68d21cb9",
0x3b09a50:"080440f9480100b4022841a9490140922b0102aacb0000b400058a8b690000b4080040f9026962f840001fd6c0035fd6"}
TARGETS={0x3b09480:"container_update",0x3b09a50:"member_dispatch",0x4a7c9c0:"callback_address_point",0x4a7c9e8:"callback_secondary_address_point",0x59ec3f8:"retention_policy_root"}
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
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
    def around(x):
        lo=max(start,x-0x40);hi=min(end,x+0x84);return window(lo,hi-lo)
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    # ADR and nearby ADRP+ADD/LDR forms, not full register-liveness analysis.
    refs=[];pages={v&~0xfff for v in TARGETS}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in TARGETS:refs.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"kind":"ADR","window":around(x)})
            continue
        page=(x&~0xfff)+(imm<<12)
        if page not in pages:continue
        for off in range(4,0x24,4):
            if x+off>=end:break
            q=struct.unpack_from("<I",code,i*4+off)[0]
            if (q>>5)&31!=rd:continue
            if q&0xffc00000==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
            elif q&0xffc00000==0xf9400000:t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR"
            else:continue
            if t in TARGETS:refs.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"name":TARGETS[t],"kind":form,"window":around(x)})
    for x,t in ((0x3b094f8,0x59ec3f8),(0x3b09b0c,0x4a7c9c0)):
        if not any(r["site"]==hex(x) and r["target"]==hex(t) for r in refs):raise ValueError("missing address formation control")
    relrefs=[{"slot":hex(q),"target":hex(r["addend"]),"name":TARGETS[r["addend"]]} for q,r in rel.items() if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and r.get("addend") in TARGETS]
    windows={"init_context":window(0x3b08edc,0x5a0),"member_wrapper":window(0x3b09a50,0x180),
             "retention_policy_call":window(0x3b094e0,0x80),"find_flip":window(0x1b9efac,0xb0),"friend_flip":window(0x1b9fce4,0x78)}
    data={"schema":"acnh303-search-generation-binding-v1","anchors":len(ANCHORS),"range_hashes":len(RANGES),"address_candidates":refs,"relative_references":relrefs,"windows":windows,
          "runtime_verified":False,"production_eligible":False,"limits":"Static address formation candidates; no liveness or callback receiver proof, no live identity data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_GENERATION_BINDING",json.dumps({"anchors":len(ANCHORS),"ranges":len(RANGES),"address_candidates":len(refs),"relative_refs":len(relrefs)}))
if __name__=="__main__":main()
