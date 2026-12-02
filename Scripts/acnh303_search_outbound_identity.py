#!/usr/bin/env python3
"""Verify outbound serialization and extract common header provenance."""
import argparse,hashlib,json,struct
from pathlib import Path
TABLES={0x49597e0:[0x1c50ec4,0x1c50ef0],0x49597f0:[0x1c50f10,0x1c512b0],0x4959800:[0x1c51650,0x1c51654],0x4959810:[0x1c51748,0x1c5174c]}
RANGES={
0x1c50ec4:(44,"652c7534fcba033014a787964d16c83d6f1fdbd1f090e8e7990ae9226f3ea6ed"),
0x1c50ef0:(32,"a127527996c4c7a7223a55397e79de654b2cb413bb1707def04f9d90f3e1cd66"),
0x1c51650:(4,"110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
0x1c51654:(244,"a8826e000350a52f710f6bb40b03f9d000ed5d373a509c0300c64c12f74954b9"),
0x1c51748:(4,"110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
0x1c5174c:(4,"110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
0x1c4de8c:(408,"9d9bdbb1bcf11507b7865673f098e63f10e32bab2bc07dd676a8c7fd82c12ce6"),
0x1c4e024:(388,"ca9bd77e5a2a1d8c7cfa5b5e5b585c0699ca883defe23f423b3dff3d90f1cc9e"),
0x1c50f10:(576,"820d185aee19420ce196e24bc1c499c209044ef7870b26d9a4409589088b7597"),
0x1c512b0:(576,"56f3e1ba8687d6a858f6f9329606d973936ac0862d43f5c48a74372fe6e5cf56")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/0f/01d50f10.c":"4bbb318d868bd886d3300cdd8bef58bd6c53b82c",
"derived/3.0.3/ghidra12.2/c/12/01d512b0.c":"5342efa82e667e13579e8f46a0f93c1851835487",
"derived/3.0.3/ghidra12.2/c/16/01d51654.c":"c7e064e9e4d5008c3ca09f2f2304a15b5f18d2a2",
"derived/3.0.3/ghidra12.2/c/85/026585a0.c":"acc9589145d332ea2970407a3d7924a6604f795e",
"derived/3.0.3/ghidra12.2/c/86/026586c8.c":"6ac8dd6a28744cf8aac829a9a7eb49691960444c",
"derived/3.0.3/ghidra12.2/c/30/025830c0.c":"73891b82cf3c1867d5ed7a51a8455d208b4b2888"}
ANCHORS={0x1c51050:"1cc82094f40300aaa01300d1511d2494f70313aae08600f8",
0x1c513f0:"34c72094f40300aaa01300d1691c2494f70313aae08600f8",
0x1c4df08:"14ed41f980c6079158d98a942800805293f603b988461039",
0x1c516fc:"68220091e82301a928b140b91f050031c00100548a6701d04a21059121610191487968f8e9430091a0630091a90f00f900013fd6"}
TARGETS={0x1c4de8c:"stage",0x1c4e024:"prepare",0x1c50f10:"fill_ordinary",0x1c512b0:"fill_variant1",0x1c51654:"variant1_overlay",0x24830c0:"player_descriptor",0x25585a0:"conditional_u64_source",0x25586c8:"conditional_u64_helper"}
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
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    for t,vec in TABLES.items():
        if [resolve(t+i*8) for i in range(2)]!=vec:raise ValueError("table drift "+hex(t))
    # Exact bounded neighborhoods, not inferred table lengths.
    overlays=[]
    for t in (0x4943148,0x4943188):
        rows=[]
        for q in range(t,t+0x40,8):
            v=resolve(q);ok=isinstance(v,int) and start<=v<end and v%4==0
            rows.append({"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(v) if ok else None,"window":window(v,min(0x180,end-v)) if ok else []})
        overlays.append({"start":hex(t),"neighbors":rows})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            # Preserve full inventory; bounded windows only for producer paths.
            item={"site":hex(x),"target":hex(t),"name":TARGETS[t]}
            if t in (0x1c4de8c,0x1c4e024,0x25585a0,0x25586c8):
                lo=max(start,x-0x40);hi=min(end,x+0x84);item["window"]=window(lo,hi-lo)
            edges.append(item)
    for x,t in ((0x1b74974,0x1c4de8c),(0x1c6128c,0x1c4de8c),(0x1c4dea0,0x1c4e024),(0x1c51050,0x24830c0),(0x1c5105c,0x25585a0),(0x1c513f0,0x24830c0),(0x1c513fc,0x25585a0)):
        if not any(e["site"]==hex(x) and e["target"]==hex(t) for e in edges):raise ValueError("missing edge "+hex(x))
    refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    windows={"ordinary_fill_full":window(0x1c50f10,0x3a0),"variant1_fill_full":window(0x1c512b0,0x3a0),"publisher_a_context":window(0x1b748a0,0x114),"publisher_b_context":window(0x1c6128c,0x134),"overlay":window(0x1c51654,0xf4)}
    data={"schema":"acnh303-search-outbound-identity-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"source_blobs":SOURCES,"verified_slots":8,"anchors":len(ANCHORS),"overlay_neighbors":overlays,"edges":edges,"relative_refs":refs,"windows":windows,"runtime_verified":False,"production_eligible":False,"limits":"Static structure provenance only; no live credentials or identity values. Header save-relative origin is not yet equivalent to CurrentField VillageIdentity. Overlay neighbors are not asserted table boundaries."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_OUTBOUND_IDENTITY",json.dumps({"ranges":len(RANGES),"slots":8,"sources":len(SOURCES),"edges":len(edges),"refs":len(refs)}))
if __name__=="__main__":main()
