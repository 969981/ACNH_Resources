#!/usr/bin/env python3
"""Verify search header copy paths and inventory candidate upstream writers."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={
 0x1cc0280:(376,"3f6582fc9f82cc02e8e80eb9bf5a81682279a6f8baf9ba56c5b75550be23e562"),
 0x1cc00f0:(388,"e0d5d12787b025163695d6ae8045568438bda2376d3d3ed5217d4cae050375bf"),
 0x1cbfc40:(388,"cbb47d8ba91fcb703561ddac514ebab7d72b86db93acce3100a0c6b420f4d53d"),
 0x1cbfdd0:(388,"f35a2caf8da1b5f41753b88788d5c27b87b54190afe57ffab40ae9f497319cae"),
 0x1cbff60:(388,"74777b328f3eb1f743d4bd07da1a4aa84ea4ba8ce65f682856ad8fa463be21bf"),
 0x1cc0400:(376,"e22a2fd783b8eb6437f3fc08b0ba2b9dc5e0625e4c80792703c31267f7147bfa")}
HEADERS={
 0x1c51dac:"4a0c40f948a440a94b8040392b800039292801a9280400f9",
 0x1c51f00:"48a440a94a0c40f94b2040b90b2000b9092801a9080400f9",
 0x1c52060:"4a0c40f948a440a94b8040392b800039292801a9280400f9",
 0x1c521bc:"48a440a94a0c40f94b2040b90b2000b9092801a9080400f9",
 0x1cc0740:"28a440a92a0c40f92b8040396b820039692a01a9680600f9",
 0x1cc07ac:"28a440a92a0c40f92b2040b96b2200b9680600f9692a01a9",
 0x1cc0844:"6a0e40f968a640a96b8240398b820039892a01a9880600f9",
 0x1cc08ac:"68a640a96a0e40f96b2240b98b2200b9892a01a9880600f9",
 0x1c518a0:"4a0c40f948a440a94b8040392b800039292801a9280400f9",
 0x1c51a04:"48a440a94a0c40f94b2040b90b2000b9092801a9080400f9",
 0x1cc05e8:"6a0e40f968a640a96b8240398b820039892a01a9880600f9",
 0x1cc0658:"68a640a96a0e40f96b2240b98b2200b9892a01a9880600f9"}
TARGETS={0x1b99c60:"publish",0x1cbe5e4:"ordinary_read",0x1cbe988:"cloud_read",0x1c4c680:"join_submit",
         0x1c4e1b0:"session_admission",0x1b91700:"identity_history_update"}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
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
        lo=max(start,x-0x40);hi=min(end,x+0x84);return window(lo,hi-lo)
    bodies=[]
    for x,(n,h) in BODIES.items():
        b=checked(x,n)
        if hashlib.sha256(b).hexdigest()!=h or b[-4:]!=bytes.fromhex("c0035fd6"):raise ValueError("annotation body drift "+hex(x))
        bodies.append({"rva":hex(x),"size":n,"sha256":h})
    for x,h in HEADERS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("header copy drift "+hex(x))
    # Candidate operand forms only: no object identity inferred from displacement.
    hits=[];edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;op=w&0xffc00000;imm=(w>>10)&0xfff;rn=(w>>5)&31
        if rn!=31:
            kind=None
            if op==0xb9000000 and imm*4==0xbf4:kind="payload_length_store"
            elif op==0x39000000 and imm==0xdf8:kind="validity_byte_store"
            elif op==0x91000000 and imm==0xbf8:kind="payload_address"
            elif op==0xf9000000 and imm*8 in (0xc00,0xc08,0xc10):kind="header_qword_store"
            if kind:hits.append({"rva":hex(x),"address":x,"kind":kind,"rn":rn,"raw":w.to_bytes(4,"little").hex()})
        if w&0x7c000000==0x14000000:
            d=w&0x3ffffff
            if d&0x2000000:d-=0x4000000
            t=x+d*4
            if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":around(x)})
    if not any(e["site"]=="0x1b9f050" and e["target"]=="0x1b99c60" for e in edges):raise ValueError("publication control missing")
    clusters=[]
    for i,h in enumerate(hits):
        nearby=[]
        for j in range(i+1,len(hits)):
            k=hits[j]
            if k["address"]>h["address"]+0x100:break
            if k["rn"]==h["rn"]:nearby.append(k)
        kinds={h["kind"],*(k["kind"] for k in nearby)}
        if len(kinds)>=2:
            clusters.append({"start":h["rva"],"same_register_number":h["rn"],"kinds":sorted(kinds),"hits":[h]+nearby,"window":around(h["address"])})
    data={"schema":"acnh303-search-advertisement-provenance-v1","annotation_bodies":bodies,
          "header_copy_sequences":{hex(x):h for x,h in HEADERS.items()},"direct_edges":edges,
          "operand_candidates":hits,"same_register_number_clusters":clusters,
          "runtime_verified":False,"production_eligible":False,
          "limits":"Immediate-form candidates and local register numbers only, no alias/liveness proof; missing hits do not rule out paired stores or memcpy. No live identities."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_ADVERTISEMENT_PROVENANCE",json.dumps({"bodies":len(bodies),"header_paths":len(HEADERS),"edges":len(edges),"candidates":len(hits),"clusters":len(clusters)}))
if __name__=="__main__":main()
