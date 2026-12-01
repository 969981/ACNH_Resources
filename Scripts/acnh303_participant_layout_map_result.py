#!/usr/bin/env python3
"""Verify participant name layout and map comparator callback registration."""
import argparse,hashlib,json,struct
from pathlib import Path
COUNTS=[0x2c32b98+8*i for i in range(7)]
TEXT_A=[0x2c32bd0]+[0x2c32bd4+0x94*i for i in range(6)]
TEXT_B=[0x32f6f34]+[0x32f6f38+0x94*i for i in range(6)]
TABLES={0x49be680:COUNTS,0x4a29270:COUNTS,0x49be728:TEXT_A,0x4a29318:TEXT_B}
HASH_A=["58c330d9f1323289868246acc71a977fe782b490eac7395a8a61fa945962698d","a509d785b1e38f7291ed25ef9685937136fc30123a0d746cbaa517d623eef608","21ada6d444970daef2cb1a8fc9e72539830d41094f34ca78e651625328ccbac4","0f90cba21b9457928f15c1223887b2328e9bbeea6c45c89ee367e6adc54e8652","49389a15055b6c929bf4669af776c5a48e6eeebe90e041a49ae518ab694448e6","7291aa90636beff3846c32e73c232359414ba6baab27f1673050a99c815f2719"]
HASH_B=["41a73cf749b6595338a07c4fe31c47961f98b117a3730d0c0fb5b8708f38c062","aba14ea2af2167924686a8b8e285b7dc6ce9d040362ab244ae07f666a45c015a","4cb57881a8ae006d055e391896dc8b02ba5b3351fd7ba7e55bbd07720b995c9d","4eefb192100884b66bb5c069e4ce601bc79e17fcbf96adf180b82ba165550789","adccd5877f2d95d003e53497fbbbee2c42cb9ed816b570cf4639449d59c8abf9","946e078de6b16dec912904a16d58ccf455565250760b340db4dafb94377a79a7"]
RANGES={**{x:(0x94,h) for x,h in zip(TEXT_A[1:],HASH_A)},**{x:(0x94,h) for x,h in zip(TEXT_B[1:],HASH_B)},
 0x1c9d964:(196,"1791530dc67b1626f501296adf3314735174d8c260ec5663628a9cf4111b2d99"),
 0x1c9da28:(28,"a8f70a60db1533474c645d9c34080fb915f8ee337fd849bec71e403e5359d657"),
 0x1c9da44:(232,"3b4a7ca92103b4efae4576a0c88d2dc4f0fba3a15710fed4cda5278bd5a3509f")}
ANCHORS={x:("e0031f2ac0035fd6" if i==0 else "20144439c0035fd6" if i in (1,2,5) else "207c4439c0035fd6") for i,x in enumerate(COUNTS)}
ANCHORS.update({TEXT_A[0]:"c0035fd6",TEXT_B[0]:"c0035fd6",
0x1c9d920:"c8ae01f0088125911f2003d5c9010010097d00a91f2003d58a0700101f2003d5290800100a7d01a9",
0x1c9d950:"097d02a9",0x1c9da88:"ff0b00b9",0x1c9db14:"68d200b9",0x1c9dc68:"9fd200b9"})
TARGETS={0x1c9d794:"request_a",0x1c9d964:"callback_a0",0x1c9da28:"callback_a1",0x1c9da44:"callback_a2",
0x1c9db2c:"request_b",0x1c9dcf0:"callback_b0",0x1c9dd4c:"callback_b1",0x1c9dd68:"callback_b2",0x1c9669c:"map_compare"}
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
        if checked(x,len(h)//2).hex()!=h:raise ValueError("opcode drift "+hex(x))
    bodies=[]
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
        bodies.append({"rva":hex(x),"size":n,"sha256":h})
    slots=[]
    for t,targets in TABLES.items():
        for i,v in enumerate(targets):
            q=t+8*i;b=checked(q,8);r=rel.get(q)
            if not r or r.get("type") not in ("RELR",1027) or r.get("symbol")!=0 or r.get("addend")!=v:
                raise ValueError("table drift "+hex(q))
            slots.append({"table":hex(t),"tag":i,"target":hex(v),"raw":b.hex()})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"kind":"BL" if w&0x80000000 else "B",
                          "window":window(max(start,x-0x40),min(end,x+0x84)-max(start,x-0x40))})
    if not any(e["site"]=="0x1c9daf4" and e["target"]=="0x1c9669c" for e in edges):raise ValueError("missing comparator edge")
    # Adjacent methods are candidates until the receiver and access path are proven.
    candidates=[]
    for x in range(0x1c90000,0x1ca4000,4):
        w=struct.unpack("<I",checked(x,4))[0]
        if w&0xffc00000 in (0xb9000000,0xb9400000) and (w>>10)&0xfff==0xd0//4 and (w>>5)&31!=31:
            candidates.append({"rva":hex(x),"window":window(x-0x20,0x44)})
    data={"schema":"acnh303-participant-layout-map-result-v1","anchors":len(ANCHORS),"bodies":bodies,"slots":slots,
          "edges":edges,"result_offset_candidates":candidates,
          "windows":{"request_a":window(0x1c9d794,0x1d0),"request_b":window(0x1c9db2c,0x1c4),"callback_b":window(0x1c9dcf0,0x240)},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Scalar D0 access candidates only; same offset is not same receiver. No live identities collected."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_PARTICIPANT_LAYOUT_MAP_RESULT",json.dumps({"anchors":len(ANCHORS),"bodies":len(bodies),"slots":len(slots),"edges":len(edges),"offset_candidates":len(candidates)}))
if __name__=="__main__":main()
