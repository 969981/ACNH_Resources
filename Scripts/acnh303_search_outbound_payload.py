#!/usr/bin/env python3
"""Verify backend owner binding candidates and extract outbound payload dispatch tables."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={0x5bfc48:(336,"f76039c82544d2d6fd402bada15edbd994781dc6dfe0fb03dbb0c3e7750d2d2a"),
0x3b018fc:(248,"636fe7a606a2454f571c07de5c4bdc3045f781de84a3e181d91870bcf6f257c2"),
0x3b03540:(64,"063e868acb080c7f9347d879e1152abeb6f9eba2d27edb351a0b5ab0abaf66c4"),
0x3b036bc:(88,"6491ee35d845c9bc6b1de17d764983302b837d883a5cc478841867a00c8cd07f")}
SOURCES={
"derived/3.0.3/ghidra12.2/c/18/03c0189c.c":"89b18a66562704565b66ec210342a2d416169571",
"derived/3.0.3/ghidra12.2/c/18/03c018fc.c":"9cf5078d34499c547ed773f051003bb05f3a60be",
"derived/3.0.3/ghidra12.2/c/19/03c019f4.c":"2df02954e630fe9020c3c33e032a6f994260aebb",
"derived/3.0.3/ghidra12.2/c/de/01d4de8c.c":"e84d41816db6ad654a078878c67ec74a514ea3ab",
"derived/3.0.3/ghidra12.2/c/e0/01d4e024.c":"55a7bc932feae6fa856e85dee4d99ee230204d7f"}
TABLES={0x49597e0:"outbound_serializer",0x49597f0:"initialize_payload",0x4959800:"populate_payload_a",0x4959810:"populate_payload_b"}
TARGETS={0x1c4de8c:"outbound_payload_publish",0x1c4e024:"outbound_payload_prepare",0x3b03540:"owner_store",0x5bf3f0:"factory_a"}
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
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
    if resolve(0x4ab21d8)!=0x59ec400:raise ValueError("root alias drift")
    tables=[]
    targets=dict(TARGETS)
    for t,name in TABLES.items():
        slots=[]
        for i in range(2):
            q=t+i*8;v=resolve(q)
            ok=isinstance(v,int) and start<=v<end and v%4==0
            slots.append({"index":i,"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(v) if ok else None,"window":window(v,min(0x240,end-v)) if ok else []})
            if ok:targets[v]=name+"_"+str(i)
        tables.append({"table":hex(t),"name":name,"slots":slots})
    edges=[];address_candidates=[];owner_refs=[]
    root_targets={0x59ec400,0x4ab21d8};pages={q&~0xfff for q in set(targets)|root_targets}
    def around(x):
        lo=max(start,x-0x40);hi=min(end,x+0x90);return window(lo,hi-lo)
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+sx(w&0x3ffffff,26)*4
            if t in targets:edges.append({"site":hex(x),"target":hex(t),"name":targets[t],"window":around(x)})
        kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in targets:address_candidates.append({"site":hex(x),"target":hex(t),"form":"ADR","window":around(x)})
            if t in root_targets:owner_refs.append({"site":hex(x),"target":hex(t),"form":"ADR"})
            continue
        page=(x&~0xfff)+(imm<<12)
        if page not in pages:continue
        for off in range(4,0x20,4):
            if x+off>=end:break
            q=struct.unpack_from("<I",code,i*4+off)[0]
            if (q>>5)&31!=rd:continue
            op=q&0xffc00000
            if op==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
            elif op in (0xf9400000,0xf9000000):t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR" if op==0xf9400000 else "ADRP_STR"
            else:continue
            if t in targets:address_candidates.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"form":form,"window":around(x)})
            if t in root_targets:owner_refs.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"form":form})
    refs=[{"slot":hex(q),"target":hex(v),"name":targets[v]} for q in rel if (v:=resolve(q)) in targets]
    data={"schema":"acnh303-search-outbound-payload-v1","range_hashes":len(RANGES),"source_blobs":SOURCES,
          "tables":tables,"direct_edges":edges,"address_candidates":address_candidates,"relative_references":refs,
          "root_address_candidates":owner_refs,
          "windows":{"outbound_publish":window(0x1c4de8c,0x198),"outbound_prepare":window(0x1c4e024,0x280),
            "owner_constructor_predecessor":window(0x3b03280,0x160),"type_getter_b":window(0x3b019f4,0x80),"type_getter_a":window(0x5bfd98,0x58)},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Pinned static C exports and native ranges; bounded table windows and address candidates are not full CFG/liveness proof. Outbound payload staging is not proof of actual host advertisement or identity equality."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_OUTBOUND_PAYLOAD",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"slots":8,"resolved":sum(s["target"] is not None for t in tables for s in t["slots"]),"edges":len(edges),"address_candidates":len(address_candidates),"root_candidates":len(owner_refs),"refs":len(refs)}))
if __name__=="__main__":main()
