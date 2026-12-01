#!/usr/bin/env python3
"""Resolve participant display dispatch and map comparator caller, static evidence only."""
import argparse,json,struct
from pathlib import Path
TABLES={"count_a":0x49be680,"text_a":0x49be728,"count_b":0x4a29270,"text_b":0x4a29318}
ANCHORS={
0x32f53dc:"b4b9009094c20991",0x32f5420:"1f1d0071c2140054",0x32f542c:"290b0011080d298b17c942f9",0x32f5458:"00013fd6",0x32f5460:"1f01206b82090054",0x32f54f0:"a9b9009029610c91",0x32f5500:"00013fd6486500f008a11291",0x32f5588:"bee39e97",0x32f568c:"61ffff17",
0x2c30f18:"74ec00d094021a91",0x2c30f50:"1f1d0071c2130054",0x2c30f5c:"690b0011080d298b19c942f9",0x2c30f88:"00013fd6",0x2c30f90:"1f01206b62090054",0x2c31028:"69ec00b029a11c91",0x2c31038:"00013fd6",0x2c310b4:"f3f4b997",
0x1c9dab8:"089940f9080100b4",0x1c9dac8:"290940f920013fd6f50300aa",0x1c9dae0:"86d3ff9702000012",0x1c9daec:"e00314aae10315aaeae2ff9760000036",0x1c9db04:"a8c35fb8e0031f2a686600b9e80b40b968d200b9"}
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
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    tables={}
    for name,t in TABLES.items():
        rows=[]
        for tag in range(7):
            q=t+8*tag;b=checked(q,8);r=rel.get(q);v=r.get("addend") if r else None
            ok=bool(r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 and isinstance(v,int) and start<=v<end and v%4==0)
            rows.append({"tag":tag,"slot":hex(q),"raw":b.hex(),"relocation":r,"resolved":ok,"target":hex(v) if ok else None,"window":window(v,min(0x200,end-v)) if ok else []})
        tables[name]=rows
    # Caller prologue is not yet recovered. Capture a bounded preceding region and
    # retain possible entry candidates separately, rather than assert a function start.
    w=window(0x1c9d900,0x22c)
    candidates=[i["rva"] for i in w if i["instruction"].startswith("sub sp, sp,")]
    data={"schema":"acnh303-search-participant-consumers-v1","anchors":len(ANCHORS),"tables":tables,
          "comparator_caller_window":w,"entry_candidates":candidates,
          "caller_context":window(0x1c9db2c,0x200),"runtime_verified":False,"production_eligible":False,
          "limits":"Static windows and candidate entrypoints; no full CFG, no live names/identity data."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_PARTICIPANT_CONSUMERS",json.dumps({"anchors":len(ANCHORS),"tables":len(tables),"resolved":sum(s["resolved"] for rows in tables.values() for s in rows),"entry_candidates":candidates}))
if __name__=="__main__":main()
