#!/usr/bin/env python3
"""Pin original join consumer, connection gates, and selected-record copy dispatch."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={
0x1b9f1c0:(780,"f3f10b4ace762a74c4e117e793e9e00a2cc45eb8e357f3e0aafbd6bdfd9c62c3"),
0x1b9f4cc:(468,"86d27305748d824e2ad30ff4b31f94cc4d040f468260c64f2b8d8e20575bf702"),
0x1c4493c:(384,"fa8e003763fcc57e7db4691e3617ee87400a865f815e4e9ac87630a61c7cf65b"),
0x1c56d94:(4,"110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
0x1c56d98:(32,"db9b87dc6a56aadf79f3c72e4ac9994b439f6207583a8e736fda2ef2ec1b8655"),
0x1c544a8:(212,"e3a7893c87c8cbed3fc2b46d0e87954782a8dada30c0b4eee450add9cce34bc2"),
0x1c5457c:(160,"cb1a3d08c2f55084aa1f5aff93c03f35b867181211188c54c5ebb6a4442436e1")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/23/03872304.c":"3b8c3c93d6f865f0e09108087f8a56e4f4bd1b35",
"derived/3.0.3/ghidra12.2/c/a7/03bfa7b0.c":"2fa1e6313e96751bc1c716765356c55d843db573",
"derived/3.0.3/ghidra12.2/c/44/01d544a8.c":"994793418e9d443da4aaad50fd5dabfeaef40145",
"derived/3.0.3/ghidra12.2/c/45/01d5457c.c":"b25a6067facacc080180411804e51338a0c59de9",
"derived/3.0.3/ghidra12.2/c/47/00244758.c":"30feec3baf470adae47f9bfbeefc55be0a1a7091",
"derived/3.0.3/ghidra12.2/c/d6/0022d6dc.c":"01c7f1ca116acca87d86e70d717c94a2ee0dc7f0",
"derived/3.0.3/ghidra12.2/c/c0/002cc03c.c":"5a42143265133862e24c2e2bb02fd1e3b0fa9a88",
"derived/3.0.3/ghidra12.2/c/d4/0024d44c.c":"69d11e183e4e5a347cc28bee5e6abefd77c6b92a",
"derived/3.0.3/ghidra12.2/c/0d/00240d34.c":"5fdf9dc2d197c8e550ffedc99b35a5cbcde1517c",
"derived/3.0.3/ghidra12.2/c/a0/0030a074.c":"41f42fd03a234903321cee1a40488ae9163f94c0"}
FLOW={0x49558c8:0x1c56d94,0x49558d8:0x1c56d98,0x49558e8:0x1c544a8,0x49558f8:0x1c5457c}
TARGETS={0x3772304:"selected_source_copy_dispatch",0x3afa7b0:"backend_command_request",0x144758:"copy_wrapper_a",0x12d6dc:"copy_wrapper_b",0x1cc03c:"copy_wrapper_c",0x14d44c:"copy_a",0x140d34:"copy_b",0x20a074:"copy_c"}
CONTROLS={(0x1b9f318,0x3772304),(0x1b9f348,0x3772304),(0x1b9f354,0x3afa7b0)}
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
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    for q,v in FLOW.items():
        if resolve(q)!=v or checked(q+8,8)!=bytes(8) or q+8 in rel:raise ValueError("flow descriptor drift "+hex(q))
    if resolve(0x4ab21d0)!=0x5258908:raise ValueError("root drift")
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t]})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("missing join copy edges")
    # Bounded source windows, not inferred full function boundaries.
    windows={name:window(x,0x300 if x==0x3772304 else 0x240) for x,name in TARGETS.items()}
    data={"schema":"acnh303-join-selected-record-binding-v1","verified_bodies":len(BODIES),"body_bytes":sum(n for n,h in BODIES.values()),"source_blobs":SOURCES,"verified_flow_descriptors":len(FLOW),"direct_edges":edges,"windows":windows,
          "runtime_verified":False,"production_eligible":False,"limits":"Selected-record reread and lower copy paths are static evidence. No guarantee of immutable identity, synchronized generation, or successful arrival; no live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_SELECTED_RECORD_BINDING",json.dumps({"bodies":len(BODIES),"bytes":data["body_bytes"],"sources":len(SOURCES),"descriptors":len(FLOW),"edges":len(edges)}))
if __name__=="__main__":main()
