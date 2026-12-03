#!/usr/bin/env python3
"""Pin provider record validation and resolve the remaining mode1 dispatch slots."""
import argparse, hashlib, json, struct
from pathlib import Path
RANGES={
0x145b48:(204,"841f524d0b8989c34477d8e89be0d6b245ba87c52e5dfa8104b1c4b6764f57ff"),
0x145c14:(64,"1413eb7c40724b7ca90375df45a621fc50277083b5fb0edac498e4f93f371cd4"),
0x131604:(188,"3b41df2ae99319da833cf85df8095174647c966f0ad28f2af3074a46addd1e74"),
0x1316c0:(580,"28042f6bdc644cf9fed6ccff97fa73fb784692a604e4ccbfe15975f97a3eeec3"),
0x12ff0c:(176,"c13b76142778a42deaecab1015c6d57c96e00f5b00cbb779c66330c1d08f849c"),
0x12ffbc:(124,"a9d9599bafc29f39af3d0c7a6ebf4608cafaf261fd4e11b300990047a5215a64")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/12/00241240.c":"a4ebd0fe71db32cce523624f79a9bc794fa9b8e4",
"derived/3.0.3/ghidra12.2/c/12/00241220.c":"250e76c369b1813c87ea5d6e1bd9014ba565860a",
"derived/3.0.3/ghidra12.2/c/ff/0022ffbc.c":"8f5ddf9e3d6db7c6f695d3daf06b0de9aaca8373",
"derived/3.0.3/ghidra12.2/c/d4/0024d44c.c":"69d11e183e4e5a347cc28bee5e6abefd77c6b92a",
"derived/3.0.3/ghidra12.2/c/12/00241258.c":"9593e440b2a0bf3c329f6f6c9ae90c891725511c",
"derived/3.0.3/ghidra12.2/c/15/002415c4.c":"e8e415c184a0ef21577fd2d09733066a91a00198"}
SLOTS={0x4742e80:0x14d9e4,0x4742640:0x145b48,0x4741158:0x131604,0x4741160:0x1316c0,0x4741118:0x12ff0c,0x4741120:0x12ffbc}
EXTRACT={0x4742648:"provider1_158",0x4742650:"provider1_160",0x4742578:"provider1_88",0x4742e40:"leaf1_50",0x4742e78:"leaf1_88"}
HELPERS={0x14d9e4:0x80,0x145c14:0x40,0x1316c0:0x320,0x12ffbc:0x134,0x141220:8,0x141240:8,0x141258:0x10,0x1415c4:0x30,0x14d44c:0x100,0x14566c:0x100,0x132c24:8,0x132c2c:8,0x132d58:8,0x132d28:0x30}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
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
    for q,t in SLOTS.items():
        if resolve(q)!=t:raise ValueError("slot drift "+hex(q))
    for x,word in ((0x141220,0xb9401400),(0x141240,0x39407800)):
        if checked(x,8)!=struct.pack("<II",word,0xd65f03c0):raise ValueError("getter drift "+hex(x))
    extra=[];targets=set(HELPERS)
    for q,name in EXTRACT.items():
        t=resolve(q);ok=isinstance(t,int) and start<=t<end and t%4==0
        if name=="provider1_158" and not ok:raise ValueError("required provider +158 unresolved")
        if ok:targets.add(t)
        extra.append({"name":name,"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(t) if isinstance(t,int) else None,"window":window(t,min(0x180,end-t)) if ok else []})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        delta=w&0x3ffffff
        if delta&0x2000000:delta-=0x4000000
        x=start+i*4;t=x+delta*4
        if t in targets:edges.append({"site":hex(x),"target":hex(t)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not {(0x1318a0,0x141220),(0x1318b4,0x141240)}<=actual:raise ValueError("record validation calls missing")
    data={"schema":"acnh303-join-provider-record-validation-v1","source_blobs":SOURCES,"range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"verified_slots":{hex(q):hex(t) for q,t in SLOTS.items()},"additional_slots":extra,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"runtime_verified":False,"production_eligible":False,"limits":"32-bit record-key comparison and one-bit leaf check are not island identity equality. Bounded static windows, no proof of third-leaf lifetime or runtime arrival. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_PROVIDER_RECORD_VALIDATION",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"slots":len(SLOTS),"additional_slots":len(extra),"edges":len(edges)}))
if __name__=="__main__":main()
