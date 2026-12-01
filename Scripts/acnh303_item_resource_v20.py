#!/usr/bin/env python3
"""V2.0: original gene table xrefs, inheritance callsite and tool halfword classification.
Only raw/static evidence; no game writes or claimed instance offsets.
"""
import argparse,hashlib,json,struct
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_MEM,ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def va(p):return f"0x{p+BASE:08X}"
def rva(s):return int(s,16)-BASE
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"flower_inheritance_native.json").read_text())
    codec=json.loads(locate(inputs,"flower_native_gene_codec.json").read_text())
    assert codec["decode"]==[0,1,1,2] and codec["encode"]==[0,1,3]
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;ex=[s for s in es if s["flags"]&1]
    start,code=mapped[0];end=start+len(code);assert sha(code)==prev["source_code_sha256"]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(p,back=0,forward=96):
        lo=max(start,p-back);hi=min(end,p+forward)
        return list(cs.disasm(code[lo-start:hi-start],lo))
    def serial(xs):return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in xs]
    def word(p):return struct.unpack_from("<I",code,p-start)[0]
    def rw(i):
        try:return {i.reg_name(r) for r in i.regs_access()[1]}
        except Exception:return {"unknown"}
    def summary(xs):return [f"{va(i.address)} {i.mnemonic} {i.op_str}" for i in xs]
    tables={0x04102EF8-BASE:"decode",0x041749E0-BASE:"encode"}
    assert list(raw(0x04102EF8-BASE,4))==codec["decode"] and list(raw(0x041749E0-BASE,3))==codec["encode"]
    pages={p&~4095 for p in tables};hits=[]
    def add_hit(p,q,a,reg,form):
        # Inspect table base use before register clobber or control flow.
        reads=[];names={f"x{reg}",f"w{reg}"}
        for i in ins(q+4,0,128):
            if i.mnemonic.startswith(("b","cb","tb","ret")):break
            for o in i.operands:
                if o.type==ARM64_OP_MEM and i.reg_name(o.mem.base) in names:
                    reads.append({"site":va(i.address),"instruction":i.mnemonic+" "+i.op_str})
            if names&rw(i) or "unknown" in rw(i):break
        hits.append({"table":tables[a],"address":va(a),"site":va(p),"completion":va(q),"register":reg,"form":form,"base_consumers":reads,"context":serial(ins(p,32,q-p+100))})
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;reg=w&31
        if reg==31:continue
        a=adr_target(w,p)
        if a in tables:add_hit(p,p,a,reg,"ADR")
        pg=adrp_target(w,p)
        if pg not in pages:continue
        names={f"x{reg}",f"w{reg}"}
        for i in ins(p+4,0,48):
            q=i.address;z=int.from_bytes(i.bytes,"little");ad=add_imm(z)
            if ad and ad["rn"]==reg and pg+ad["imm"] in tables:
                add_hit(p,q,pg+ad["imm"],ad["rd"],"ADRP_ADD");break
            if i.mnemonic.startswith(("b","cb","tb","ret")) or names&rw(i) or "unknown" in rw(i):break
    p=0x01218680-BASE
    assert bl_target(word(p),p)==0x01240CD0-BASE
    caller=serial(ins(p,256,256))
    # Capture a bounded surrounding interval, without naming a function from a guessed prologue.
    field_clusters=prev["field_clusters"]
    # Record nearby instruction shape at the 17 already identified halfword candidates;
    # distinguish context+0xE from record+6, without claiming the base type.
    half=[]
    for x in prev["tool_halfword_candidates"]:
        site=rva(x["site"]);w=word(site);off=((w>>10)&4095)*2
        assert off==x["offset"] and w&0xffc00000 in (0x79400000,0x79000000)
        xs=ins(site,48,96);rn=x["base_register"];rt=x["value_register"]
        values={f"w{rt}",f"x{rt}"};base_names={f"x{rn}",f"w{rn}"}
        increments=[];stores=[];comparisons=[]
        if x["op"]=="LDRH":
            for i in ins(site+4,0,80):
                if i.mnemonic.startswith(("b","cb","tb","ret")):break
                regs=[i.reg_name(o.reg) for o in i.operands if o.type==ARM64_OP_REG]
                imm=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
                if i.mnemonic=="cmp" and values.intersection(regs):comparisons.append(va(i.address))
                if i.mnemonic=="add" and len(regs)>=2 and regs[0] in values and regs[1] in values and imm==[1]:
                    increments.append(va(i.address));continue
                if i.mnemonic=="strh" and regs and regs[0] in values and any(o.type==ARM64_OP_MEM and i.reg_name(o.mem.base) in base_names and o.mem.disp==off for o in i.operands):
                    stores.append(va(i.address))
                if (values|base_names)&rw(i) or "unknown" in rw(i):break
        half.append({"site":x["site"],"offset":off,"op":x["op"],"increments":increments,"stores":stores,"comparisons":comparisons,"context":serial(xs),"base_identity_verified":False})
    assert len(half)==17
    dump(out/"gene_consumer_evidence.json",{"source_code_sha256":sha(code),"gene_table_xrefs":hits,"inheritance_caller":caller,"field_clusters":field_clusters,"tool_halfwords":half,"runtime_verified":False})
    # Short console digest is a durable readback surface, full instruction evidence in artifact.
    compact=[{"table":x["table"],"site":x["site"],"completion":x["completion"],"consumers":x["base_consumers"]} for x in hits]
    print("GENE_TABLE_XREFS",json.dumps(compact))
    print("INHERITANCE_CALLER",json.dumps(summary(ins(p,96,96))))
    for x in half:print("HALFWORD",json.dumps({"site":x["site"],"op":x["op"],"offset":x["offset"],"increments":x["increments"],"stores":x["stores"],"comparisons":x["comparisons"],"nearby":[i["va"]+" "+i["instruction"] for i in x["context"][9:18]]}))
    for key,rows in field_clusters.items():
        if key not in ("01232B40","01241660"):continue
        print("GENE_FIELD_CLUSTER",key,json.dumps([r["va"]+" "+r["instruction"] for r in rows if any(t in r["instruction"] for t in ("ubfx","ubfiz","lsr","lsl","and ","ldrb","ldrh","strb","strh","orr "))]))
    report={"schema":"acnh-item-resource-v2.0","decode_table":codec["decode"],"encode_table":codec["encode"],"gene_table_xrefs":dict(Counter(x["table"] for x in hits)),"gene_table_xrefs_with_base_consumer":sum(bool(x["base_consumers"]) for x in hits),"inheritance_caller":"0x01218680","halfword_candidates":len(half),"increment_store_candidates":[x["site"] for x in half if x["increments"] and x["stores"]],"bcsv_column_order_verified":False,"gene_record_offset_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
