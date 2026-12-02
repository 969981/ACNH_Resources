#!/usr/bin/env python3
"""Trace selected search-result lifetime through join preparation, without assuming identity capture."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/c6/01d4c680.c":"a093c0d7ad3ad21bb43a3864e3e86b5820bc9675",
"derived/3.0.3/ghidra12.2/c/cb/0271cbc0.c":"92702d39f31a3edffbdc7d13e06a0c21b0618985",
"derived/3.0.3/ghidra12.2/c/91/02719178.c":"91390d798ed9a6db08d5c5b82796f26e680efc41",
"derived/3.0.3/ghidra12.2/c/ab/0271abb8.c":"1cfc82a25594b8b868023975f30a7bacc4aca7af",
"derived/3.0.3/ghidra12.2/c/78/01d9781c.c":"660a0179deef1b69c44dd03857813745a7f74a63",
"derived/3.0.3/ghidra12.2/c/75/020b7510.c":"2f881a07084e5664f341988d38f4f82b6f1fd036",
"derived/3.0.3/ghidra12.2/c/e1/0265e130.c":"388b4b0a1f86093091cf1f83cc1becae12e9ec2e"}
ANCHORS={0x1fb765c:"e003172ae10318aab39a1694",0x255e144:"e00301aaf40301aa612c0094",0x26367bc:"680a40f909279852e00315aae10313aa0201098b5e8bff97",0x26e1cfc:"88a640a92801088b092798520001098be51efa97"}
# Only known bounded neighborhoods. Do not infer a full table boundary.
TABLES={0x4959748:3,0x4959760:3,0x4959778:3,0x4959790:5,0x49597b8:5}
TARGETS={0x1c4c680:"join_prepare",0x1cbe5e4:"ordinary_result_read",0x1cbe988:"alternate_result_read",0x2619548:"identity_descriptor",0x2619178:"identity_array_six",0x261abb8:"identity_array_two",0x261cbc0:"embedded_identity",0x1c9781c:"identity_copy"}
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
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("bridge anchor drift "+hex(x))
    tables=[]
    targets=dict(TARGETS)
    for t,n in TABLES.items():
        rows=[]
        for i in range(n):
            q=t+i*8;v=resolve(q);ok=isinstance(v,int) and start<=v<end and v%4==0
            rows.append({"index":i,"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(v) if ok else None,"window":window(v,min(0x100,end-v)) if ok else []})
            if ok:targets.setdefault(v,"join_dispatch_candidate")
        tables.append({"start":hex(t),"neighbors":rows})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            item={"site":hex(x),"target":hex(t),"name":targets[t]}
            if t in (0x1c4c680,0x1cbe5e4,0x1cbe988,0x2619548):
                lo=max(start,x-0x50);hi=min(end,x+0x80);item["window"]=window(lo,hi-lo)
            edges.append(item)
    for t in (0x1cbe5e4,0x1cbe988):
        if not any(0x1c4c680<=int(e["site"],16)<0x1c4cda8 and int(e["target"],16)==t for e in edges):raise ValueError("join reader control missing "+hex(t))
    refs=[{"slot":hex(q),"target":hex(v),"name":targets[v]} for q in rel if (v:=resolve(q)) in targets]
    data={"schema":"acnh303-search-join-identity-v1","source_blobs":SOURCES,"bridge_anchors":len(ANCHORS),"tables":tables,"edges":edges,"relative_refs":refs,
          "windows":{"join_prepare":window(0x1c4c680,0x728),"join_request_publish":window(0x1c4cc08,0x19c),
            "join_action":window(0xc76a04,0x1f0),"descriptor_array_six":window(0x2619178,0x3d0),"descriptor_array_two":window(0x261abb8,0x400),
            "identity_copy":window(0x1c9781c,0x280)},
          "runtime_verified":False,"production_eligible":False,"limits":"Fixed windows, not asserted full body boundaries. Static lookup index or copied local data does not prove independent selected-target identity. No live identity values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_JOIN_IDENTITY",json.dumps({"sources":len(SOURCES),"anchors":len(ANCHORS),"neighbor_slots":sum(TABLES.values()),"edges":len(edges),"refs":len(refs)}))
if __name__=="__main__":main()
