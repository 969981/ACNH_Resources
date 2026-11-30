#!/usr/bin/env python3
"""R14Q read-only verified native windows and original support identity joins."""
import argparse,csv,hashlib,json,re,struct,zlib,collections
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
import acnh303_r100_nso_decode as dec
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
BASE=0x100000
NCA=Path("e10617820db06889e1638499478da0de_NCA/1/Bcsv")
SLOTS={0x04bb5cb0:0x0492a770,0x04bb5c98:0x0492a700}
EXPECTED={0x0492a770:(0x00960f9c,0x00960fac),0x0492a700:(0x00960c4c,0x00960c5c),0x0492a868:(0x00962700,0x00962fd8)}
WINDOWS={0x00960f9c:0x10,0x00960fac:0xc,0x00960c4c:0x10,0x00960c5c:0xc,0x00962fd8:0x200,0x00961030:0x298,0x0153f450:0xbf0,0x01500520:0x300,0x0138e1e0:0x210}
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
def main(root,out):
    out.mkdir(parents=True,exist_ok=True)
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root)
    es=parse_elf(elf)
    eb=min(s["vaddr"] for s in es)&~0xfff
    assert eb==0 and len(rel)==380793
    def matched(va,n):
        a=va-BASE;b=raw(a,n)
        if len(b)!=n or get_bytes_va(elf,es,a,n)!=b:raise ValueError("NSO/ELF mismatch "+hex(va))
        return b
    def ptr(va):
        r=rel[va-BASE];b=matched(va,8)
        assert r["type"]=="RELR" and r["symbol"]==0 and int.from_bytes(b,"little")==r["addend"]
        return r["addend"]+BASE
    for slot,base in SLOTS.items():assert ptr(slot)+0x10==base
    for base,targets in EXPECTED.items():assert (ptr(base+0x30),ptr(base+0x38))==targets
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    windows={};direct=set()
    for va,n in WINDOWS.items():
        b=matched(va,n);rows=[]
        for i in cs.disasm(b,va):
            rows.append(dict(va=hex(i.address),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str))
            if va in (0x00960f9c,0x00960fac,0x00960c4c,0x00960c5c) and i.mnemonic in ("b","bl") and i.operands[-1].type==ARM64_OP_IMM:direct.add(i.operands[-1].imm)
        assert rows
        windows[hex(va)]=dict(bytes_sha256=sha(b),byte_count=n,rows=rows)
    for va in sorted(direct):
        b=matched(va,0x100)
        windows.setdefault(hex(va),dict(bytes_sha256=sha(b),byte_count=len(b),rows=[dict(va=hex(i.address),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str) for i in cs.disasm(b,va)]))
    save(out/"native_windows.json",windows)
    # The table may be BSS; keep missing file-backed bytes explicit.
    try:wall=matched(0x05214c70,144).hex()
    except ValueError:wall=None
    save(out/"wall_table_initial_bytes.json",dict(va="0x05214c70",file_backed_bytes=wall,initialized_runtime_values_verified=False))
    src=root/"UnPack/1/Bcsv/ItemParam.csv";b=src.read_bytes()
    assert sha(b)=="ff4637555a07a649070b19677b3c633c853d3ada7c784bb4de4cf35ca5ba26f0"
    schema=json.loads((src.parent/"ItemParam.json").read_text("utf8"))
    rom=(root/NCA/"ItemParam.bcsv").read_bytes()
    assert (schema["row_count"],schema["row_size"])==(11178,548)
    names=json.loads(re.search(r"^SUPPORT = (\[.*\])$", (root/"Scripts/room_r14d_native_support.py").read_text("utf8"),re.M)[1])
    assert len(names)==len(set(names))==110
    with src.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    assert len(rows)==11178
    cols={x["crc32"]:x for x in schema["columns"]}
    def itemrow(r):
        off=int(r["_row_offset_raw"]);d=rom[off:off+548];assert len(d)==548
        ident=int(r["hash_54706054"]);assert int.from_bytes(d[280:282],"little")==ident
        name=r["hash_3FEBC642"];assert d[425:475].split(b"\0",1)[0].decode("ascii")==name
        return dict(id=ident,row=int(r["_row_index"]),offset=off,sha256=sha(d),raw_fields={k:d[v["offset"]:v["offset"]+v["width_hint"]].hex() for k,v in cols.items()},csv_values={k:r["hash_"+k] for k in cols})
    matches=[dict(model=name,items=[itemrow(r) for r in rows if r["hash_3FEBC642"]==name],native_support_height=None) for name in names]
    save(out/"support_item_identity.json",matches)
    with (src.parent/"ItemSize.csv").open(encoding="utf-8-sig",newline="") as f:sizes=list(csv.DictReader(f))
    assert len(sizes)==28
    # Candidate field domains only: integer ID, row index, CRC32 of original label.
    domains={"size_id":{int(r["hash_54706054"]) for r in sizes},"size_row":{int(r["_row_index"]) for r in sizes},"size_label_crc32":{zlib.crc32(r["hash_87BF00E8"].encode()) for r in sizes}}
    cand=[]
    support=[i for m in matches for i in m["items"]]
    for k in cols:
        for dom,vals in domains.items():
            nums=[]
            for i in support:
                try:nums.append(int(i["csv_values"][k]))
                except ValueError:pass
            n=sum(x in vals for x in nums)
            if n and n>=len(support)*0.8:cand.append(dict(field=k,domain=dom,matching=n,total=len(support),distinct=len(set(nums)),semantic_verified=False))
    save(out/"size_field_candidates.json",sorted(cand,key=lambda x:(-x["matching"],-x["distinct"],x["field"])))
    report=dict(source_elf_sha256=sha(elf),source_nso_sha256=sha(nso),itemparam_csv_sha256=sha(src.read_bytes()),itemparam_bcsv_sha256=sha(rom),windows=len(windows),unique_support_matches=sum(len(m["items"])==1 for m in matches),missing=sum(not m["items"] for m in matches),ambiguous=sum(len(m["items"])>1 for m in matches),native_height_verified=0,runtime_verified=False)
    save(out/"report.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.out.resolve())
