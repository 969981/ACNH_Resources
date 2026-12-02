#!/usr/bin/env python3
"""Pin composite construction/reset evidence and inventory registry ownership references."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x3772a10:(20,"7324162f15f6d9bd8bf3e96e525c150bc603b17e5b3a3321473b44be9a980367"),
0x3778588:(16,"5f7f3d3398838db0c67b6607df7f5ffc7a4b21bb011eea82af090b02798db94a"),
0x3781504:(16,"98238f20da169740e1f13f2fba556626ab1e209129754221ef82d5941b1c83ea"),
0x1ba5090:(52,"0621f178f5fff42872c28a4332f5909b7d03debb2ee61b7b963c8b5d9f80e683"),
0x1ba5340:(40,"3cb88459b0bfd427e46b2ce0282a54f5e8ed17d226f2af9da91e23704fddb2d1"),
0x3b09d9c:(12,"ee09e35efd8e73c63ac2013fa88cd3986bc8689ca3f73ee8a7252a3a41a7396c"),
0x3770d80:(388,"3747053624c1da0e12239fbf9ac18afa1293832a7bd4ef3bede386797be5f2c1")}
# Pinned source exports: ownership and reset call conditions, not original names.
SOURCES={
"derived/3.0.3/ghidra12.2/c/27/038727a0.c":"b2b694d2ce0354bea7e0676349735f215cf10ef9",
"derived/3.0.3/ghidra12.2/c/83/03878390.c":"d8d10d2f470721c3fa24834c667458d4028b794b",
"derived/3.0.3/ghidra12.2/c/12/038812e0.c":"2953deef934fd36f7b2e093ada4a7f5a1eba844b",
"derived/3.0.3/ghidra12.2/c/e2/0387e200.c":"27b5042fa968268989a12690a94f57c464486e8b",
"derived/3.0.3/ghidra12.2/c/50/01ca5000.c":"f94949b4ba6e58b69d72c1293a272e09bf2cd43d",
"derived/3.0.3/ghidra12.2/c/52/01ca52a0.c":"6ab0a88042d48c7a1fe6318c2f6174663219ed2c"}
TARGETS={0x37727a0:"owner_ctor_type1",0x3778390:"owner_ctor_type2",0x37812e0:"owner_ctor_type0",0x3770b80:"composite_ctor",0x3770d80:"composite_reset",0x377e200:"registry_ctor",0x1ba5000:"conditional_reset_caller",0x1ba52a0:"reset_caller",0x3b09d18:"registry_reset"}
VPOINTS=[0x4a60168,0x4a603b0,0x4a60968,0x4a60680]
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
    def around(x):
        lo=max(start,x-0x30);hi=min(end,x+0xa0);return window(lo,hi-lo)
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    if resolve(0x4acb7d8)!=0x59e6a60:raise ValueError("registry root drift")
    roots={0x59e6a60}|{q for q in rel if resolve(q)==0x59e6a60}
    targets=set(TARGETS)|set(VPOINTS)|roots
    pages={x&~0xfff for x in targets}
    edges=[];refs=[];stores=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+sx(w&0x3ffffff,26)*4
            if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":around(x)})
        # Field offset matches are only candidates; not object provenance.
        if w&0xffc00000==0xf9000000 and ((w>>10)&0xfff)*8 in (0x38,0x40,0x48):
            stores.append({"site":hex(x),"offset":hex(((w>>10)&0xfff)*8),"base_register":(w>>5)&31,"source_register":w&31})
        kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in targets:refs.append({"site":hex(x),"use":hex(x),"target":hex(t),"form":"ADR","window":around(x)})
            continue
        page=(x&~0xfff)+(imm<<12)
        if page not in pages:continue
        for off in range(4,0x24,4):
            if x+off>=end:break
            q=struct.unpack_from("<I",code,i*4+off)[0]
            if (q>>5)&31!=rd:continue
            op=q&0xffc00000
            if op==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
            elif op in (0xf9400000,0xf9000000):t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR" if op==0xf9400000 else "ADRP_STR"
            else:continue
            if t in targets:refs.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"form":form,"window":around(x+off)})
    controls={(0x3772a18,0x3770b80),(0x3778590,0x3770b80),(0x378150c,0x3770b80),(0x1ba50a8,0x3770d80),(0x1ba5348,0x3770d80)}
    if not controls<={(int(e["site"],16),int(e["target"],16)) for e in edges}:raise ValueError("missing constructor/reset controls")
    vt=[]
    for v in VPOINTS:
        slots=[]
        for q in range(v,v+0x80,8):
            t=resolve(q)
            slots.append({"slot":hex(q),"raw":checked(q,8).hex(),"target":hex(t) if isinstance(t,int) else None})
        vt.append({"address_point_candidate":hex(v),"neighbors":slots})
    data={"schema":"acnh303-join-registry-ownership-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"source_blobs":SOURCES,"registry_aliases":[hex(x) for x in sorted(roots)],"direct_edges":edges,"address_candidates":refs,"registry_field_store_candidates":stores,"vtable_neighbors":vt,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"windows":{name:window(x,0x400) for x,name in TARGETS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Bounded address formation and offset stores do not establish receiver provenance, liveness, complete CFG, or runtime generation. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_REGISTRY_OWNERSHIP",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"direct_edges":len(edges),"address_candidates":len(refs),"store_candidates":len(stores),"vtable_neighbors":sum(len(v["neighbors"]) for v in vt)}))
if __name__=="__main__":main()
