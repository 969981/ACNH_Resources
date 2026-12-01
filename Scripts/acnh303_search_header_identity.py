#!/usr/bin/env python3
"""Check search header getter, default object, and extended display-consumer windows."""
import argparse,json
from pathlib import Path
TABLES={
  0x48749f8:[0xf685b0,0xf685b8,0xf685c8,0xf685d8,0xf685e8,0xf685f8,0xf68608],
  0x4874f50:[0xf6cb7c+8*i for i in range(7)],
  0x4a294b8:[0xf6cb7c+8*i for i in range(7)],
  0x49be648:[0x1c523f8]+[0x1c52470+8*i for i in range(6)],
  0x4a29238:[0x1c523f8]+[0x1c52470+8*i for i in range(6)]}
ANCHORS={0xf685b0:"e0031f2ac0035fd6"}
for i,t in enumerate(TABLES[0x48749f8][1:],1):
    ANCHORS[t]="281444391f190071e0979f1ac0035fd6" if i in (1,2,5) else "287c44391f290071e0979f1ac0035fd6"
for i,t in enumerate(TABLES[0x4874f50]):
    ANCHORS[t]="20008052c0035fd6" if i in (3,4,6) else "e0031f2ac0035fd6"
for t in TABLES[0x49be648][1:]:ANCHORS[t]="20200091c0035fd6"
ANCHORS.update({0x1c52410:"c0b001f000c02891",0x1c52440:"1f0100b9096100391f4100f81fc100f81f1500b91fc101f81f4102f81fc102f81f3500b9"})
WINDOWS={"list_a":(0x2c2e480,0xa00),"list_b":(0x32f28f0,0xb00),
         "detail_a":(0x2c30b64,0xb00),"detail_b":(0x32f4fe4,0xb00),
         "header_fallback":(0x1c523f8,0x78),"header_neighbors":(0x1c52470,0x400),
         "query_loop":(0xf682e0,0x118),"single_result":(0xf6c910,0xb8)}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    rows=[]
    for table,targets in TABLES.items():
        for i,t in enumerate(targets):
            q=table+i*8; b=checked(q,8);r=rel.get(q)
            if not r or r.get("type") not in ("RELR",1027) or r.get("symbol")!=0 or r.get("addend")!=t:
                raise ValueError("slot drift "+hex(q))
            rows.append({"table":hex(table),"tag":i,"target":hex(t),"raw":b.hex(),"relocation":r})
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    # Default initializer uses a GOT-loaded destination; resolve rather than assume alias.
    q=0x4ac1280
    got={"slot":hex(q),"raw":checked(q,8).hex(),"relocation":rel.get(q)}
    data={"schema":"acnh303-search-header-identity-v1","anchors":len(ANCHORS),"slots":rows,
          "default_initializer_destination":got,"windows":{k:window(*v) for k,v in WINDOWS.items()},
          "identity_verified":False,"runtime_verified":False,"production_eligible":False,
          "limits":"Layout and dispatch checks only; extended windows are not full CFG or proof of dataflow/identity equality."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_HEADER_IDENTITY",json.dumps({"anchors":len(ANCHORS),"slots":len(rows),"windows":len(WINDOWS)}))
if __name__=="__main__":main()
