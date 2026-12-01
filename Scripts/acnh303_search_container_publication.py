#!/usr/bin/env python3
"""Verify candidate search payload getters and complete double-container update."""
import argparse,hashlib,json,struct
from pathlib import Path
BODIES={
0x20a248:(8,"4263d6a9add469445ee209f824ac45765f647dabedd0e1629092eb7ced99bb3b"),
0x20a2fc:(132,"e8bde6a713efead9171babd9888e8371c16b0c78dd5f9ea68c7eca6420dd98ad"),
0x20a380:(8,"ccc01b01c5667173190f3b82dd85ec7954fe1572c79e2a652a3bfca78f9217db"),
0x141240:(8,"6195c0eed0954d05df4a5510603db286213054527db3a64b8eba951465034860"),
0x141520:(144,"39d8460684579e072370f4bed1eae1edcc7bcac4d3f8993564377931c3a11b1b"),
0x1415b0:(20,"9c04c05a7a37648bdf8cc825431aa16cb138ac70833b2de7976d98c116f90e57"),
0x14d728:(8,"862a7b5a0d3bbc0230a47b3e6224629c43ebd4414729be772b4e6fbc4baa4eac"),
0x14d6bc:(100,"2e462ea1080e26cecf182042edd75c2fd33ffbe85da565f998bb99a8bbaecd9d"),
0x14d720:(8,"d27e19b07bf250cc172026797db83caa4c17573ef9ec684614bb95908834ff78"),
0x3b09480:(1488,"3634a31181c4320842aa94b358fb96a7da3d5b3439a205cdde8bbdb921892908")}
TABLES={0x474a460:[0x20a248,0x20a2fc,0x20a380],0x4741c90:[0x141240,0x141520,0x1415b0],0x4742df0:[0x14d728,0x14d6bc,0x14d720]}
TARGETS={0x3b09480:"container_update",0x3b09a50:"adjacent_member_dispatch",0x1b99c60:"search_publish",0x20a2fc:"mode0_copy",0x141520:"mode2_copy",0x14d6bc:"mode1_copy"}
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
    bodies=[]
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
        bodies.append({"rva":hex(x),"size":n,"sha256":h,"window":window(x,n)})
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    tables=[]
    for t,targets in TABLES.items():
        for off,v in zip((0x38,0x40,0x48),targets):
            if resolve(t+off)!=v:raise ValueError("core slot drift")
        slots=[]
        for q in range(t-0x10,t+0xa0,8):
            v=resolve(q)
            slots.append({"slot":hex(q),"offset":hex(q-t),"raw":checked(q,8).hex(),"relocation":rel.get(q),"target":hex(v) if isinstance(v,int) and start<=v<end and v%4==0 else None})
        tables.append({"vptr":hex(t),"neighbors":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            lo=max(start,x-0x40);hi=min(end,x+0x84)
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(lo,hi-lo)})
    refs=[]
    for q,r in rel.items():
        t=resolve(q)
        if t in TARGETS:
            refs.append({"slot":hex(q),"target":hex(t),"name":TARGETS[t],"neighbors":[{"slot":hex(s),"relocation":rel.get(s)} for s in range(q-0x20,q+0x28,8)]})
    data={"schema":"acnh303-search-container-publication-v1","verified_bodies":bodies,"core_slots":9,"table_neighbors":tables,"direct_edges":edges,"relative_references":refs,
          "adjacent_dispatch":window(0x3b09a50,0x100),"runtime_verified":False,"production_eligible":False,
          "limits":"Static candidate methods, not dynamic receiver proof. Neighbor entries may cross vtable boundaries. No live data, no call execution."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_CONTAINER_PUBLICATION",json.dumps({"bodies":len(bodies),"core_slots":9,"edges":len(edges),"refs":len(refs)}))
if __name__=="__main__":main()
