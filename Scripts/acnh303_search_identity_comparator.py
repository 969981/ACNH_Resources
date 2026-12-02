#!/usr/bin/env python3
"""Pin variant overlay bodies and trace the native bridge to the map identity comparator."""
import argparse,hashlib,json,struct
from pathlib import Path
TABLES={
0x4943148:[0x1b74c0c,0x1b74c34,0x1b74d30,0x1b74d58,0x1b74d7c,0x1b74e48,0x1b74e50,0x1b74e58],
0x4943188:[0x1b74e60,0x1b74e68,0x1b74e70,0x1b74e78,0x1b74e80,0x1b74e9c,0x1b74ea4,0x1b74eac]}
BODIES={
0x1b74c0c:(40,"0ad81b37227ab0f1b25310b2ab7565f6136e960a043abb21bbb185879cfc251d"),
0x1b74c34:(252,"2b33a96778148b22c5e60728d97f98709d1144fe456b0c7acd24a438dd78c1ca"),
0x1b74d30:(40,"0ad81b37227ab0f1b25310b2ab7565f6136e960a043abb21bbb185879cfc251d"),
0x1b74d58:(36,"51b1a69d179c906157b71d959c0a9d6dd73d1520a5a1eed46e0ba63ffbdf1aa2"),
0x1b74d7c:(204,"8448905e62d1ae4baa80d938fdafaeb5b06620a6575d304fa21cd2ea3be6b842"),
0x1b74e48:(8,"2b59db05426e0f313d72b30f3398c65721de2562a59dc46ceeba224f98d0b876"),
0x1b74e50:(8,"4b603425b211e16f8209871f84fe45943a298b1cf08fc44ac0db29f89b909ad4"),
0x1b74e58:(8,"7c7ad7c6006e0f902e3ebbb99862a7b49511d376ef5e7d5f5fe5b97f7e799b54"),
0x1b74e60:(8,"2b59db05426e0f313d72b30f3398c65721de2562a59dc46ceeba224f98d0b876"),
0x1b74e68:(8,"e8be12c93c4563bfc11ce4bc803350301dbb2ee0bf8c398c66d1fd6d9d3666fb"),
0x1b74e70:(8,"4b603425b211e16f8209871f84fe45943a298b1cf08fc44ac0db29f89b909ad4"),
0x1b74e78:(8,"2b59db05426e0f313d72b30f3398c65721de2562a59dc46ceeba224f98d0b876")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/75/020b7510.c":"2f881a07084e5664f341988d38f4f82b6f1fd036",
"derived/3.0.3/ghidra12.2/c/e1/0265e130.c":"388b4b0a1f86093091cf1f83cc1becae12e9ec2e",
"derived/3.0.3/ghidra12.2/c/92/026692d0.c":"2eb0a9ee5a3d2dca0ed199a34701db1807228b09",
"derived/3.0.3/ghidra12.2/c/98/026698a0.c":"d7c7ee5800afaa542cf31e3fce53d14307d0eef4",
"derived/3.0.3/ghidra12.2/c/11/027e11d0.c":"08cf47d94fd3983d032e1610eb5566b79a1d57a1",
"derived/3.0.3/ghidra12.2/c/66/027366c0.c":"f3f1d75d716696314a54f51d44048ca8e844f2a4",
"derived/3.0.3/ghidra12.2/c/95/02719548.c":"9637e1df820edaf1769aea679e28107ca74e4e12"}
TARGETS={0x255e130:"identity_lookup",0x25692d0:"map_identity_comparator",0x25698a0:"local_player_identity_lookup",0x2619548:"typed_header_binding",0x1b74d58:"overlay_text_copy",0x1b74d7c:"overlay_text_conversion"}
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
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    for t,vec in TABLES.items():
        if [resolve(t+i*8) for i in range(len(vec))]!=vec:raise ValueError("neighbor drift "+hex(t))
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            lo=max(start,x-0x40);hi=min(end,x+0x84)
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(lo,hi-lo)})
    controls=[(0x1fb7510,0x1fb8000,0x255e130),(0x255e130,0x255e500,0x25692d0),(0x26e11d0,0x26e8000,0x25698a0),(0x26366c0,0x2638000,0x2619548)]
    for lo,hi,t in controls:
        if not any(lo<=int(e["site"],16)<hi and int(e["target"],16)==t for e in edges):raise ValueError("missing bounded caller control "+hex(t))
    refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    data={"schema":"acnh303-search-identity-comparator-v1","range_hashes":len(BODIES),"range_bytes":sum(n for n,h in BODIES.values()),
          "source_blobs":SOURCES,"verified_neighbor_slots":16,"edges":edges,"relative_refs":refs,
          "windows":{"map_comparator":window(0x25692d0,0x168),"lookup":window(0x255e130,0x200),
                     "typed_header_binding":window(0x2619548,0x300),"local_player_lookup":window(0x25698a0,0x200)},
          "runtime_verified":False,"production_eligible":False,"limits":"Static comparison compatibility, not a proof that the advertised target equals the actual active field. Bounded neighbors do not establish table size or live index. No personal identity values collected."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_IDENTITY_COMPARATOR",json.dumps({"ranges":len(BODIES),"sources":len(SOURCES),"slots":16,"controls":len(controls),"edges":len(edges),"refs":len(refs)}))
if __name__=="__main__":main()
