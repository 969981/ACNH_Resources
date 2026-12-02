#!/usr/bin/env python3
"""Verify actual backend address points and status predicates; inventory root publication."""
import argparse, hashlib, json, struct
from pathlib import Path
BASE_VECTOR=[0x5bfbe4,0x5bfbe8,0x5bfc48,0x5bfd98,0x5bfdf0,0x3afac70,0x5bfdf8,0x5bfe00,0x3afac80,0x3afac90,0x3afaca0,0x3afacb0,0x3afaccc,0x5bfe08,0x5bfe10,0x3b09b70,0x3afacdc,0x3b09b8c,0x3b09bb8,0x3b09c88,0x3b09ca4,0x3b00f4c,0x3afad3c,0x3b008cc,0x3b00b88,0x3b00b8c,0x3b00ec8,0x3b00f38,0x3b00ba0]
OTHER_VECTOR=BASE_VECTOR[:1]+[0x3b0189c,0x3b018fc,0x3b019f4]+BASE_VECTOR[4:]
BODIES={
 0x3afac80:(16,"5e22d2be9277fcf5754971e547e36691143f1d80f0abd66b9a4fb68158bac707"),
 0x3afac90:(16,"bef7bcc77bce7206396a0775ff400dd812b35462704ef1eba22e031b1240d93a"),
 0x3afaca0:(16,"3f7f08f81b7f920f6ab6a5ee619eaf287317403501df1d1c8b948bf24e63b1fd"),
 0x3afacb0:(28,"1dfef11803071347645ef94b882efd016978c7a6e6f84b3654fedc6246044ee9"),
 0x3afaccc:(16,"6d4bcfb35a3566b0b8766eb78a6f40d074bb7f6bcc00bfcd370cec5c7874cf15"),
 0x3afacdc:(96,"12b5ba648bfee24d45a1817f7df0244afb4d8792a0e232843d5fd2b9319be7b5"),
 0x5bfe08:(8,"a6ade31a674061e54cb99e0f6a80e76f5897523ce3a9503a4b9b2b82e8d9acfc"),
 0x5bfe10:(8,"3ced1f1fb69ff864a32fbcfd1a6887770aabe0e6e1f68760f6c62fa659693511"),
 0x3b09b70:(28,"7c23a599e81e5d8eaada55ea4d701a3ff9a56738186003f6d2369c29444cf5ff"),
 0x3b09b8c:(44,"b573f2841ae57fd94bc6f0b1bf00ed797f66234299ff60858b6d8fd1f161071d"),
 0x3b09c88:(28,"f6e66b253919fa3e34a933ead861b9f0c6295a06913cf385f93aae27f97a9381")}
ANCHORS={0x5bf55c:"c81102d008e12291680200f9",0x3b0340c:"089146f9e1031f2a9f520079299d43f9024080528a2a04a90841009129410091887e00a9"}
TARGETS={0x5bf3f0:"backend_factory_a",0x3b02264:"job_predicate_thunk",0x3afac80:"login_state_predicate",0x3afaca0:"find_done_predicate",0x3b09a50:"result_wrapper",0x3b09480:"result_update"}
ROOT=0x59ec400
def sx(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    source=a.root/"derived/3.0.3/ghidra12.2/c/f3/006bf3f0.c";b=source.read_bytes()
    if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!="5f21c9e35c2bb07b8a64406050f70d97558d15fa":raise ValueError("factory source drift")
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
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    tables=[]
    for t,v in ((0x47f98b8,BASE_VECTOR),(0x4a7c258,OTHER_VECTOR)):
        if [resolve(t+i*8) for i in range(29)]!=v:raise ValueError("vtable drift "+hex(t))
        tables.append({"address_point":hex(t),"slots":[{"offset":hex(i*8),"target":hex(f),"relocation":rel.get(t+i*8)} for i,f in enumerate(v)]})
    if resolve(0x4ad2d20)!=0x4a7c248:raise ValueError("constructor GOT drift")
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("constructor anchor drift "+hex(x))
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    edges=[];stores=[];aliases={q for q in rel if resolve(q)==ROOT}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        if w&0x7c000000==0x14000000:
            t=x+sx(w&0x3ffffff,26)*4
            if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":around(x)})
        # Candidate STR Xn,[Xm,#0x3D8]; no receiver provenance implied.
        if w&0xffc00000==0xf9000000 and ((w>>10)&0xfff)*8==0x3d8:
            stores.append({"site":hex(x),"raw":w.to_bytes(4,"little").hex(),"rn":(w>>5)&31,"rt":w&31})
    refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    data={"schema":"acnh303-search-backend-predicates-v1","tables":tables,"body_hashes":len(BODIES),"body_bytes":sum(n for n,h in BODIES.values()),
          "source_blob":"5f21c9e35c2bb07b8a64406050f70d97558d15fa","constructor_anchors":ANCHORS,"direct_edges":edges,"relative_references":refs,
          "backend_owner_root":hex(ROOT),"root_aliases":[hex(q) for q in sorted(aliases)],"owner_offset_store_candidates":stores,
          "windows":{"factory_a":window(0x5bf3f0,0x1a8),"factory_b_tail":window(0x3b03380,0x400),
                     "backend_job_thunk":window(0x3b02264,12),"register_method_a":window(0x5bfc48,0x150),
                     "register_method_b":window(0x3b018fc,0xf8),"method_88":window(0x3b09b8c,44)},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Static construction evidence for two address points; not exclusive runtime vptr proof. Offset-store candidates are not owner-bound. Predicate calls do not imply callback execution."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_BACKEND_PREDICATES",json.dumps({"slots":58,"body_hashes":len(BODIES),"edges":len(edges),"refs":len(refs),"store_candidates":len(stores),"root_aliases":len(aliases)}))
if __name__=="__main__":main()
