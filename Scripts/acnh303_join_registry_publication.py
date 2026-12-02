#!/usr/bin/env python3
"""Verify registry publication and inspect owner dispatch/read-side methods."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x377ea04:(16,"720d8017be01555db9456785c5f4f78534c755324ad0952906a4de1f433b82a3"),
0x377ea94:(16,"d52e1c01f2c0a104bc756dc6960b0b3f8667ba6c01419c23e00c33298aa10ad7"),
0x377eb24:(16,"12466ce2bb67f3dc06b8debdd947c57808b1ef4390993555c74713afaf7b50c3"),
0x377e214:(76,"2a7e757b72affd054473b8c75bd6af06de43872f39823b94074f520e72829bf6"),
0x37727e8:(48,"adbb18a27e509a293f3c9fca67257f149eef4eb01c016bc8f7d68f13820fb4ab"),
0x37783cc:(28,"dbcb7d749c94fdcf5d604f46192b399a5633bea04dc6abcab8b1ecc4458ce2a1"),
0x3781318:(12,"7afc0b1958a3238f3ad9ca2d3b2e20bf7510126dcb43a3b41085791f363301e5"),
0x1b9ee10:(80,"fb83b6f7db8a8f05d75c6c758357f69f671f8a94810a97ab8d8a84ad8f30b2d7"),
0x1b9f084:(48,"e27d3151ca36dc16ed7d099eae2b51d61171cb9f254ffd793f3ea5482826f4fa"),
0x1b9f6a0:(40,"aa8d11ebcf0b40ef0217cda79a5e0747c9663de32d2cdc91cc56a0092b583a33"),
0x1b9fafc:(12,"09016307632b97e9b61c98cefaf3afe15c2e96affac6b7ffa2b1944eb26f3214")}
TABLES={
0x4a60168:[0x3775b34,0x3775cd4,0x3772c80,0x377387c,0x3774064,0x37746c0,0x3774980,0x377406c,0x3774074,0x3774084,0x3774128,0x377581c,0x3775784,0x377579c,0x37759c8,0x3775888],
0x4a603b0:[0x3779b3c,0x3779c84,0x3778650,0x3778a30,0x3779078,0x3779260,0x3779500,0x3779080,0x3779088,0x3779090,0x3779120,0x3779908,0x3779ab4,0x3779abc,0x3779990,0x3779918],
0x4a60968:[0x37820ac,0x37821f4,0x3781588,0x378224c,0x3781b6c,0x3781b80,0x37816a4,0x3781734,0x3781b64,0x3781da8,0x3781e4c,0x3781f88,0x378225c,0x3782264,0x3782014,0x3781f98],
0x4a60680:[0x3780100,0x3780184,0x37801e4,0x37801fc,0x377e574,0x3780200,0x377fc24,0x377fc4c,0x377fc70,0x3780204,0x377f914,0x377e5d0,0x377e734,0x377e7dc,0x377e7e0,0x377e994]}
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
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    tables=[];targets={0x377e994,0x377ea24,0x377eab4}
    for v,vec in TABLES.items():
        if [resolve(v+i*8) for i in range(len(vec))]!=vec:raise ValueError("table drift "+hex(v))
        slots=[]
        # Extended neighborhoods, not proven vtable boundaries.
        for q in range(v,v+0x100,8):
            t=resolve(q);ok=isinstance(t,int) and start<=t<end and t%4==0
            slots.append({"slot":hex(q),"offset":hex(q-v),"target":hex(t) if isinstance(t,int) else None,"window":window(t,min(0x180,end-t)) if ok else []})
            if ok:targets.add(t)
        tables.append({"address_point":hex(v),"neighbors":slots})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:edges.append({"site":hex(x),"target":hex(t)})
    data={"schema":"acnh303-join-registry-publication-v1","range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),"pinned_slots":sum(map(len,TABLES.values())),"tables":tables,"direct_edges":edges,"relative_refs":[{"slot":hex(q),"target":hex(t)} for q in rel if (t:=resolve(q)) in targets],"publication_windows":{hex(x):window(x,0x90) for x in (0x377e994,0x377ea24,0x377eab4)},"runtime_verified":False,"production_eligible":False,"limits":"Static bounded slot and publication evidence only. No complete runtime lifetime or identity-consumer proof; no live identity values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_REGISTRY_PUBLICATION",json.dumps({"ranges":len(RANGES),"bytes":data["range_bytes"],"pinned_slots":data["pinned_slots"],"neighbor_slots":sum(len(t["neighbors"]) for t in tables),"edges":len(edges)}))
if __name__=="__main__":main()
