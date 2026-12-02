#!/usr/bin/env python3
"""Pin concrete destination methods and extract downstream dataflow evidence."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x1ef2c0:(308,"2d87eb0c7d989e6994a8bc798b0745448ccb25221c55f1ef0e380dccd6579386"),
0x1557d0:(448,"4a9cff69de074042747d7687261989389827218e801abd05aa36e7bff092c6fd"),
0x134710:(436,"47ae002a73d5fa40f7418e37d8266fe46f3f0f5762a505239cb25fb8aeb1c0c7")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/0b/002e0bd0.c":"2694695a9889e5ef70ddadd286bf60c65bef720c",
"derived/3.0.3/ghidra12.2/c/26/00232630.c":"c657b13b089022deb444d3c773dac3d43d82e1b1",
"derived/3.0.3/ghidra12.2/c/0d/00240d34.c":"5fdf9dc2d197c8e550ffedc99b35a5cbcde1517c",
"derived/3.0.3/ghidra12.2/c/24/002524b8.c":"8fe3902be713baa1c9c10a860085291dd601c112",
"derived/3.0.3/ghidra12.2/c/25/00252588.c":"1d2baccae705210556560530cac1e771fe2f9ec4",
"derived/3.0.3/ghidra12.2/c/5e/00285e20.c":"eb88113aea51f7a5b40e974a934b57f076b7abba",
"derived/3.0.3/ghidra12.2/c/dc/0029dc10.c":"c6e89f7961ef7bea0fe2665f81fe01e8566be632",
"derived/3.0.3/ghidra12.2/c/14/0024149c.c":"539efb18f0ce9084127c148bfec872c81f521c0c",
"derived/3.0.3/ghidra12.2/c/14/002414ac.c":"04c1c4955891c70f1e28387d4b23502f19754865"}
SLOTS={0x4749d68:0x1ef2c0,0x4743d30:0x1557d0,0x4741438:0x134710}
CONTROLS={(0x1ef320,0x1e0bd0),(0x155850,0x185e20),(0x155938,0x127af0),(0x155960,0x19dc10),(0x134800,0x132630)}
HELPERS={0x1e0bd0:0x300,0x132630:0x100,0x140d34:0x300,0x140b90:0x100,0x185e20:0x200,0x127acc:0x40,0x127ad4:0x40,0x127af0:0x100,0x19dc10:0x60,0x198af4:0x64c,0x155990:0xc0,0x1348c4:0x140}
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
    for q,t in SLOTS.items():
        if resolve(q)!=t:raise ValueError("slot drift "+hex(q))
    r=rel.get(0x4746600)
    if checked(0x4746600,8)!=bytes(8) or not r or r.get("type")!=257 or r.get("symbol")!=7 or r.get("addend")!=0:raise ValueError("base slot relocation drift")
    targets=set(HELPERS)|set(RANGES)
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            lo=max(start,x-0x20);hi=min(end,x+0x30)
            edges.append({"site":hex(x),"target":hex(t),"window":window(lo,hi-lo)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("payload flow controls missing")
    for t in (0x140d34,0x140b90):
        if not any(0x132630<=x<0x132730 and target==t for x,target in actual):raise ValueError("mode2 copy control missing "+hex(t))
    data={"schema":"acnh303-join-destination-payload-flow-v1","source_blobs":SOURCES,"verified_ranges":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"verified_slots":{hex(q):hex(t) for q,t in SLOTS.items()},"base_slot_relocation":r,"direct_edges":edges,"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"runtime_verified":False,"production_eligible":False,"limits":"Static destination dataflow and bounded helpers. Interface+168 provider and dynamic +150/+50 targets not yet bound. No identity equality, lifetime or arrival proof. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_DESTINATION_PAYLOAD_FLOW",json.dumps({"ranges":len(RANGES),"bytes":data["range_bytes"],"sources":len(SOURCES),"edges":len(edges)}))
if __name__=="__main__":main()
