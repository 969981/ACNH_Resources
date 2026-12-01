#!/usr/bin/env python3
"""Resolve static search projection consumer tables from original NSO/ELF."""
import argparse,json,struct
from pathlib import Path

CALLS=(0xf683a4,0xf6949c,0xf6c970,0x2c2e394,0x2c2e6f0,0x2c2ffac,0x2c307f4,0x2c30b64,0x2c314c8,0x32f2704,0x32f2a7c,0x32f440c,0x32f4c74,0x32f4fe4,0x32f5a64)
TABLES={"query_loop":0x48749f8,"single_result":0x4874f50,"ui_predicate":0x4a294b8,"ui_projection_a":0x49be648,"ui_projection_b":0x4a29238}
ANCHORS={
0xf68374:"39e32791",0xf683a4:"135a3594",0xf683c8:"00013fd6",0xf6949c:"d5553594",
0xf6c970:"a0483594",0xf6c988:"4a413d91",0xf6c9a0:"00013fd6",
0x2c2e388:"612602b9",0x2c2e394:"1742c297",0x2c2e3ac:"4ae11291",0x2c2e3c4:"00013fd6",
0x2c2e6f0:"4041c297",0x2c2e714:"29211991",0x2c2e720:"00013fd6",0x2c2ff8c:"545928b8",0x2c2ffac:"113bc297",
0x32f26f8:"612602b9",0x32f2704:"3b31a797",0x32f2720:"a92700d1",0x32f2734:"00013fd6",
0x32f2a7c:"5d30a797",0x32f2aa0:"29e10891",0x32f2aac:"00013fd6",0x32f43ec:"545928b8",0x32f440c:"f929a797",
0x32f4fe4:"0327a797",0x32f500c:"4ae10891",0x32f5024:"00013fd6",
0x3380788:"6847fc97",0x33809a0:"e246fc97",0x33809ac:"8447fc97"}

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
    for x,h in ANCHORS.items():
        if checked(x,4).hex()!=h:raise ValueError("anchor drift "+hex(x))
    calls=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0xfc000000!=0x94000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4
        if x+d*4==0x1cbebf0:calls.append(x)
    if tuple(calls)!=CALLS:raise ValueError("projection caller set drift")
    tables={}
    for name,addr in TABLES.items():
        slots=[]
        for idx in range(7):
            q=addr+8*idx;b=checked(q,8);r=rel.get(q);t=r.get("addend") if r else None
            ok=bool(r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 and isinstance(t,int) and start<=t<end and t%4==0)
            slots.append({"tag":idx,"slot":hex(q),"raw":b.hex(),"relocation":r,"resolved":ok,
                          "target":hex(t) if ok else None,"window":window(t,min(0x200,end-t)) if ok else []})
        tables[name]={"table":hex(addr),"slots":slots}
    data={"schema":"acnh303-search-projection-consumers-v1","anchor_count":len(ANCHORS),
          "callers":[{"site":hex(x),"window":window(x-0xc0,0x240)} for x in calls],
          "tables":tables,"selection_status_windows":[window(x-0x100,0x280) for x in (0x3380788,0x33809a0)],
          "runtime_verified":False,"production_eligible":False,"limits":"Bounded static windows; table hypotheses based on verified address formations; no actual identity data or indirect-call completeness."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_PROJECTION_CONSUMERS",json.dumps({"anchors":len(ANCHORS),"callers":len(calls),"tables":len(tables),"slots":sum(len(t["slots"]) for t in tables.values()),"resolved":sum(s["resolved"] for t in tables.values() for s in t["slots"])}))
if __name__=="__main__":main()
