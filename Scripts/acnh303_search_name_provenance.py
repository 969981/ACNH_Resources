#!/usr/bin/env python3
"""Replay header text consumers and extract static UI labels and producer leads."""
import argparse,json,struct
from pathlib import Path
ANCHORS={
  0x2c2e720:"00013fd6",0x2c2e878:"e06700f9",0x2c2e8bc:"f60300aa",0x2c2e910:"c882009149018052",
  0x2c2e920:"a98319b8a8031af8",0x2c2e970:"6460ef97",0x2c2ea54:"8bfeb997",0x2c2eaf0:"e0074ca9e2031f2a5effb997",
  0x32f2aac:"00013fd6",0x32f2c08:"e06f00f9",0x32f2c50:"f60300aa",0x32f2ca4:"c882009149018052",
  0x32f2cb4:"a98319b8a8031af8",0x32f2d04:"7f4fd497",0x32f2e04:"9fed9e97",0x32f2eb4:"e0074da9e2031f2a6dee9e97",
  0x2c30ba4:"00013fd6",0x2c30bac:"f70300aa",0x2c30d18:"e10317aae2031f2ad4f6b997",
  0x2c30d2c:"e88200914901805248fb01f9",0x2c30d84:"5f57ef97",0x2c30e78:"82f5b997",
  0x32f5024:"00013fd6",0x32f502c:"f70300aa",0x32f51c0:"e10317aae2031f2aaae59e97",
  0x32f51d4:"e88200914901805268fb01f9",0x32f522c:"3546d497",0x32f5338:"52e49e97"}
TARGETS={0x1aae870:"header_text_renderer",0x1aae480:"second_text_renderer",0x2806b00:"bounded_text_copy",
         0x1c9669c:"incoming_map_identity_compare",0x1cbebf0:"projection_dispatch",
         0x1b99c60:"search_record_publication",0x1cbe5e4:"ordinary_reader",0x1cbe988:"cloud_reader"}
POSITIVE={0x2c2eaf8:0x1aae870,0x32f2ebc:0x1aae870,0x2c30d20:0x1aae870,0x32f51c8:0x1aae870}
LITERALS={"detail_b_first":0x3f867f5,"detail_b_second":0x3fa04a8,"detail_b_other":0x3ff3d6d}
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
    for x,h in ANCHORS.items():
        if checked(x,len(h)//2).hex()!=h:raise ValueError("anchor drift "+hex(x))
    alias=rel.get(0x4ac1280)
    if not alias or alias.get("addend")!=0x526da30:raise ValueError("default alias drift")
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            row={"site":hex(x),"target":hex(t),"name":TARGETS[t],"kind":"BL" if w&0x80000000 else "B"}
            # Large generic helpers: retain edge inventory without huge windows.
            if t in (0x1aae870,0x1c9669c,0x1b99c60):row["window"]=window(max(start,x-0x60),min(end,x+0x84)-max(start,x-0x60))
            edges.append(row)
    if any(not any(e["site"]==hex(x) and e["target"]==hex(t) for e in edges) for x,t in POSITIVE.items()):
        raise ValueError("text call control missing")
    literals={}
    for name,x in LITERALS.items():
        b=checked(x,0x80);s=b.split(b"\0",1)[0]
        literals[name]={"rva":hex(x),"raw":b.hex(),"text":s.decode("ascii",errors="replace")}
    refs=[{"slot":hex(q),"target":hex(r["addend"])} for q,r in rel.items() if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and r.get("addend") in TARGETS]
    data={"schema":"acnh303-search-name-provenance-v1","anchors":len(ANCHORS),"default_alias":alias,"direct_edges":edges,
          "static_relocations":refs,"static_ui_literal_candidates":literals,
          "windows":{"header_renderer":window(0x1aae870,0x1d0),"incoming_map_compare":window(0x1c9669c,0x200),
                     "ordinary_reader":window(0x1cbe5e4,0x3a4),"cloud_reader":window(0x1cbe988,0x268)},
          "identity_verified":False,"runtime_verified":False,"production_eligible":False,
          "limits":"Static literals and bounded direct references; no live names/IDs, no complete producer or receiver proof."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_NAME_PROVENANCE",json.dumps({"anchors":len(ANCHORS),"edges":len(edges),"refs":len(refs),"literals":len(literals)}))
if __name__=="__main__":main()
