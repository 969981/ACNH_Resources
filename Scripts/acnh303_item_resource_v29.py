#!/usr/bin/env python3
"""V2.9 flower bitmap writer, action provenance and coordinate bitmap references."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target,adr_target,adrp_target,add_imm
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"flower_instance_v28.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.8"
    assert sha(src.read_bytes())==prev["database_sha256"]=="640ce9666cf71d75b8b67c59160428330f7ea807b0789f3d65961b2f36d5956b"
    sources={}
    for p,h in (("db/022bdbf0.c","a22197ccc95bd5b83d054ac7fff93973107c55b1"),("62/022a6204.c","0717782cb009bca4ce42674b9af8a363b4137d9d"),("b5/0122b534.c","e99d6d11dd4ebf3d8437ccd2aedd6055a962d483")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(a):
        p=a-BASE;return next(cs.disasm(code[p-start:p-start+4],p))
    def check(a,m,o):
        i=ins(a);assert (i.mnemonic,i.op_str)==(m,o),(hex(a),i.mnemonic,i.op_str)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE);rows=[]
        for i in cs.disasm(code[p-start:q-start],p):
            r={"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
            if i.mnemonic.startswith(("b.","cb","tb")) or i.mnemonic in ("b","bl"):
                im=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
                if im:r["target"]=va(im[-1])
            rows.append(r)
        return rows
    check(0x022C291C,"cmp","w23, #9")
    assert ins(0x022C2918).mnemonic=="tbz" and ins(0x022C2920).mnemonic=="b.hi"
    for a,m,o in ((0x022C2924,"ldr","w8, [sp, #0x9c]"),(0x022C2928,"mov","w9, #0x2000"),(0x022C292C,"lsl","w9, w9, w23"),(0x022C2930,"and","w9, w9, #0x7fe000"),(0x022C2934,"orr","w8, w8, w9"),(0x022C2938,"str","w8, [sp, #0x9c]"),(0x022C2954,"ldr","w8, [sp, #0x14]"),(0x022C295C,"add","x0, sp, #0x90")):check(a,m,o)
    assert ins(0x022C2958).mnemonic=="cbz"
    assert bl_target(int.from_bytes(ins(0x022C2960).bytes,"little"),0x022C2960-BASE)==0x0124F928-BASE
    # Same stack wrapper +0xC = sp+0x9C. Prove local bit-set transformation, not identity of index.
    rows=[]
    for old in range(1024):
        for idx in range(10):
            new=old|(1<<idx)
            rows.append((old,idx,new,new.bit_count(),new.bit_count()-old.bit_count()))
            for enabled in (False,True):
                word=0xa58010ff|(old<<13)
                actual=word|(((0x2000<<idx)&0x7fe000) if enabled else 0)
                expected=(word&~0x7fe000)|((new if enabled else old)<<13)
                assert actual==expected and (actual^word)&~0x7fe000==0
                assert actual|(((0x2000<<idx)&0x7fe000) if enabled else 0)==actual
    assert len(rows)==10240
    # Static global bitmap xrefs: exact ADR and bounded ADRP+ADD. Only candidate address consumers.
    target=0x0514DA88-BASE;page=target&~4095
    refs=[];targets={a-BASE for a in (0x022BDBF0,0x022A6204,0x0122B534,0x0124F928)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
        if adr_target(w,p)==target:
            refs.append({"site":va(p),"form":"ADR","context":win(p+BASE-24,p+BASE+64)})
        if adrp_target(w,p)!=page:continue
        rd=w&31
        for k in range(1,13):
            if j+k>=len(code)//4:break
            z=struct.unpack_from("<I",code,(j+k)*4)[0];a=add_imm(z)
            if a and a["rn"]==rd and page+a["imm"]==target:
                refs.append({"site":va(p),"consumer":va(p+k*4),"form":"bounded ADRP_ADD","context":win(p+BASE-24,p+BASE+96)});break
            if z&0x7c000000==0x14000000:break
    # Print full bounded predecessor window and definitions of key registers/stack gate.
    predecessor=win(0x022C2100,0x022C2964)
    definitions=[r for r in predecessor if r["instruction"].split(" ",1)[-1].startswith(("w23,","x23,","w27,","x27,")) or "[sp, #0x14]" in r["instruction"]]
    print("ACTION_DEFINITIONS",json.dumps(definitions))
    print("ACTION_PREDECESSOR",json.dumps([r["va"]+" "+r["instruction"]+(" -> "+r["target"] if "target" in r else "") for r in predecessor]))
    print("COORD_BITMAP_XREFS",json.dumps(refs[:80]))
    print("ACTION_DIRECT_CALLS",json.dumps({k:v[:128] for k,v in calls.items()}))
    dest=out/"flower_instance_v29.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE flower_bitmap_transition(bitmap_before INTEGER,slot_index INTEGER,bitmap_after INTEGER,popcount_after INTEGER,popcount_delta INTEGER,PRIMARY KEY(bitmap_before,slot_index));")
        db.executemany("INSERT INTO flower_bitmap_transition VALUES(?,?,?,?,?)",rows)
        db.execute("UPDATE flower_free_param_field SET evidence=? WHERE bit_start=13",("0124F50C popcount; 022C2918..2938 gated indexed OR; slot identity unresolved",))
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"flower_v29_native_evidence.json",{"source_decompile_sha256":sources,"code_sha256":sha(code),"action_predecessor":predecessor,"action_definitions":definitions,"coordinate_bitmap_refs":refs,"direct_callers":dict(calls),"identity_mapping_verified":False,"watering_action_verified":False})
    report={"schema":"acnh-item-resource-v2.9","bitmap_transition_rows":len(rows),"bitmap_mask_vectors":len(rows)*2,"bitmap_indices":10,"bitmap_setter_site":"0x022C2934","gold_setter_call":"0x022C2960","coordinate_bitmap_reference_candidates":len(refs),"action_definition_candidates":len(definitions),"database_sha256":sha(dest.read_bytes()),"slot_identity_verified":False,"watering_action_verified":False,"tool_durability_verified":False,"disk_save_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
