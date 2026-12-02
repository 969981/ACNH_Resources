#!/usr/bin/env python3
"""Extract lower interface publication and named JoinSessionJob static evidence."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/8a/00298af4.c":"9bf562ddc797a4495638b892aa926eb9d11bb024",
"derived/3.0.3/ghidra12.2/c/91/00299140.c":"ee7acf66f4f81a254bd82bacf21d409a73ea1904",
"derived/3.0.3/ghidra12.2/c/96/00299698.c":"f168cfe7b7c828df3bdca45e6ff4d2fd4e2bb7b8",
"derived/3.0.3/ghidra12.2/c/a0/0387a040.c":"9c29befb5fb32d38a4c43b6d18eb9c2242b99869",
"derived/3.0.3/ghidra12.2/c/39/002939fc.c":"7a231abfe644c254d15b5e032f9e70280ec237c5",
"derived/3.0.3/ghidra12.2/c/48/002948fc.c":"62d18c8f10cb8bab0ec12ca67b52178798d871ad",
"derived/3.0.3/ghidra12.2/c/3b/00293bc8.c":"7fea87d2e47ac4e8813992c2f8774b7f0de8f724",
"derived/3.0.3/ghidra12.2/c/3b/00293b28.c":"5d267a891c10259454feacacdf172698407d492d"}
TARGETS={0x198af4:"interface_init",0x199140:"interface_alloc",0x199698:"interface_construct",0x377a040:"configuration_submit",0x1938cc:"join_submit",0x1939fc:"join_mesh",0x1948fc:"join_success",0x193bc8:"join_failure",0x193b28:"join_status_gate",0x19962c:"interface_clear"}
WINDOWS={0x198af4:0x64c,0x199140:0x40,0x199698:0x138,0x377a040:0x100,0x1938cc:0x130,0x1939fc:0x12c,0x1948fc:0x80,0x193bc8:0x210,0x193b28:0xa0,0x19962c:0x6c}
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
    if resolve(0x4acb8b8)!=0x4b60f48:raise ValueError("lower root drift")
    # Previously verified machine-code anchors from the V7.5 artifact.
    anchors={0x198b1c:"adrp x22, #0x4b60000",0x198b20:"add x22, x22, #0xf48",0x198b24:"ldr x8, [x22]",0x199638:"add x19, x19, #0xf48",0x199644:"bl #0x1997d0",0x199648:"str xzr, [x19]"}
    for x,s in anchors.items():
        if window(x,4)[0]["instruction"].strip()!=s:raise ValueError("anchor drift "+hex(x))
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            lo=max(start,x-0x60);hi=min(end,x+0x44)
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(lo,hi-lo)})
    if not any(0x377a040<=int(e["site"],16)<0x377a140 and e["target"]=="0x198af4" for e in edges):raise ValueError("config submit edge missing")
    # Relocation targets and bounded caller windows are evidence, not dynamic receiver proof.
    refs=[{"slot":hex(q),"target":hex(t),"name":TARGETS[t]} for q in rel if (t:=resolve(q)) in TARGETS]
    data={"schema":"acnh303-join-lower-interface-publication-v1","source_blobs":SOURCES,"root":"0x4b60f48","got":"0x4acb8b8","verified_anchors":len(anchors),"direct_edges":edges,"relative_refs":refs,"windows":{name:window(x,WINDOWS[x]) for x,name in TARGETS.items()},"window_hashes":{name:hashlib.sha256(checked(x,WINDOWS[x])).hexdigest() for x,name in TARGETS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Windows are bounded, not asserted complete function bodies. Interface+30 source is a configuration virtual getter; concrete configuration receiver, dynamic +60 target and identity generation still unproved. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_LOWER_INTERFACE_PUBLICATION",json.dumps({"sources":len(SOURCES),"anchors":len(anchors),"edges":len(edges),"refs":len(refs),"windows":len(WINDOWS)}))
if __name__=="__main__":main()
