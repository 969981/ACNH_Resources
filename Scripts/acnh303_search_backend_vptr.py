#!/usr/bin/env python3
"""Pin search state map and wrapper slots; inventory backend vptr address candidates."""
import argparse,hashlib,json,struct,re
from pathlib import Path
STATE_MAP=[26,26,26,26,8,9,10,11,26,26,26,26,26,26,26,26]
VECTOR=[0x5bfdf8,0x5bfe00,0x3afac80,0x3afac90,0x3afaca0,0x3afacb0,0x3afaccc,0x5bfe08,0x5bfe10,0x3b09b70,0x3afacdc,0x3b09b8c,0x3b09bb8,0x3b09c88,0x3b09ca4,0x3b00f4c,0x3afad3c,0x3b008cc,0x3b00b88,0x3b00b8c,0x3b00ec8,0x3b00f38,0x3b00ba0]
WRAPPERS={0x4a7c468:[0x3b01bf0,0x3b01c4c,0x5d4c74],0x4a60280:[0x3776484,0x37764e0,0x5d4c74],0x4a7c9c0:[0x3b09a50,0x3b09a80,0x3b09b20]}
BODIES={0x3b01bf0:(92,"867f6720e2ba6592693fe2dba8e59058833f065effafc5cdf7c8120060aad71c"),0x3776484:(92,"867f6720e2ba6592693fe2dba8e59058833f065effafc5cdf7c8120060aad71c"),0x3b09a50:(48,"52b4377681b3ac0186608aaff0c0852304b4b5a88565658d0947bdfce7bee404")}
RANGES=[(0x47f9860,0x47f99a0),(0x4a7c200,0x4a7c340)]
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    source=(a.root/"derived/3.0.3/ghidra12.2/c/ad/03bfad3c.c").read_bytes()
    if hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()!="0b4c8495ae8ceab4eef6668ae310e78ea2bc6d28":raise ValueError("state source drift")
    names=re.findall(rb'pcStack_48 = "(State::[^"]+)";',source)
    if len(names)!=35:raise ValueError("state name count")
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
    def slots(lo,hi):
        return [{"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(v) if isinstance(v:=resolve(q),int) else None} for q in range(lo,hi,8)]
    if list(struct.unpack("<16I",checked(0x40e84e0,64)))!=STATE_MAP:raise ValueError("state map drift")
    state=[{"result":i,"state":v,"name":names[v].decode(),"selected":bool(0x80f7&(1<<i))} for i,v in enumerate(STATE_MAP)]
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("wrapper drift "+hex(x))
    for t,vec in WRAPPERS.items():
        if [resolve(t+i*8) for i in range(3)]!=vec:raise ValueError("wrapper slot drift")
    for t in (0x47f98e8,0x4a7c288):
        if [resolve(t+i*8) for i in range(len(VECTOR))]!=VECTOR:raise ValueError("backend vector drift")
    # Search all aligned address points in bounded neighborhoods, not presumed table starts.
    addresses={q for lo,hi in RANGES for q in range(lo,hi,8)}
    aliases={q:resolve(q) for q in rel if resolve(q) in addresses}
    targets=addresses|set(aliases);pages={q&~0xfff for q in targets}
    refs=[]
    def emit(x,t,kind,use=None):
        lo=max(start,x-0x30);hi=min(end,x+0x70)
        refs.append({"site":hex(x),"use":hex(use) if use is not None else None,"address":hex(t),"candidate_address_point":hex(aliases.get(t,t)),"form":kind,"window":window(lo,hi-lo)})
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in targets:emit(x,t,"ADR")
            continue
        page=(x&~0xfff)+(imm<<12)
        if page not in pages:continue
        for off in range(4,0x20,4):
            if x+off>=end:break
            q=struct.unpack_from("<I",code,i*4+off)[0]
            if (q>>5)&31!=rd:continue
            op=q&0xffc00000
            if op==0x91000000:t=page+((q>>10)&0xfff);form="ADRP_ADD"
            elif op==0xf9400000:t=page+(((q>>10)&0xfff)*8);form="ADRP_LDR"
            else:continue
            if t in targets:emit(x,t,form,x+off)
    data={"schema":"acnh303-search-backend-vptr-v1","state_map":state,"wrapper_slots":9,"wrapper_hashes":3,
          "identical_backend_vector_slots":len(VECTOR),"backend_neighborhoods":[slots(lo,hi+0x20) for lo,hi in RANGES],
          "aliases":[{"slot":hex(q),"target":hex(v)} for q,v in sorted(aliases.items())],
          "address_candidates":refs,"candidate_methods":[{"target":hex(t),"window":window(t,min(0x180,end-t))} for t in VECTOR if start<=t<end],
          "participant_shared_tail":window(0x3773b90,0x4d8),"matching_tail":window(0x3afd938,0x190),
          "runtime_verified":False,"production_eligible":False,
          "limits":"Candidate table neighborhoods only, no proof of dynamic vptr or register liveness. Static dispatch is not actual callback execution."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_BACKEND_VPTR",json.dumps({"state_entries":len(state),"selected":sum(x["selected"] for x in state),"wrapper_slots":9,"vector_slots":len(VECTOR),"aliases":len(aliases),"address_candidates":len(refs)}))
if __name__=="__main__":main()
