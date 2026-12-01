#!/usr/bin/env python3
"""V1.9 flower inheritance byte codec and bounded halfword consumer discovery."""
import argparse,hashlib,json,struct,itertools
from collections import defaultdict,Counter
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
def va(p):return f"0x{p+BASE:08X}"
def sha(b):return hashlib.sha256(b).hexdigest()
def main(root,out):
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;ex=[s for s in es if s["flags"]&1]
    start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    c=(root/"derived/3.0.3/ghidra12.2/c/0c/01240cd0.c").read_bytes()
    assert hashlib.sha1(b"blob "+str(len(c)).encode()+b"\0"+c).hexdigest()=="6e2bb60e7db19dd6315aa3c5ce1826b6f10617c5"
    assert all(x in c for x in (b"DAT_04102ef8",b"DAT_041749e0",b"param_1 >> 6 & 3",b"param_2 >> 6 & 3",b"DAT_05582b7c"))
    dec=list(raw(0x04102EF8-BASE,4));enc=list(raw(0x041749E0-BASE,3))
    assert set(dec)=={0,1,2} and all(0<=x<=3 for x in enc) and len(set(enc))==3
    assert [dec[x] for x in enc]==[0,1,2]
    # Exhaustive native byte-order round trip. Bit-pair order is NOT yet tied to BCSV column order.
    def unpack(x):return tuple(dec[(x>>s)&3] for s in (0,2,4,6))
    def pack(t):return sum(enc[x]<<(2*i) for i,x in enumerate(t))
    all_rows=[]
    for n in range(256):
        t=unpack(n);canonical=pack(t);assert unpack(canonical)==t
        all_rows.append({"byte":n,"low_to_high_loci":t,"canonical_byte":canonical})
    assert len({r["canonical_byte"] for r in all_rows})==81
    # Allele counts for independent Mendelian choices; not game breeding rates.
    # Exact probability mass as integer counts out of 4^4 possible allele picks.
    def cross(a,b):
        choices=[]
        for x,y in zip(unpack(a),unpack(b)):
            pa=(0,0) if x==0 else (0,1) if x==1 else (1,1)
            pb=(0,0) if y==0 else (0,1) if y==1 else (1,1)
            choices.append([i+j for i in pa for j in pb])
        result=Counter(pack(t) for t in itertools.product(*choices))
        assert sum(result.values())==256
        return result
    canon=sorted({r["canonical_byte"] for r in all_rows})
    pairs=[]
    for a in canon:
        for b in canon:
            res=cross(a,b);assert res==cross(b,a)
            pairs.append({"parent_a":a,"parent_b":b,"outcome_counts":sorted(res.items()),"denominator":256})
    assert len(pairs)==6561
    dump(out/"flower_native_gene_codec.json",{"decode":dec,"encode":enc,"byte_order":"low_to_high_bit_pairs","decode_table_va":"0x04102EF8","encode_table_va":"0x041749E0","all_byte_vectors":all_rows,"bcsv_column_order_verified":False,"record_offset_verified":False})
    dump(out/"flower_cross_reference.json",{"pairs":pairs,"assumption":"independent fair alleles conditional on breeding; not original RNG replay or in-game breeding probability"})
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(p,left=16,right=80):
        lo=max(start,p-left);hi=min(end,p+right)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[lo-start:hi-start],lo)]
    f=0x01240CD0-BASE;calls=[];half=[];paired=[]
    # Record all direct BLs to inherited gene-byte function; local halfword scan is deliberately scoped.
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+4*i
        if bl_target(w,p)==f:calls.append({"site":va(p),"context":win(p,32,48)})
        if not (0x01AD0000-BASE<=p<0x01B20000-BASE):continue
        op=w&0xffc00000
        if op not in (0x79400000,0x79000000):continue
        off=((w>>10)&4095)*2
        if off not in (6,14):continue
        rn=(w>>5)&31;rt=w&31
        if rn==31 or rt==31:continue
        row={"site":va(p),"op":"LDRH" if op==0x79400000 else "STRH","offset":off,"base_register":rn,"value_register":rt,"context":win(p,12,36)}
        half.append(row)
        if op!=0x79400000:continue
        # Adjacent straight-line load/add #1/store using same register and base.
        if i*4+12>len(code):continue
        a,b=struct.unpack_from("<II",code,i*4+4)
        if a&0xffc00000!=0x11000000 or ((a>>10)&4095)!=1 or (a>>22)&1:continue
        if (a>>5)&31!=rt or a&31!=rt:continue
        if b&0xffc00000==0x79000000 and (b>>5)&31==rn and b&31==rt and ((b>>10)&4095)*2==off:
            paired.append({"load":va(p),"increment":va(p+4),"store":va(p+8),"offset":off,"context":win(p,32,64),"tool_identity_proven":False})
    groups={}
    for lo,hi in ((0x01232B40,0x01233280),(0x01241660,0x012418D0),(0x012406A0,0x01240770),(0x01240BE0,0x01240C60),(0x01241170,0x01241220)):
        groups[f"{lo:08X}"] = win(lo-BASE,0,hi-lo)
    dump(out/"flower_inheritance_native.json",{"gene_function":va(f),"entry":win(f,0,1024),"direct_callers":calls,"field_clusters":groups,"tool_halfword_candidates":half,"adjacent_increment_candidates":paired,"source_code_sha256":sha(code),"record_offset_verified":False})
    report={"schema":"acnh-item-resource-v1.9","decode_table":dec,"encode_table":enc,"byte_vectors":256,"canonical_gene_bytes":81,"ordered_parent_pairs":len(pairs),"inheritance_direct_callers":[x["site"] for x in calls],"tool_halfword_candidate_counts":dict(Counter(x["op"] for x in half)),"adjacent_increment_candidates":[{k:v for k,v in x.items() if k!="context"} for x in paired],"bcsv_column_order_verified":False,"gene_record_offset_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.root,a.out)
