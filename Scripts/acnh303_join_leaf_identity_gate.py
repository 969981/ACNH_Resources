#!/usr/bin/env python3
"""Verify wrapper/leaf dispatch and inventory lower-interface receiver publication."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x1cc044:(8,"16e21e8466298640b30a77c6d532a726afc0cf074bb54d17bfaed901b400f570"),
0x144760:(8,"50a9c3550c02690fb920babdd9f4246298cacccebb34774798057e1c461c988c"),
0x12d6e4:(8,"16e21e8466298640b30a77c6d532a726afc0cf074bb54d17bfaed901b400f570"),
0x377a470:(288,"a8af5b2b08b7aea31e0b002b6aa5281d5f4063e843ea2ba8e5f0945377f5d37e"),
0x19a934:(236,"fe6dc5730c6bbbdd8da00c0bf6414c0a9884e1dae117384162ae0ca9988e227c"),
0x1938cc:(304,"bcb9c836f48fc5fa3a0d8bd086ff3a6fc3621cc2fa6b003476b76ecc9e6aeeb6"),
0x209f4c:(76,"3aeb74fe3a90d96b4204daebbe3e173e403e8535983e868a3dd22b52ff4b1055"),
0x14cf50:(64,"6491abb6fd51237ade8fd647e2600936dc090c88122e25e9d565518f9367576d"),
0x140814:(72,"51cfc0a9441b2f422be1e1bb24e5389c6147efe4b48cd08373919ee219854650")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/a2/0030a228.c":"0e1594c23e160e79fc163263cd6bafae0aa0cd49",
"derived/3.0.3/ghidra12.2/c/d6/0024d6a4.c":"44c44e240a3fee2d70efe509a41397b131a02895",
"derived/3.0.3/ghidra12.2/c/12/00241220.c":"250e76c369b1813c87ea5d6e1bd9014ba565860a"}
LEAVES=[(0,0x4742098,0x144760,0x4acd5c8,0x4742df0,0x14d6a4,0xa64),(1,0x4748a40,0x1cc044,0x4aceae8,0x474a460,0x20a228,0xc),(2,0x4740970,0x12d6e4,0x4acd4a0,0x4741c90,0x141220,0x14)]
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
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
    leaves=[]
    for typ,w,wm,g,v,m,off in LEAVES:
        if resolve(w+0x10)!=wm or resolve(g)!=v-0x10 or resolve(v+0x18)!=m:raise ValueError("leaf binding drift "+str(typ))
        expected=struct.pack("<II",0xb9400000|((off//4)<<10),0xd65f03c0)
        if checked(m,8)!=expected:raise ValueError("getter encoding drift "+hex(m))
        leaves.append({"type":typ,"wrapper_vptr":hex(w),"wrapper_getter":hex(wm),"leaf_vptr":hex(v),"leaf_getter":hex(m),"field":hex(off),"body":window(m,8)})
    got=0x4acb8b8;root=resolve(got)
    if not isinstance(root,int):raise ValueError("lower root unresolved")
    targets={root}|{q for q in rel if resolve(q)==root};pages={x&~0xfff for x in targets}
    refs=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        hits=[]
        if kind==0x10000000:
            if x+imm in targets:hits.append((x,x+imm,"ADR"))
        else:
            page=(x&~0xfff)+(imm<<12)
            if page not in pages:continue
            for off in range(4,0x24,4):
                if x+off>=end:break
                q=struct.unpack_from("<I",code,i*4+off)[0]
                if (q>>5)&31!=rd:continue
                op=q&0xffc00000
                if op==0x91000000:t=page+((q>>10)&0xfff);form="ADD"
                elif op in (0xf9400000,0xf9000000):t=page+(((q>>10)&0xfff)*8);form="LDR" if op==0xf9400000 else "STR"
                else:continue
                if t in targets:hits.append((x+off,t,form))
        for use,t,form in hits:
            lo=max(start,x-0x20);hi=min(end,use+0xa0);ins=window(lo,hi-lo)
            refs.append({"site":hex(x),"use":hex(use),"target":hex(t),"form":form,"window":ins})
    if not any(r["site"]=="0x377a4ac" and r["use"]=="0x377a4b4" and r["target"]==hex(got) for r in refs):raise ValueError("handoff root control missing")
    data={"schema":"acnh303-join-leaf-identity-gate-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"source_blobs":SOURCES,"leaves":leaves,"lower_root":hex(root),"root_aliases":[hex(x) for x in sorted(targets-{root})],"root_candidates":refs,"runtime_verified":False,"production_eligible":False,"limits":"Static root candidate formation does not establish receiver liveness or actual virtual+60 target. No identity equality or arrival proof. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_LEAF_IDENTITY_GATE",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"leaves":len(leaves),"root_candidates":len(refs)}))
if __name__=="__main__":main()
