#!/usr/bin/env python3
"""Reconcile DreamLand resource scope and native request/result publication."""
import argparse,hashlib,json,struct
from pathlib import Path
FILES={
 "UnPack/1/EventFlow/SNPC_tap.json":"ef4a9a30747b452a57c10fd1189450d7b274a7bb",
 "UnPack/1/Bcsv/MemoriesValueInfoPlayer.csv":"a420ca8d4ad21a4ea75197f64cb1addd3b6e8b4a",
 "UnPack/1/Bcsv/MemoriesEventInfoPlayer.csv":"3d84fa40b0b56043a91b5e69e040422c62528242"}
ANCHORS={0x1c95bcc:"d81f0094",0x1c95bb8:"a28e40f9",0x1c95bc8:"000540f9",
 0x1c9fa08:"6cd240b9",0x1c9fa0c:"0b290129",0x1c9fa10:"09310229",
 0x1c9f9f4:"682e40f9",0x1c9f9f8:"e80000b4",0x1c9fa20:"d06d8494",
 0x1c9dc68:"9fd200b9",0x1c9db14:"68d200b9"}
BODIES={0x1c9dcf0:(92,"98fe5c0214ad3ea8e142692e36669f177908ecbf1c9d991a4bcc4e50da7da06e"),
 0x1c9dd4c:(28,"a8f70a60db1533474c645d9c34080fb915f8ee337fd849bec71e403e5359d657"),
 0x1c9dd68:(8,"5103ba3de080c52a046485f800433848701faa49ab8f60241a80987ca249d7ac")}
TARGETS={0x1c95830:"dream_allocator",0x1c8fe88:"dream_mgr_init",0x1c95994:"request_a_wrapper",0x1c95afc:"dream_watch_wrapper",0x1c9d794:"request_a",0x1c9db2c:"request_b",0x1c9669c:"map_comparator"}
def graph(root):
    for p,h in FILES.items():
        b=(root/p).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=h:raise ValueError("resource drift "+p)
    g=json.loads((root/next(iter(FILES))).read_bytes())["graph"]
    assert len(g["events"])==589 and len(g["entrypoints"])==71
    rows=[]
    for i,kind in ((168,"cDreamID"),(327,"cLogList"),(438,"cAutoDefault"),(440,"cAutoAll"),(552,"cLandName")):
        e=g["events"][i]
        if e.get("query")!="EventFlowQueryNetIsFoundDreamLand" or e["params"].get("Type")!=kind:raise ValueError("dream query drift")
        rows.append({"index":i,"type":kind,"cases":e["cases"]})
    return {"files":FILES,"nodes":589,"entries":71,"dream_queries":rows}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    resources=graph(a.root)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(max(start,x-0x40),min(end,x+0x84)-max(start,x-0x40))})
    refs=[{"slot":hex(q),"target":hex(r["addend"]),"name":TARGETS[r["addend"]],
           "neighbors":[{"slot":hex(s),"relocation":rel.get(s)} for s in range(q-0x20,q+0x28,8) if s>=0]}
          for q,r in rel.items() if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and r.get("addend") in TARGETS]
    if not any(e["site"]=="0x1c95bcc" and e["target"]=="0x1c9db2c" for e in edges):raise ValueError("missing watch wrapper edge")
    data={"schema":"acnh303-dream-result-publication-v1","resources":resources,"anchors":len(ANCHORS),
          "verified_bodies":len(BODIES),"direct_edges":edges,"relative_references":refs,
          "windows":{"publication_context":window(0x1c9f880,0x280),"request_a_wrapper":window(0x1c95994,0x168),
                     "watch_wrapper":window(0x1c95afc,0x104),"constructor":window(0x1c99f80,0x300)},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Dream-related evidence, not proof of ordinary airport arrivals. Bounded publication context; same receiver and external consumer still require confirmation."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_DREAM_RESULT_PUBLICATION",json.dumps({"anchors":len(ANCHORS),"bodies":len(BODIES),"edges":len(edges),"refs":len(refs),"dream_queries":len(resources["dream_queries"])}))
if __name__=="__main__":main()
