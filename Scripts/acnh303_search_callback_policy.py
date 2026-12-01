#!/usr/bin/env python3
"""Verify search context ownership and callback capture; scan policy root references."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={0x3b08f50:(1324,"2c34a98e57f06dae417cbd2c193894ac78079d5919bde62e2439462b0ccfbcca"),
0x3b09a50:(48,"52b4377681b3ac0186608aaff0c0852304b4b5a88565658d0947bdfce7bee404")}
ANCHORS={0x3b08fd0:"88250010087c01a9a87b009008012791084c00a9487d00d0600200f9086543f9",
0x3b08fe4:"487d00d0600200f9086543f9000140f9a00300b4080040f9082140f900013fd6772200911f0000714d040054f403002afc03002a887e74d308251ccb15017db2",
0x3b094f8:"08f700f008e10f91000140f9c00000b4080040f9082540f900013fd6e00f00b902000014ff0f00b9",
0x3b029a0:"58f700d0f30300aa00ff41f9a00000b4080040f961e20891080940f900013fd6"}
TARGETS={0x3b08f50:"context_init",0x3b09480:"update",0x3b09a50:"dispatch",0x3afad3c:"backend_init",0x3afd420:"find_participant_ready",0x3afd1b0:"find_match_ready",0x3afce80:"join_match_ready",0x3b3f440:"policy_reset_caller"}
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
        lo=max(start,x-0x40);hi=min(end,x+0xc0);return window(lo,hi-lo)
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    if resolve(0x4ab26c8)!=0x59ec3f8 or resolve(0x4a7c9c0)!=0x3b09a50:raise ValueError("relocation drift")
    root=0x59ec3f8;aliases={q for q in rel if resolve(q)==root}
    addresses={root,*aliases};pages={v&~0xfff for v in addresses};refs=[];edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+sx(w&0x3ffffff,26)*4
            if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":around(x)})
        kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in addresses:refs.append({"site":hex(x),"target":hex(t),"kind":"ADR","window":around(x)})
            continue
        page=(x&~0xfff)+(imm<<12)
        if page not in pages:continue
        for off in range(4,0x30,4):
            if x+off>=end:break
            q=struct.unpack_from("<I",code,i*4+off)[0]
            if (q>>5)&31!=rd:continue
            op=q&0xffc00000
            if op==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
            elif op in (0xf9400000,0xf9000000):t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR" if op==0xf9400000 else "ADRP_STR"
            else:continue
            if t in addresses:refs.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"kind":form,"window":around(x)})
    for site,target in ((0x3b08fe4,0x4ab26c8),(0x3b094f8,root),(0x3b029a0,root)):
        if not any(r["site"]==hex(site) and r["target"]==hex(target) for r in refs):raise ValueError("missing root control")
    static_refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    data={"schema":"acnh303-search-callback-policy-v1","body_hashes":len(BODIES),"anchors":len(ANCHORS),
          "policy_root":hex(root),"got_aliases":[hex(x) for x in sorted(aliases)],"address_candidates":refs,
          "direct_edges":edges,"relative_references":static_refs,
          "windows":{"backend_constructor_tail":window(0x3afb600,0x3b0),"find_match_ready":window(0x3afd1b0,0x270),"find_participant_ready":window(0x3afd420,0x200),"policy_reset_caller":window(0x3b3f440,0x430)},
          "runtime_verified":False,"production_eligible":False,"limits":"Bounded static references only; no dynamic policy type, registration execution, remote identity, or full CFG proof."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_CALLBACK_POLICY",json.dumps({"bodies":len(BODIES),"anchors":len(ANCHORS),"aliases":len(aliases),"address_candidates":len(refs),"edges":len(edges),"relative_refs":len(static_refs)}))
if __name__=="__main__":main()
