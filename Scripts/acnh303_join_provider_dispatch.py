#!/usr/bin/env python3
"""Resolve concrete provider constructors and record-reset dispatch, preserving nonlocal slots."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/37/002d3720.c":"e6a58209a9c4e1e55be98c8a54b0f3b12eff1c0b",
"derived/3.0.3/ghidra12.2/c/56/0024566c.c":"66f3cfab027bdf02ec13b968fd5fe5ab316619a6",
"derived/3.0.3/ghidra12.2/c/fd/0022fd68.c":"cca583c2d838ffd318b5366c730fdf59af1302e5",
"derived/3.0.3/ghidra12.2/c/41/002541cc.c":"1b8c054cbe0b71d4f1619a15dea99f3885624c7a",
"derived/3.0.3/ghidra12.2/c/ff/0022ff0c.c":"e74e5b22d4d25767d0e5444fc7c2e00dd5e26136",
"derived/3.0.3/ghidra12.2/c/fe/0022fe88.c":"9c3c258209c6f1fa75400974f26263b0adb15863",
"derived/3.0.3/ghidra12.2/c/15/002915e4.c":"f7fb5ba8598e1bfe549f8d4c2aa667f2163edb79",
"derived/3.0.3/ghidra12.2/c/2d/00252d8c.c":"b46b6c930a013534edad2822a1f5432f3846caae"}
RANGES={
0x1cf630:(48,"62195ab4f3c943b35108178dfdda79f198030355b6792a85799941a71071743d"),
0x144be8:(72,"14027b3d38eb88e5e914e2ae99700966fddd39e1630d7870fbda91b69c9f6fd9"),
0x12e00c:(48,"f746cb733db4ba8f0a9172d51f349f931eb03dc0ba1eeaafcccd374df6930bdc")}
FACTORIES=[(0,0x4749058,0x1cf630,0x588,0x1d3720,0x4ace918),
(1,0x4742338,0x144be8,0x7220,0x14566c,0x4acd548),
(2,0x4740bf8,0x12e00c,0x2010,0x12fd68,0x4acd2c8)]
CONTROLS={(0x1cf650,0x1d3720),(0x144c1c,0x14566c),(0x12e02c,0x12fd68),(0x13f3ec,0x132d58),(0x13f400,0x13094c),(0x12fb18,0x132d28),(0x13348c,0x132d28)}
HELPERS={0x1d3720:0x100,0x14566c:0x100,0x12fd68:0x120,0x12fe88:0x84,0x12ff0c:0x140,0x1915e4:0x30,0x152d8c:0x80,0x1541cc:0x8,0x132d28:0x30,0x13094c:0x80,0x132d58:0x8,0x140b90:0x80,0x140814:0x80,0x140aa0:0x80,0x13f234:0x200}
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
    if checked(0x1541cc,8)!=struct.pack("<II",0xaa1f03e0,0xd65f03c0):
        # C export says return zero; retain exact native encoding, accept only a decoded zero-return equivalent.
        ins=window(0x1541cc,8)
        if len(ins)!=2 or ins[0]["instruction"].strip() not in ("mov x0, #0","mov w0, #0","mov x0, xzr","mov w0, wzr") or ins[1]["instruction"].strip()!="ret":raise ValueError("mode1 secondary provider gate drift")
    targets=set(HELPERS);tables=[]
    for mode,q,f,size,ctor,got in FACTORIES:
        if resolve(q)!=f:raise ValueError("factory slot drift "+hex(q))
        rawv=resolve(got)
        if not isinstance(rawv,int):raise ValueError("provider GOT unresolved "+hex(got))
        v=rawv+0x10;slots=[]
        for off in (0,8,0x10,0x18,0x20,0x38,0x40,0x48,0x50,0x58,0x60,0x68,0x70,0x78,0x150):
            q2=v+off;t=resolve(q2);ok=isinstance(t,int) and start<=t<end and t%4==0
            if (mode==1 and off==0x150 or mode in (1,2) and off==0x50) and not ok:raise ValueError("known dynamic provider slot unresolved "+hex(q2))
            if ok:targets.add(t)
            slots.append({"offset":hex(off),"slot":hex(q2),"raw":checked(q2,8).hex(),"relocation":rel.get(q2),"target":hex(t) if isinstance(t,int) else None,"window":window(t,min(0x300 if off in (0x50,0x150) else 0x60,end-t)) if ok else []})
        targets.update((f,ctor))
        tables.append({"mode":mode,"factory":hex(f),"allocation_size":size,"ctor":hex(ctor),"got":hex(got),"vptr_candidate":hex(v),"slots":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            lo=max(start,x-0x20);hi=min(end,x+0x28)
            edges.append({"site":hex(x),"target":hex(t),"window":window(lo,hi-lo)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("factory/refresh control drift")
    for lo,t in ((0x12ff0c,0x140b90),(0x12fd68,0x140814)):
        if sum(lo<=x<lo+0x140 and q==t for x,q in actual)<2:raise ValueError("mode2 record reset/ctor control missing "+hex(lo))
    data={"schema":"acnh303-join-provider-dispatch-v1","source_blobs":SOURCES,"range_bytes":sum(n for n,h in RANGES.values()),"range_hashes":len(RANGES),"tables":tables,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Static factory and source-backed VPtr candidates, bounded slot windows. Nonlocal slots retained. No identity equality, runtime generation or arrival proof. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_PROVIDER_DISPATCH",json.dumps({"sources":len(SOURCES),"ranges":len(RANGES),"tables":len(tables),"slots":sum(len(t["slots"]) for t in tables),"edges":len(edges)}))
if __name__=="__main__":main()
