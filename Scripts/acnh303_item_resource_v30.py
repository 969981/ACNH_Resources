#!/usr/bin/env python3
"""V3.0 offline codec and native identity/bitmap evidence."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from fractions import Fraction
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
from acnh303_flower_instance_codec import *
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"flower_instance_v29.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.9"
    assert sha(src.read_bytes())==prev["database_sha256"]=="d5f2f7803838b17a6c4a3a8e07c850b281110cefc65700f6f265fd18e7eefd08"
    sources={}
    for p,h in (("22/022c22f4.c","3bdf11fb48ba5fbdde4816b5c8921098fd2bc560"),("a7/0122a7f0.c","00afb7c7db064b7beef5c1dd31b96cbf662ad8af"),("aa/0122aaa0.c","e4db3ea99c04266e246e07b7fcb1b196268f8df6"),("44/04004450.c","61b9cc36834cd89463a5a030675b426c066fac44")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def check(a,m,o):
        p=a-BASE;i=next(cs.disasm(code[p-start:p-start+4],p));assert (i.mnemonic,i.op_str)==(m,o),(hex(a),i.mnemonic,i.op_str)
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    for a,m,o in ((0x022C2410,"ldrb","w8, [x23, #0x1c]"),(0x022C24F4,"orr","w8, w8, #0x1000000"),(0x022C2610,"add","x8, x8, #0x38"),(0x022C261C,"cmp","x8, #0x230"),(0x0122A8B4,"orr","w8, w11, w8"),(0x0122A8BC,"strb","w8, [x10, x9]"),(0x0122AB64,"bic","w8, w11, w8"),(0x0122AB6C,"strb","w8, [x10, x9]")):check(a,m,o)
    counts=defaultdict(int)
    for byte in range(256):
        assert decode_genes(encode_genes(decode_genes(byte)))==decode_genes(byte);counts["gene"]+=1
    for c in range(32):
        for slots in range(1024):
            f=FlowerRecord(60279,0x91,0x83,0xfe8000ab|(c<<8)|(slots<<13))
            assert FlowerRecord.unpack(f.pack())==f;counts["roundtrip"]+=1
            for new,mask in ((f.increment_counter(),COUNTER),(f.grant_gold(),GOLD),(f.consume_gold_on_success(),GOLD),(f.with_gene_byte(0x43),GENE),(f.with_coordinate_status(False),STATUS),(f.clear_score_state(),COUNTER|SLOTS)):
                assert (new.free_param^f.free_param)&~mask==0 and new.pack()[:4]==f.pack()[:4];counts["preservation"]+=1
            for idx in range(10):
                z=f.set_slot(idx);assert z.slots==slots|(1<<idx) and z.set_slot(idx)==z;counts["slot"]+=1
    for y in range(128):
        for x in range(144):
            b=bytes(2304);z,already=bitmap_update(b,x*2,y*2,True)
            assert not already and bitmap_get(z,x*2+1,y*2+1)
            assert bitmap_update(z,x*2,y*2,True)==(z,True)
            assert bitmap_update(z,x*2,y*2,False)==(b,False)
            assert bitmap_update(b,x*2,y*2,False)==(b,True);counts["coordinate"]+=1
    assert coordinate_index(-1,-1)==(0,0) and coordinate_index(-2,0) is None
    dest=out/"flower_instance_v30.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        for i,b,j,p,s,t in db.execute("SELECT native_index,gene_byte,original_row,primary_id,secondary_id,preferred_id_before_stage FROM gene_lookup"):
            assert lookup_gene(db,i,b)==(j,p,s,t);counts["lookup"]+=1
        for c,n,b,s,h,d in db.execute("SELECT s.counter_raw,s.bitmap_count,s.regulation_increment,s.raw_score,p.accepted_uint32_values,p.denominator FROM flower_native_score s JOIN flower_score_probability p USING(counter_raw,bitmap_count,regulation_increment)"):
            f=FlowerRecord(60279,0,0,(c<<8)|(((1<<n)-1)<<13))
            assert f.raw_score(b)==s and score_gate_probability(s)==Fraction(h,d);counts["score"]+=1
        db.execute("CREATE TABLE flower_native_operation(name TEXT PRIMARY KEY,va TEXT NOT NULL,scope TEXT NOT NULL)")
        db.executemany("INSERT INTO flower_native_operation VALUES(?,?,?)",[("identity_slot_lookup","0x022C22F4","10 records of 56 bytes; exact identity names unresolved"),("coordinate_bitmap_set","0x0122A7F0","mode 0 and 1; returns prior bit"),("coordinate_bitmap_clear","0x0122AAA0","mode 0 and 1; returns prior cleared state"),("coordinate_bitmap_get","0x0122ADE0","mode 0 and 1"),("special_action_gate","0x022C2410","action context +0x1C bit3 and black rose"),("gold_setter","0x0124F928","black rose record")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    calls=defaultdict(list);targets={a-BASE for a in (0x022C22F4,0x0122A7F0,0x0122AAA0,0x0122ADE0)}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    contexts={k:[{"site":a,"window":win(int(a,16)-32,int(a,16)+64)} for a in v[:128]] for k,v in calls.items()}
    print("NATIVE_CALLS",json.dumps(contexts))
    dump(out/"flower_v30_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"direct_callers":dict(calls),"contexts":contexts,"identity_layout":{"stride":56,"slots":10,"byte_length":560,"invalid_index":4294967295},"action_gate":{"offset":28,"bit":3,"black_rose_only":True,"tool_identity_verified":False},"runtime_verified":False})
    report={"schema":"acnh-flower-instance-v1.0","version":"3.0","tests":dict(counts),"identity_slots":10,"identity_record_bytes":56,"coordinate_bitmap_operations":3,"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"tool_identity_verified":False,"identity_field_names_verified":False,"disk_save_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
