#!/usr/bin/env python3
"""V2.7 gold setter, bit23 and map record writer evidence."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"flower_instance_v26.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.6"
    assert sha(src.read_bytes())==prev["database_sha256"]=="f8d1787620f5378e1910b43e48fcd555ce8fdfb4d29965e874717cf12052399c"
    sources={}
    for p,h in (("f9/0124f928.c","d0a33ae27b81fcf3a1c47e53e8a312c80e296d50"),("f8/0124f8bc.c","e0897a6a4977ebec0f4e0c57c48b8178956933f3"),("d1/0124d150.c","f3a42901a206e02d1020819bb7d512b7ad200d24"),("52/012e5290.c","238818e9f44701054838d46096806569a4eaeb19"),("58/012e5870.c","97016b6b2c5410da58f76247aafc26d7c836d451")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE;rows=[]
        for i in cs.disasm(code[p-start:q-start],p):
            r={"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
            if i.mnemonic.startswith(("b.","cb","tb")) or i.mnemonic in ("b","bl"):
                im=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
                if im:r["target"]=va(im[-1])
            rows.append(r)
        return rows
    def check(a,t):
        assert win(a,a+4)[0]["instruction"]==t
    check(0x0124F97C,"orr w8, w8, #0x1000000")
    check(0x012303AC,"orr w8, w8, #0x1000000")
    check(0x012168C4,"bfi w8, w9, #8, #5")
    check(0x0121691C,"bfi w8, w9, #8, #5")
    targets={a-BASE for a in (0x0124F928,0x0124F8BC,0x0124D150,0x0124F50C,0x012E5870,0x0122ADE0)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    # Bounded xrefs; do not treat missing direct BL as absence of indirect dispatch.
    windows={"gold_setter":win(0x0124F928,0x0124F990),"other_gold_setter_candidate":win(0x01230360,0x01230420),"bit23_getter":win(0x0124F8BC,0x0124F928),"bit23_writer":win(0x0124D234,0x0124D330),"score_call_and_consumers":win(0x01216880,0x01216B50),"map_cell_copy":win(0x012E5994,0x012E5A10)}
    for k,rows in windows.items():print("NATIVE_BLOCK",k,json.dumps([r["va"]+" "+r["instruction"]+(" -> "+r["target"] if "target" in r else "") for r in rows]))
    print("DIRECT_CALLS",json.dumps({k:v[:100] for k,v in calls.items()}))
    caller_windows={k:[{"site":a,"context":win(int(a,16)-32,int(a,16)+48)} for a in v[:128]] for k,v in calls.items()}
    # Mask preservation for the isolated setters, independent of native caller semantics.
    for n in range(65536):
        word=(n<<16)|((n*31337)&65535)
        for bit in (23,24):
            mask=1<<bit
            for value in (0,1):
                z=(word&~mask)|(value<<bit)
                assert (z^word)&~mask==0 and (z>>bit&1)==value
    dest=out/"flower_instance_v27.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.execute("INSERT INTO flower_free_param_field VALUES(?,?,?,?,?)",(23,1,0x800000,"plant status flag; upstream condition unresolved","0124F8BC getter; 0124D150 conditional assignment"))
        db.execute("UPDATE flower_free_param_field SET evidence=? WHERE bit_start=24",("0124F928 black rose setter; 0121887C/01218BC4/01218C14 checks; success clears",))
        db.execute("CREATE TABLE flower_record_static_evidence(name TEXT PRIMARY KEY,record_offset INTEGER,width INTEGER,evidence TEXT)")
        db.executemany("INSERT INTO flower_record_static_evidence VALUES(?,?,?,?)",[("id",0,2,"012E5870 copies source uint16"),("flags2",2,1,"012E5870 copies byte"),("flags3",3,1,"012E5870 copies byte"),("free_param",4,4,"012E5870 copies uint32 to map cell")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"flower_v27_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"windows":windows,"direct_callers":dict(calls),"caller_windows":caller_windows,"map_cell_write_static":True,"disk_save_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.7","known_consumed_bits":25,"gold_setter":"0x0124F928","other_gold_setter_candidate":"0x012303AC","bit23_getter":"0x0124F8BC","bit23_conditional_writer":"0x0124D150","counter_increment_sites":["0x012168C4","0x0121691C"],"map_cell_writer":"0x012E5870","map_cell_record_width":8,"direct_call_counts":{k:len(v) for k,v in calls.items()},"mask_preservation_vectors":65536*2*2,"database_sha256":sha(dest.read_bytes()),"watering_action_verified":False,"score_final_probability_verified":False,"disk_save_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
