#!/usr/bin/env python3
"""Pin mode1 record conversion, extract parser receiver and bounded payload extraction."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={0x14d9e4:(8,"d60c548e22f29b67a32d78da1ca68084585d4bea1d736e16b6ce6a98526be6c7"),0x14d9ec:(304,"c836e801ec25b31b46db6d5e2d939bf2c8f224be046ab233708cdb8a5c5b96d5")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/05/002505e8.c":"13d877b150049c98e450e19f96ad444e0a7140a8",
"derived/3.0.3/ghidra12.2/c/02/002502f8.c":"e6aef71e00f0c995b14fc2b50c0d173591ace53c",
"derived/3.0.3/ghidra12.2/c/b4/0025b4e8.c":"f2941899843dff55260072d0aad63795bb1268f1",
"derived/3.0.3/ghidra12.2/c/b3/0025b394.c":"c89f9ec5456b85b0435e78076897d384fcd22ae5",
"derived/3.0.3/ghidra12.2/c/cf/0024cf50.c":"1b235fa78b64f7977a51c287bf2847ea7e1470cf"}
HELPERS={0x1505e8:0x80,0x1502f8:0xa0,0x15b4e8:0x180,0x15b394:0x154,0x14cf50:0xa0,0x14d9ec:0x130}
CONTROLS={(0x14da5c,0x1505e8),(0x14daac,0x1502f8)}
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
    for q,t in ((0x4742e78,0x14d9ec),(0x4742e80,0x14d9e4)):
        if resolve(q)!=t:raise ValueError("slot drift "+hex(q))
    got=0x4acba10;root=resolve(got)
    if not isinstance(root,int):raise ValueError("parser GOT unresolved")
    aliases={q for q in rel if resolve(q)==root}|{root}
    targets=set(HELPERS);edges=[];refs=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+4*sx(w&0x3ffffff,26)
            if t in targets:edges.append({"site":hex(x),"target":hex(t),"window":window(max(start,x-0x20),min(end,x+0x24)-max(start,x-0x20))})
        if w&0x9f000000!=0x90000000:continue
        rd=w&31;page=(x&~0xfff)+(sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21)<<12)
        if not any((q&~0xfff)==page for q in aliases):continue
        for delta in range(4,0x24,4):
            if x+delta>=end:break
            q=struct.unpack_from("<I",code,i*4+delta)[0]
            if (q>>5)&31!=rd:continue
            op=q&0xffc00000
            if op==0x91000000:t=page+((q>>10)&0xfff);form="ADD"
            elif op in (0xf9400000,0xf9000000):t=page+((q>>10)&0xfff)*8;form="LDR" if op==0xf9400000 else "STR"
            else:continue
            if t in aliases:
                lo=max(start,x-0x20);hi=min(end,x+delta+0x60)
                refs.append({"site":hex(x),"use":hex(x+delta),"target":hex(t),"form":form,"window":window(lo,hi-lo)})
    actual={(int(e["site"],16),int(e["target"],16)) for e in edges}
    if not CONTROLS<=actual:raise ValueError("conversion controls missing")
    if not any(r["site"]=="0x14da44" and r["use"]=="0x14da54" and r["target"]==hex(got) for r in refs):raise ValueError("parser root control missing")
    for f in (0x1505e8,0x15b394):
        if not any(f<=x<f+HELPERS[f] and t==0x15b4e8 for x,t in actual):raise ValueError("parser helper edge missing "+hex(f))
    data={"schema":"acnh303-join-record-payload-parser-v1","source_blobs":SOURCES,"range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"parser_got":hex(got),"parser_root":hex(root),"aliases":[hex(q) for q in sorted(aliases)],"address_candidates":refs,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"helper_windows":{hex(x):window(x,n) for x,n in HELPERS.items()},"runtime_verified":False,"production_eligible":False,"limits":"Static bounded address candidates do not prove receiver provenance. Extraction output not independently identified as island identity. No live values or runtime arrival proof."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_RECORD_PAYLOAD_PARSER",json.dumps({"sources":len(SOURCES),"ranges":len(RANGES),"edges":len(edges),"root_candidates":len(refs)}))
if __name__=="__main__":main()
