#!/usr/bin/env python3
"""Validate selected-record destination layout and extract reset lifecycle evidence."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={
0x3772304:(264,"5e3b995a4629c8067b44cdc89235497b572315b7bcfa1675b625832047f93bef"),
0x144758:(8,"0fd90f215c9ef8c5ced46927811031547aee05957156ee2ca928111ccc0ca8d4"),
0x12d6dc:(8,"72975489187f62b3397ff29f1c688d0c41cf7a4630b5fa8d1d75e4b2db8a43fc"),
0x1cc03c:(8,"b95ee48a454db30adec4ef76bc5488b00c5da6325b2a6d0c8b1f9954da92e696")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/0d/03870d80.c":"5f5fc25b854aba4efc6ba0c5a564ebeb6e2fb222",
"derived/3.0.3/ghidra12.2/c/0b/03870b80.c":"700e4491c0deb65221ba6eb1c4174dbe4d111745",
"derived/3.0.3/ghidra12.2/c/9d/03c09d18.c":"f8b0c4013a0f8416b64ad7a9f6117b5b3fb836da",
"derived/3.0.3/ghidra12.2/c/bf/002cbfb0.c":"97fc9c4e61199ebee0758b8566aa0bcc32cc2f27",
"derived/3.0.3/ghidra12.2/c/47/00244730.c":"f870f9b61ee9f898a8396411b335e35fc6235f12",
"derived/3.0.3/ghidra12.2/c/d6/0022d6ec.c":"816db4f4b69bdc55d7228973b664fc463395bae1",
"derived/3.0.3/ghidra12.2/c/a0/0030a004.c":"908de9db2e68c3b285ea1ee07a78a51d0fc50da7",
"derived/3.0.3/ghidra12.2/c/d5/0024d5f4.c":"d8c14dd409eb67e0c343d66d04ff329de5a801b0",
"derived/3.0.3/ghidra12.2/c/0b/00240b90.c":"97471f8e57103907331d536f70c3040dcf8ba58e"}
TARGETS={0x3770d80:"reset_composite",0x3770b80:"construct_composite",0x3b09d18:"reset_registry_object",0x1cbfb0:"reset_wrapper_c",0x144730:"reset_wrapper_a",0x12d6ec:"reset_wrapper_b",0x20a004:"reset_c",0x14d5f4:"reset_a",0x140b90:"reset_b"}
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
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            lo=max(start,x-0x30);hi=min(end,x+0x80)
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(lo,hi-lo)})
    refs=[{"slot":hex(q),"target":hex(r["addend"]),"name":TARGETS[r["addend"]]} for q,r in rel.items() if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and r.get("addend") in TARGETS]
    controls=[(0x3770b80,0x3770d80,0x3770d80),(0x3b09d18,0x3b0a100,0x3770d80),(0x3770d80,0x3770f04,0x1cbfb0),(0x3770d80,0x3770f04,0x144730),(0x3770d80,0x3770f04,0x12d6ec)]
    for lo,hi,t in controls:
        if not any(lo<=int(e["site"],16)<hi and int(e["target"],16)==t for e in edges):raise ValueError("reset edge missing "+hex(t))
    layouts=[{"discriminator":i,"wrapper":hex(w),"copy_base":hex(w+a),"payload":hex(w+a+p),"capacity":n,"length":hex(w+a+l)} for i,w,a,p,n,l in ((0,0x5130,0x50,0xa6c,0x170,0xbdc),(1,0x20d8,8,0x30,0x200,0x230),(2,0x6438,8,0x5c,0x180,0x1dc))]
    data={"schema":"acnh303-join-destination-lifecycle-v1","verified_bodies":len(BODIES),"body_bytes":sum(n for n,h in BODIES.values()),"source_blobs":SOURCES,"layouts":layouts,"direct_edges":edges,"relative_refs":refs,"windows":{name:window(x,0x300) for x,name in TARGETS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Copy layout is source-backed; reset windows are bounded, not complete CFGs. A reset path does not establish interleaving or the lifetime of a particular selected record. No live identity data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_DESTINATION_LIFECYCLE",json.dumps({"bodies":len(BODIES),"sources":len(SOURCES),"layouts":len(layouts),"edges":len(edges),"refs":len(refs),"controls":len(controls)}))
if __name__=="__main__":main()
