#!/usr/bin/env python3
"""R14S: authenticated enum writer and wall-origin instruction evidence."""
import argparse,json,hashlib,struct,csv,zlib
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
import acnh303_r100_nso_decode as dec
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
BASE=0x100000
def sha(b):return hashlib.sha256(b).hexdigest()
def main(root,out):
    out.mkdir(parents=True,exist_ok=True)
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root)
    es=parse_elf(elf);assert min(s["vaddr"] for s in es)&~0xfff==0
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def read(va,n):
        b=raw(va-BASE,n)
        assert len(b)==n and get_bytes_va(elf,es,va-BASE,n)==b,hex(va)
        return b
    def ptr(va):
        rr=rel.get(va-BASE)
        if not rr or rr.get("symbol")!=0 or rr.get("type") not in ("RELR",1027):return None
        return rr["addend"]+BASE
    windows={}
    def window(va,n):
        b=read(va,n);rows=[]
        for i in cs.disasm(b,va):
            rows.append({"va":hex(i.address),"bytes":i.bytes.hex(),"instruction":i.mnemonic+" "+i.op_str})
        windows[hex(va)]={"sha256":sha(b),"bytes":n,"rows":rows}
        return rows
    for va,n in [(0x01a74620,0x500),(0x00961720,0x10),(0x00961730,0x10),(0x0153ecc4,0x180),(0x0153e900,0x3c4),(0x0153e6b0,0x250),(0x01a5f4a0,0x300)]:
        window(va,n)
    assert ptr(0x04bb5cc0)+0x10==0x0492a7f8
    assert (ptr(0x0492a828),ptr(0x0492a830))==(0x00961720,0x00961730)
    # Locate exact GOT loads and immediate hash constructions in the loader range.
    # Save bounded context, not inferred register liveness.
    lo,hi=0x01a70000,0x01a80000
    code=read(lo,hi-lo);ins=list(cs.disasm(code,lo))
    hits=[]
    for j,i in enumerate(ins):
        if i.mnemonic=="adrp" and len(i.operands)==2:
            page=i.operands[1].imm
            for z in ins[j+1:j+5]:
                if z.mnemonic=="ldr" and len(z.operands)==2 and z.operands[1].type==3 and z.operands[1].mem.base==i.operands[0].reg:
                    addr=page+z.operands[1].mem.disp
                    if addr in (0x04bc0168,0x04bc00d0):
                        hits.append({"got":hex(addr),"va":hex(z.address),"context":window(max(lo,z.address-0x180),0x300)})
    # Preserve the writer's entire upstream block irrespective of syntactic scan.
    # Read full ItemParam values and near-name alternatives for the missing model.
    p=root/"UnPack/1/Bcsv/ItemParam.csv"
    assert sha(p.read_bytes())=="ff4637555a07a649070b19677b3c633c853d3ada7c784bb4de4cf35ca5ba26f0"
    with p.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    patch=[{"name":r["hash_3FEBC642"],"id":int(r["hash_54706054"]),"row":int(r["_row_index"]),"size_crc":int(r["hash_E06FB090"])} for r in rows if "patchworktable" in r["hash_3FEBC642"].lower()]
    def save(name,o):(out/name).write_text(json.dumps(o,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    save("windows.json",windows);save("got_hits.json",hits);save("patchwork.json",patch)
    report={"elf_sha256":sha(elf),"nso_sha256":sha(nso),"windows":len(windows),"got_load_candidates":len(hits),"patchwork_matches":len(patch),"runtime_verified":False,"native_height_verified":0}
    save("report.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.out.resolve())
