#!/usr/bin/env python3
"""V2.5 gold-rose conditional RNG, branch evidence and state-mask candidates."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode()
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text())
    src=locate(inputs,"flower_instance_v24.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.4"
    assert sha(src.read_bytes())==prev["database_sha256"]=="ecebbc5a99507bbef9d4bc3192430c846780107d4a35d6f4e91fb4991cf933ad"
    m,mc,mr,_=table(root,"FgMainParam")
    assert sha(m)=="a3484de1d6432fb167988fd2f9a769b39c71d06553eca65e364ae12ec132702c"
    plants={u(r,mc,"54706054"):r for r in mr}
    ids=[]
    for pid in range(60278,60287):
        r=plants[pid];ids.append({"id":pid,"hex":f"0x{pid:04X}","label":s(r,mc,"87BF00E8"),"stage":u(r,mc,"F5A73337"),"kind":s(r,mc,"48EF0398")})
    assert [x["stage"] for x in ids]==[1,2,3]*3
    assert [x["kind"] for x in ids]==["PltFlwRose"]*6+["PltFlwRoseGold"]*3
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(addr):
        p=addr-BASE;return next(cs.disasm(code[p-start:p-start+4],p))
    def check(addr,m,op):
        i=ins(addr);assert (i.mnemonic,i.op_str)==(m,op),(hex(addr),i.mnemonic,i.op_str)
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE
        rows=[]
        for i in cs.disasm(code[p-start:q-start],p):
            r={"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
            if i.mnemonic.startswith(("b.","cb","tb")) or i.mnemonic in ("b","bl"):
                im=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
                if im:r["direct_target_va"]=va(im[-1])
            rows.append(r)
        return rows
    gates=[]
    for rng,emit in ((0x012188B0,0x012188C4),(0x01218C48,0x01218C5C)):
        check(rng,"umull","x8, w8, w9");check(rng+4,"lsr","x8, x8, #0x20")
        check(rng+8,"cmp","w8, #0x31");check(emit,"mov","w8, #0xeb7d")
        assert ins(rng+12).mnemonic=="b.hi"
        gates.append({"rng_scale_site":f"0x{rng:08X}","threshold_site":f"0x{rng+8:08X}","child_id_site":f"0x{emit:08X}","scale":100,"max_accepted":49,"child_id":60285})
    # The multiplication high word partitions the uint32 space exactly in half.
    def roll(x):return x*100>>32
    assert [roll(x) for x in (0,(1<<31)-1,1<<31,(1<<32)-1)]==[0,49,50,99]
    assert (50<<32)//100==1<<31
    # Fixed windows are deliberately not called entire functions.
    blocks={
        "gold_path_1_precondition":win(0x01218778,0x012188C4),
        "gold_path_1_result":win(0x012188C4,0x012189B0),
        "gold_path_2_precondition":win(0x01218B00,0x01218C5C),
        "gold_path_2_result":win(0x01218C5C,0x01218DA0),
        "gold_excluded_gene_initializer":win(0x0124F50C,0x0124F650),
    }
    for key,rows in blocks.items():
        print("NATIVE_BLOCK",key,json.dumps([x["va"]+" "+x["instruction"]+(" -> "+x["direct_target_va"] if "direct_target_va" in x else "") for x in rows]))
    # Record candidate memory operations, not object identities. No persistent offset inferred.
    mask_sites=[]
    for k,rows in blocks.items():
        for r in rows:
            if r["instruction"].startswith(("ldrb ","strb ","ldrh ","strh ","tbz ","tbnz ","tst ","bfxil ","ubfx ","bic ","and ","orr ")):
                mask_sites.append({"block":k,**r})
    dest=out/"flower_instance_v25.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        assert old.execute("PRAGMA integrity_check").fetchone()[0]=="ok";old.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE flower_special_rng_branch(site TEXT PRIMARY KEY,scale INTEGER,max_accepted INTEGER,child_id INTEGER REFERENCES flower_stage(plant_id),numerator INTEGER,denominator INTEGER,preconditions_verified INTEGER CHECK(preconditions_verified=0));")
        db.executemany("INSERT INTO flower_special_rng_branch VALUES(?,?,?,?,?,?,0)",[(g["threshold_site"],100,49,60285,1,2) for g in gates])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"gold_rose_native_evidence.json",{"code_sha256":sha(code),"plant_ids":ids,"rng_branches":gates,"blocks":blocks,"mask_candidates":mask_sites,"conditional_probability":{"numerator":1,"denominator":2},"preconditions_verified":False,"water_flag_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.5","gold_rng_branches":gates,"conditional_probability":0.5,"black_rose_ids":[60278,60279,60280],"gold_rose_ids":[60284,60285,60286],"mask_candidate_count":len(mask_sites),"database_sha256":sha(dest.read_bytes()),"preconditions_verified":False,"watering_verified":False,"tool_durability_verified":False,"persistent_record_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
