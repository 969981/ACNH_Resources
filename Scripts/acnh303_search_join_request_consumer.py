#!/usr/bin/env python3
"""Verify join dispatch behavior and inventory request-owner consumers."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={0x1c4c680:(1832,"c404b6048c6763ba8a087325bef1649cc820f7a9071ea583b1a0fe65c071e15f"),0x1c50d94:(296,"563568d61fa5e45575d215aaf4007d9485bf71c99d0f719d8a36447b51aa741a")}
TABLES={0x4959748:[0x1c50d94,0x1c50d9c,0x1c50dac],0x4959760:[0x1c50dbc,0x1c50dc4,0x1c50dfc],0x4959778:[0x1c50e34,0x1c50e3c,0x1c50e44],0x4959790:[0x1c50e4c,0x1c50e54,0x1c50e64,0x1c50e74,0x1c50e84],0x49597b8:[0x1c50e94,0x1c50e9c,0x1c50ea4,0x1c50eac,0x1c50eb4]}
SOURCES={"derived/3.0.3/ghidra12.2/c/18/01d41828.c":"042eaad9d045be6ce7073873dc8d61fb0fde9f44","derived/3.0.3/ghidra12.2/c/50/01dc5020.c":"179f28b00ff71030f5ff95595da31916870ba78a","derived/3.0.3/ghidra12.2/c/c6/01d4c680.c":"a093c0d7ad3ad21bb43a3864e3e86b5820bc9675"}
ANCHORS={0x1c4c6d4:"bf7f39a9bf7f3aa9",0x1c4c6ec:"bf7f3ba9",0x1c4c700:"bf7f3ca9",0x1c4c7f8:"a1233129287301d008e943f9a1060054000140f9e2230091ff4301b95dc8019420160036",0x1c4c8d8:"000140f9e2230091ff3b01b940c7019400190036",0x1c4cc08:"287301d06923009108e940f9ab035af87a230191e0031aaa2c2540a977e20d91aa8358f81c0140f9981741f989af1ea9a8a77aa98ab31da988a71fa9a8a77ba9880701f9a8ab7ca9890b01f9880f01f9",0x1c4ccf4:"28008052df02007288430739"}
STATES={"connect":(0x1c44764,0x188),"wait_entry":(0x1c44ae0,0x188),"entry":(0x1c44c68,0xc4),"join_game":(0x1c44fe8,0x260),"alternate_publisher":(0x1cc5020,0x200)}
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
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    for t,vec in TABLES.items():
        if [resolve(t+i*8) for i in range(len(vec))]!=vec:raise ValueError("slot drift "+hex(t))
    got=0x4ab21d0;root=resolve(got)
    if not isinstance(root,int):raise ValueError("request root unresolved")
    aliases={q for q in rel if resolve(q)==root};targets=aliases|{root};pages={q&~0xfff for q in targets}
    refs=[]
    # Bounded address formation plus nearby offsets: candidate inventory only.
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        hits=[]
        if kind==0x10000000:
            t=x+imm
            if t in targets:hits.append((x,t,"ADR"))
        else:
            page=(x&~0xfff)+(imm<<12)
            if page not in pages:continue
            for off in range(4,0x30,4):
                if x+off>=end:break
                q=struct.unpack_from("<I",code,i*4+off)[0]
                if (q>>5)&31!=rd:continue
                op=q&0xffc00000
                if op==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
                elif op==0xf9400000:t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR"
                else:continue
                if t in targets:hits.append((x+off,t,form))
        for use,t,form in hits:
            lo=max(start,x-0x20);hi=min(end,use+0x100)
            ins=window(lo,hi-lo)
            offsets=[r for r in ins if any(k in r["instruction"] for k in ("#0x1d0]","#0x1d8]","#0x1dc]","#0x1e0]","#0x228]","#0x230]"))]
            refs.append({"site":hex(x),"use":hex(use),"target":hex(t),"form":form,"nearby_offsets":offsets,"window":ins if offsets else []})
    if not any(r["site"]=="0x1c4cc08" and r["target"]==hex(got) for r in refs):raise ValueError("publication positive control missing")
    data={"schema":"acnh303-search-join-request-consumer-v1","source_blobs":SOURCES,"range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"anchors":len(ANCHORS),"verified_slots":sum(map(len,TABLES.values())),"request_root":hex(root),"root_aliases":[hex(q) for q in sorted(aliases)],"address_candidates":refs,"windows":{k:window(x,n) for k,(x,n) in STATES.items()},"runtime_verified":False,"production_eligible":False,"limits":"Nearby offsets do not prove receiver provenance or complete CFG. No live testing, actual identifiers or production modification."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_REQUEST_CONSUMER",json.dumps({"slots":sum(map(len,TABLES.values())),"ranges":len(RANGES),"anchors":len(ANCHORS),"sources":len(SOURCES),"root_aliases":len(aliases),"candidates":len(refs),"offset_candidates":sum(bool(r["nearby_offsets"]) for r in refs)}))
if __name__=="__main__":main()
