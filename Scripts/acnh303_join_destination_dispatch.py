#!/usr/bin/env python3
"""Resolve concrete Join job factories, constructors and destination virtual methods."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/f2/002ef268.c":"e59a311eb620791830718999c8269b6997fad009",
"derived/3.0.3/ghidra12.2/c/45/00254524.c":"f5017fb718c1f95aa581fe8c1f0b44b81ab76789",
"derived/3.0.3/ghidra12.2/c/57/0025576c.c":"34aa47e3388375a24eb082d3744166f7d3ed1d58",
"derived/3.0.3/ghidra12.2/c/46/002346b0.c":"0d2922c6d986d9436c3f72cf2363ef3490df79ad",
"derived/3.0.3/ghidra12.2/c/38/0029382c.c":"11197635a277a68f17edc592987fa4bfb982b66b"}
RANGES={
0x1cf3f8:(48,"5193411ad8292e7254a0b14bdceeb97f6fc4d2c5075289c1f79a359d4748bb4a"),
0x144b54:(4,"6d950f5c7794e71f093415234eb0dd08a9d927367aec3cc696f89804c764a32f"),
0x12ddc8:(48,"2cf4f7cd5c86ea4fa1038f0430891a26f69436e8831f96d441235e1321482d37")}
CONFIGS=[(0x4748e20,[0x1cf2e4,0x1cf340,0x1cf39c,0x1cf3f8,0x1cf454,0x1cf4b0,0x1cf68c]),
(0x4742100,[0x144b3c,0x144b44,0x144b4c,0x144b54,0x144b5c,0x144b64,0x144c5c]),
(0x47409c0,[0x12dcb4,0x12dd10,0x12dd6c,0x12ddc8,0x12de24,0x12de80,0x12e068])]
CONFIG_OFFSETS=[0x1b0,0x1b8,0x1c0,0x1c8,0x1d0,0x1d8,0x240]
# Source-backed final vptr candidates; verify relocations, retain native constructor windows.
FACTORIES=[(0,0x1cf3f8,0x180,0x1ef268,0x4749d08,None),
(1,0x154524,0x148,0x15576c,0x4743cd0,None),
(2,0x12ddc8,0x158,0x1346b0,None,0x4acd120)]
HELPERS={0x19382c:0xa0,0x1938cc:0x130,0x154524:0x48,0x1ef268:0x80,0x15576c:0x80,0x1346b0:0x80,0x1939fc:0x12c,0x1948fc:0x80,0x193bc8:0x210}
CONTROLS={(0x1cf418,0x1ef268),(0x12dde8,0x1346b0),(0x144b54,0x154524)}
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
    for v,expected in CONFIGS:
        if [resolve(v+off) for off in CONFIG_OFFSETS]!=expected:raise ValueError("configuration slot drift "+hex(v))
    tables=[];targets=set(HELPERS)
    base_v=resolve(0x4acdec8)
    if not isinstance(base_v,int):raise ValueError("base vptr GOT unresolved")
    def table(v, require_concrete=False):
        slots=[]
        for off in range(0,0x80,8):
            q=v+off;t=resolve(q)
            ok=isinstance(t,int) and start<=t<end and t%4==0
            if ok:targets.add(t)
            if require_concrete and off==0x60 and not ok:raise ValueError("destination +60 unresolved "+hex(v))
            # Bound vslot60 extraction generously; other methods are neighbors only.
            slots.append({"offset":hex(off),"slot":hex(q),"target":hex(t) if isinstance(t,int) else None,"raw":checked(q,8).hex(),"relocation":rel.get(q),"classification":"local_executable" if ok else "unresolved_or_nonlocal","window":window(t,min(0x500 if off==0x60 else 0x80,end-t)) if ok else []})
        return slots
    for mode,f,size,ctor,v,got in FACTORIES:
        if got is not None:
            v=resolve(got)
            if not isinstance(v,int):raise ValueError("derived vptr GOT unresolved")
            v+=0x10
        targets.update((f,ctor))
        tables.append({"mode":mode,"factory":hex(f),"allocation_size":size,"ctor":hex(ctor),"vptr_candidate":hex(v),"got":hex(got) if got is not None else None,"slots":table(v, require_concrete=True),"factory_window":window(f,0x48)})
    base_table=table(base_v+0x10)
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:edges.append({"site":hex(x),"target":hex(t)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("factory edge drift")
    for _,f,_,ctor,_,_ in FACTORIES:
        if not any(f<=x<f+0x48 and t==ctor for x,t in actual):raise ValueError("factory ctor edge missing "+hex(f))
        if not any(ctor<=x<ctor+0x80 and t==0x19382c for x,t in actual):raise ValueError("shared base ctor edge missing "+hex(ctor))
    data={"schema":"acnh303-join-destination-dispatch-v2","source_blobs":SOURCES,"verified_ranges":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"verified_configuration_slots":21,"derived_tables":tables,"base_vptr_candidate":hex(base_v+0x10),"base_slots":base_table,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Source-backed vptr candidates plus native relocation and bounded window extraction. Neighborhoods are not full vtable boundaries or function CFGs. Runtime receiver liveness, payload semantics and identity/arrival binding still unproved. No live data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_DESTINATION_DISPATCH",json.dumps({"sources":len(SOURCES),"ranges":len(RANGES),"configuration_slots":21,"derived_tables":len(tables),"edges":len(edges)}))
if __name__=="__main__":main()
