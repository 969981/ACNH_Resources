#!/usr/bin/env python3
"""ItemParam V1.1: CRC names, original BCSV value profiles, matched NSO/ELF leads."""
import argparse,csv,gzip,hashlib,json,math,struct,zlib
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_r100_nso_decode import decode
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG

BASE=0x100000
NCA=Path("e10617820db06889e1638499478da0de_NCA")
DICT=Path("Research/ItemMetadataReadable/ItemParam.field_dictionary_v11.json")
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def crc(s):return zlib.crc32(s.encode("utf8"))&0xffffffff
def value(b,f):
    typ=f["declared_type"]
    if f["span_status"]!="equal":return b.hex()
    if typ=="hshCstringRef":return f"0x{int.from_bytes(b,'little'):08X}"
    if typ.startswith("string"):
        try:return b.split(b"\0",1)[0].decode("utf8")
        except UnicodeDecodeError:return "hex:"+b.hex()
    if typ=="f32":
        v=struct.unpack("<f",b)[0]
        return v if math.isfinite(v) else "hex:"+b.hex()
    return int.from_bytes(b,"little",signed=typ.startswith("s"))
def bcsv(root,out,d):
    raw=(root/NCA/"1/Bcsv/ItemParam.bcsv").read_bytes()
    count,size,n=struct.unpack_from("<IIH",raw)
    assert (count,size,n)==(11178,548,107)
    start=28 if raw[10]==1 else 12
    if start==28:assert raw[12:16]==b"VSCB"
    table=[struct.unpack_from("<II",raw,start+8*i) for i in range(n)]
    fs=d["fields"];assert len(fs)==n and len({f["hash"] for f in fs})==n
    assert table==[(int(f["hash"],16),f["offset"]) for f in fs]
    for i,f in enumerate(fs):
        end=fs[i+1]["offset"] if i+1<n else size
        assert end-f["offset"]==f["span"]
        if f["hashed_string"]:assert crc(f["hashed_string"])==int(f["hash"],16)
    offset=start+8*n
    assert offset+count*size<=len(raw)
    assert sha(raw)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    stats={f["hash"]:Counter() for f in fs}; ids=set(); bykind=defaultdict(Counter)
    names=[f["exact_name"] or "hash_"+f["hash"] for f in fs]
    assert len(set(names))==107
    with gzip.open(out/"ItemParam.named_v11.csv.gz","wt",encoding="utf8",newline="") as fp:
        w=csv.writer(fp);w.writerow(["row_index","row_offset","row_sha256"]+names)
        for i in range(count):
            off=offset+i*size;b=raw[off:off+size]
            ident=int.from_bytes(b[280:282],"little");assert ident not in ids;ids.add(ident)
            vals=[]
            for f in fs:
                chunk=b[f["offset"]:f["offset"]+f["span"]]
                v=value(chunk,f);vals.append(v);stats[f["hash"]][chunk.hex()]+=1
                if f["exact_name"] is None:
                    kind=int.from_bytes(b[112:116],"little")
                    bykind[(f["hash"],kind)][chunk.hex()]+=1
            w.writerow([i,off,sha(b)]+vals)
    profiles=[]
    for f in fs:
        c=stats[f["hash"]]
        profiles.append({**f,"distinct_raw_values":len(c),"top_raw_values":[{"hex_le":h,"count":v} for h,v in c.most_common(12)]})
    dump(out/"field_value_profiles.json",profiles)
    dump(out/"unknown_field_kind_profiles.json",[{"hash":h,"kind_crc32":f"0x{k:08X}","distinct":len(c),"top_raw_values":c.most_common(8)} for (h,k),c in sorted(bykind.items())])
    return {"rows":count,"fields":n,"field_slices":count*n,"source_sha256":sha(raw),"crc_exact":sum(bool(f["hashed_string"]) for f in fs),"width_equal":sum(f["span_status"]=="equal" for f in fs),"width_different":sum(f["span_status"]=="different_preserve_full_span" for f in fs)}
def wide_move(w):
    # MOVZ/MOVK, W or X form, only the two low halfwords of a u32.
    op=w&0x7f800000
    if op not in (0x52800000,0x72800000):return None
    shift=(w>>21)&3
    if shift>1:return None
    return (op,w&31,shift,(w>>5)&65535)
