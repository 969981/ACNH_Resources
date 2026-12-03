#!/usr/bin/env python3
"""Inventory indexed record store lifecycle and candidate publication paths."""
import argparse, hashlib, json, struct
from pathlib import Path
RANGES={
0x1471c0:(188,"9546c91aa5a7e1df0032a706bb885cc5c2fd1d2356ead26772d7fbdd9963bec7"),
0x14727c:(152,"661c6ffd87f16db21c5342a56ba8812ee1620f9f68212b11c4bb439f85592775"),
0x149310:(288,"455dca8e9611c4defc43cfa660a862a8b73cea789b6868b7ab344efdc45be616")}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def window(x,n):
        x=max(start,x);n=min(n,end-x)
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return [{"rva":hex(i.address),"op":i.mnemonic,"args":i.op_str,"bytes":bytes(i.bytes).hex()} for i in cs.disasm(b,x)]
    for x,(n,h) in RANGES.items():
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n) or hashlib.sha256(b).hexdigest()!=h:raise ValueError("native drift "+hex(x))
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    vp=0x47427f8
    for off,t in [(0,0x14727c),(0xf0,0x149310),(0x190,0x14a2c4)]:
        if resolve(vp+off)!=t:raise ValueError("slot drift")
    anchors={0x1798,0x8398,0x839c,0x83a0,0x1778}
    hits=[];related=[];copy_calls=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4
        # MOVZ W/X with unshifted immediate. Does not cover arbitrary constant construction.
        if w&0x7f800000==0x52800000 and ((w>>21)&3)==0:
            imm=(w>>5)&0xffff
            if imm in anchors:
                hits.append({"site":hex(x),"constant":hex(imm),"window":window(x-0x30,0x90)})
            elif 0x140000<=x<0x160000 and imm in (0x480,0x18,0x6c00,0x380,0x4d0):
                related.append({"site":hex(x),"constant":hex(imm),"window":window(x-0x20,0x60)})
        if 0x140000<=x<0x160000 and w&0xfc000000==0x94000000:
            t=x+4*sx(w&0x3ffffff,26)
            if t in (0x3f04470,0x1214c4,0x1214c8,0x1214b4,0x1214c0):
                copy_calls.append({"site":hex(x),"target":hex(t),"window":window(x-0x24,0x48)})
    for x,k in [(0x1471c8,0x8398),(0x147214,0x83a0),(0x149344,0x83a0),(0x149354,0x8398),(0x149368,0x1798)]:
        if not any(r["site"]==hex(x) and r["constant"]==hex(k) for r in hits):raise ValueError("anchor control missing "+hex(x))
    def bucket(rows):
        out={}
        for r in rows:out[r["constant"]]=out.get(r["constant"],0)+1
        return out
    data={"schema":"acnh303-indexed-record-store-v1","native_ranges":len(RANGES),"native_bytes":sum(n for n,h in RANGES.values()),
          "layout":{"array":0x1798,"stride":0x480,"count":0x8398,"mutex":0x83a0,"geometric_capacity":24},
          "anchors":hits,"related_immediates":related,"copy_and_mutex_calls":copy_calls,
          "anchor_counts":bucket(hits),"known_windows":{hex(x):window(x,n) for x,(n,h) in RANGES.items()},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Unshifted MOVZ candidates only; shared constants do not prove same receiver. Module-scoped calls include unrelated objects; no assertion of full array capacity, producer or runtime identity."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_INDEXED_RECORD_STORE",json.dumps({"ranges":len(RANGES),"bytes":data["native_bytes"],"anchors":len(hits),"anchor_counts":bucket(hits),"related":len(related),"calls":len(copy_calls)}))
if __name__=="__main__":main()
