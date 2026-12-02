#!/usr/bin/env python3
"""Verify search-ready callback registration and inspect completion/dispatch paths."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
 0x3afd1b0:(616,"1b12103215ae68b591be295f589a87f0e0f99562357f311e46ac2ce0e0825913"),
 0x3afd420:(512,"294980337f70d19808197b66a0ddcc28c1024f0e6d5c396c1e5a0616c056ff54"),
 0x5c641c:(48,"aabd23710fca5e22a2fe3898722229b7d93ee5d9d40c27b5cdb24fcb76432b74")}
ANCHORS={0x3afb870:"f40300aab7350094743e00f9",0x3afc4c4:"a87d00d0086543f9000140f9a00000b4080040f9e1430091083d40f900013fd6",
 0x3afd204:"c80240f9141d40f9683e40f9010140f9880240f9085d40f90e000014c80240f9142140f9683e40f9010140f9880240f9085940f907000014c80240f9142540f9683e40f9010140f9880240f9084540f9e00314aa00013fd6",
 0x3afd464:"c80240f9141d40f9683e40f9010140f9880240f9e00314aa085d40f900013fd6"}
GOT={0x4ab26c8:"policy_root",0x4acb7d8:"interface_registry",0x4acb868:"participant_job_member",0x4acb8a8:"participant_job_vptr"}
TARGETS={0x3afd1b0:"find_match_ready",0x3afd420:"find_participant_ready",0x3afd648:"find_match_done",0x3afd6f8:"matching",0x3b01a60:"find_job_submit",0x37755f4:"participant_job_submit",0x3b02264:"find_job_member",0x3b09480:"update",0x3b09a50:"dispatch"}
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    c=a.root/"derived/3.0.3/ghidra12.2/c/ad/03bfad3c.c"
    b=c.read_bytes()
    if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!="0b4c8495ae8ceab4eef6668ae310e78ea2bc6d28":raise ValueError("state registration source drift")
    for k in ("State::cFindMatchReady","State::cFindParticipantMatchReady","State::cFindMatchDone","LAB_03bfd648"):
        if k.encode() not in b:raise ValueError("state registration missing "+k)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    def around(x):
        lo=max(start,x-0x40);hi=min(end,x+0xc0);return window(lo,hi-lo)
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    if resolve(0x4ab26c8)!=0x59ec3f8:raise ValueError("policy root drift")
    got=[]
    for q,name in GOT.items():
        v=resolve(q)
        got.append({"slot":hex(q),"name":name,"raw":checked(q,8).hex(),"relocation":rel.get(q),"relative_target":hex(v) if v is not None else None,
                    "code_window":window(v,min(0x100,end-v)) if isinstance(v,int) and start<=v<end and v%4==0 else []})
    edges=[];addresses=[];pages={t&~0xfff for t in TARGETS}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+sx(w&0x3ffffff,26)*4
            if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":around(x)})
        kind=w&0x9f000000
        if kind not in (0x10000000,0x90000000):continue
        imm=sx(((w>>5)&0x7ffff)<<2|((w>>29)&3),21);rd=w&31
        if kind==0x10000000:
            t=x+imm
            if t in TARGETS:addresses.append({"site":hex(x),"target":hex(t),"kind":"ADR","window":around(x)})
        else:
            page=(x&~0xfff)+(imm<<12)
            if page not in pages:continue
            for off in range(4,0x20,4):
                if x+off>=end:break
                q=struct.unpack_from("<I",code,i*4+off)[0]
                if (q>>5)&31==rd and q&0xffc00000==0x91000000:
                    t=page+((q>>10)&0xfff)
                    if t in TARGETS:addresses.append({"site":hex(x),"use":hex(x+off),"target":hex(t),"kind":"ADRP_ADD","window":around(x)})
    for site,target in ((0x3afd290,0x3b01a60),(0x3afd4bc,0x37755f4)):
        if not any(e["site"]==hex(site) and e["target"]==hex(target) for e in edges):raise ValueError("missing submit edge")
    refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    windows={"find_match_done":window(0x3afd648,0xb0),"participant_tail":window(0x3afd620,0x28),
             "matching_entry":window(0x3afd6f8,0x180),"find_submit":window(0x3b01a60,0x300),
             "participant_submit":window(0x37755f4,0x300),"find_job_member":window(0x3b02264,0x180),
             "policy_provider_context":window(0x5c6200,0x280)}
    data={"schema":"acnh303-search-ready-dispatch-v1","anchors":len(ANCHORS),"range_hashes":len(RANGES),"got":got,"edges":edges,"address_candidates":addresses,"relative_references":refs,"windows":windows,
          "runtime_verified":False,"production_eligible":False,"limits":"Static registration and bounded windows; no actual callback execution, dynamic provider vptr, or selected-target identity proof."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_READY_DISPATCH",json.dumps({"anchors":len(ANCHORS),"ranges":len(RANGES),"got":len(got),"edges":len(edges),"addresses":len(addresses),"refs":len(refs)}))
if __name__=="__main__":main()