def candidates(code,keys):
    # Bound to a same-register pair within 8 instructions. Not reaching-definition proof.
    lows=defaultdict(set)
    for k in keys:
        lows[(0,k&65535)].add(k)
        lows[(1,k>>16)].add(k)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        m=wide_move(w)
        if not m or m[0]!=0x52800000:continue
        _,reg,shift,imm=m;possible=lows.get((shift,imm))
        if not possible or reg==31:continue
        for dist in range(1,9):
            p=4*(j+dist)
            if p+4>len(code):break
            k=wide_move(struct.unpack_from("<I",code,p)[0])
            if k and k[1]==reg:
                if k[0]==0x72800000 and k[2]!=shift:
                    val=(imm<<(16*shift))|(k[3]<<(16*k[2]))
                    if val in possible:yield val,reg,4*j,p
                break
def native(root,out,d):
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0]; ex=[s for s in es if s["flags"]&1]
    for off in range(0,len(code),4096):
        b=code[off:off+4096]
        assert get_bytes_va(elf,ex,base+start+off,len(b))==b
    keys={int(f["hash"],16) for f in d["fields"]}
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    evidence=defaultdict(list)
    for val,reg,a,b in candidates(code,keys):
        lo=max(0,a-24);hi=min(len(code),b+160)
        ins=list(cs.disasm(code[lo:hi],BASE+start+lo))
        regnames={f"w{reg}",f"x{reg}"}
        compare=[];load=[];between_write=False
        for i in ins:
            pc=i.address-BASE-start
            if a<pc<b:
                try:between_write|=bool(regnames & {i.reg_name(r) for r in i.regs_access()[1]})
                except Exception:between_write=True
            if pc>b and i.mnemonic=="cmp" and any(o.type==ARM64_OP_REG and i.reg_name(o.reg) in regnames for o in i.operands):
                compare.append(hex(i.address))
            if pc>b and i.mnemonic.startswith(("ldr","ldur")):load.append(hex(i.address))
        evidence[val].append({"movz_va":hex(BASE+start+a),"movk_va":hex(BASE+start+b),"register":reg,"intervening_write":between_write,"nearby_compare_va":compare,"nearby_load_va":load,"context":[{"va":hex(i.address),"bytes":bytes(i.bytes).hex(),"insn":i.mnemonic+" "+i.op_str} for i in ins],"consumer_proven":False})
    # Explicitly preserve field hash hit versus true table reader/consumer distinction.
    output=[]
    for f in d["fields"]:
        hit=evidence[int(f["hash"],16)]
        output.append({"hash":f["hash"],"exact_name":f["exact_name"],"candidate_count":len(hit),"compare_candidate_count":sum(bool(x["nearby_compare_va"]) and not x["intervening_write"] for x in hit),"candidates":hit})
    dump(out/"native_field_hash_xrefs.json",output)
    assert any(x["movz_va"]=="0x1a74014" and x["movk_va"]=="0x1a74018" for x in evidence[0x5270EB75]),"known class anchor missing"
    return {"nso_sha256":sha(nso),"elf_sha256":sha(elf),"code_sha256":sha(code),"fields_with_candidates":sum(x["candidate_count"]>0 for x in output),"fields_with_compare_candidates":sum(x["compare_candidate_count"]>0 for x in output),"candidate_count":sum(x["candidate_count"] for x in output),"unknown_fields_with_candidates":[x["hash"] for x in output if x["exact_name"] is None and x["candidate_count"]>0],"new_table_consumers_proven":0}
def selftest():
    # MOVZ W24,#0xeb75; MOVK W24,#0x5270,LSL#16
    a=0x52800000|(0xeb75<<5)|24;b=0x72800000|(1<<21)|(0x5270<<5)|24
    assert list(candidates(struct.pack("<II",a,b),{0x5270EB75}))==[(0x5270EB75,24,0,4)]
    assert not list(candidates(struct.pack("<II",a,b^1),{0x5270EB75}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);selftest()
    d=json.loads((a.root/DICT).read_text("utf8"))
    report={"schema":"acnh-itemparam-research-v1.1","bcsv":bcsv(a.root,a.out,d),"native":native(a.root,a.out,d),"runtime_verified":False}
    dump(a.out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
