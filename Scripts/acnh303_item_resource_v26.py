#!/usr/bin/env python3
"""V2.6 native flower eligibility flag and score model; no runtime mutation."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict,Counter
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
    prev=json.loads(locate(inputs,"manifest.json").read_text())
    src=locate(inputs,"flower_instance_v25.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.5"
    assert sha(src.read_bytes())==prev["database_sha256"]=="aacf524c2a3d9831190ca894a3a0ad89e3b96549aa65b66ac272212a89641f8a"
    sources={}
    for p,h in (("f5/0124f50c.c","a8d5998dfb1bdf7708e30edfa94a397f50a1d84c"),("33/011f3390.c","24022bfc349987697d4ba134eb56bd2923dc4e1e"),("38/011f3880.c","4c5302e4a84a84424bc80c016b914475f04f5acb"),("09/01a50970.c","9b3cdd3ed25e9f3bfc8c4bb3bdb130e950026ec9"),("b9/0122b928.c","b241023f97319c069020d098aca11cfaf524ca44")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(addr):
        p=addr-BASE;return next(cs.disasm(code[p-start:p-start+4],p))
    def check(addr,m,op):
        i=ins(addr);assert (i.mnemonic,i.op_str)==(m,op),(hex(addr),i.mnemonic,i.op_str)
    def branch(addr,m,bit,dest):
        i=ins(addr);assert i.mnemonic==m
        ims=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
        assert ims==[bit,dest-BASE],(hex(addr),ims)
    branch(0x0121887C,"tbz",24,0x01218934)
    branch(0x01218BC4,"tbnz",24,0x01218C18)
    branch(0x01218C14,"tbz",24,0x01218D14)
    for a in (0x0121892C,0x01218CC4,0x01218D0C):check(a,"and","w8, w8, #0xfeffffff")
    check(0x0124F59C,"ubfx","w20, w8, #8, #5")
    check(0x012187F8,"and","w8, w9, w8")
    for a in (0x0121881C,0x01218B04,0x01218B68):check(a,"and","w8, w8, #0xff801fff")
    bits=[]
    for a in range(0x0124F5DC,0x0124F624,4):
        i=ins(a)
        if i.mnemonic=="ubfx":
            ims=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
            assert ims[1]==1;bits.append(ims[0])
    assert sorted(bits)==list(range(13,23))
    def score(c,n,bonus):
        v=c+bonus
        return (5 if v<4 else v*5-10)+(75 if n>=5 else 20 if n==1 else n*15)
    rows=[(c,n,b,score(c,n,b)) for c in range(32) for n in range(11) for b in (0,1)]
    # Exhaustive pure expression cross-check across each state bitmap; no game RNG replay.
    for c in range(32):
        for mask in range(1024):
            for b in (0,1):
                word=c<<8|mask<<13
                t=(word>>8&31)+b
                n=sum((word>>j)&1 for j in range(13,23))
                assert score(c,mask.bit_count(),b)==(5 if t<=3 else t*5-10)+([0,20,30,45,60][n] if n<5 else 75)
    assert len(rows)==704
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    calls=defaultdict(list);targets={a-BASE for a in (0x0124F50C,0x011F3390,0x011F3880,0x01A50970,0x012E5290)}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    score_calls=[{"site":a,"context":win(int(a,16)-32,int(a,16)+80)} for a in calls["0x0124F50C"]]
    print("SCORE_CALLS",json.dumps(score_calls))
    # Scope scan to adjacent flower and plant implementation; immediates do not prove writer identity.
    masks={0x01000000,0xfeffffff,0x7fe000,0xff801fff,0x1f00,0xffffe0ff,0xffffe0ff & 0xffffffff}
    candidates=[]
    for i in cs.disasm(code[0x01230000-BASE-start:0x01260000-BASE-start],0x01230000-BASE):
        if i.mnemonic not in ("and","orr","bic","tst","tbz","tbnz","ubfx","bfi","bfxil"):continue
        ims=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
        if any((n&0xffffffff) in masks for n in ims) or (i.mnemonic in ("tbz","tbnz") and ims and ims[0]==24) or (i.mnemonic in ("ubfx","bfi","bfxil") and ims and (ims[0],ims[1]) in ((8,5),(13,10),(24,1))):
            candidates.append({"site":va(i.address),"instruction":i.mnemonic+" "+i.op_str,"context":win(i.address+BASE-16,i.address+BASE+24)})
    print("MASK_WRITER_CANDIDATES",json.dumps([{"site":r["site"],"instruction":r["instruction"]} for r in candidates][:150]))
    dest=out/"flower_instance_v26.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE flower_free_param_field(bit_start INTEGER PRIMARY KEY,bit_width INTEGER,mask INTEGER,semantic TEXT,evidence TEXT); CREATE TABLE flower_native_score(counter_raw INTEGER,bitmap_count INTEGER,regulation_increment INTEGER,raw_score INTEGER,PRIMARY KEY(counter_raw,bitmap_count,regulation_increment));")
        db.executemany("INSERT INTO flower_free_param_field VALUES(?,?,?,?,?)",[(0,8,255,"gene byte","native initializer and inheritance"),(8,5,0x1f00,"score counter; producer unresolved","0124F59C"),(13,10,0x7fe000,"score bitmap; identity unresolved","0124F5DC..0124F624"),(24,1,0x1000000,"gold rose eligibility","0121887C/01218BC4/01218C14; success clear")])
        db.executemany("INSERT INTO flower_native_score VALUES(?,?,?,?)",rows)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"flower_v26_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"score_function":win(0x0124F50C,0x0124F680),"direct_call_counts":{k:len(v) for k,v in calls.items()},"score_callers":score_calls,"mask_candidates":candidates,"map_write_chain":["0x011F3390","0x011F3880","0x01A50970","0x012E5290"],"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.6","gold_eligibility_bit":24,"gold_clear_sites":["0x0121892C","0x01218CC4","0x01218D0C"],"score_counter_bits":[8,12],"score_bitmap_bits":[13,22],"score_table_rows":len(rows),"score_expression_vectors":32*1024*2,"raw_score_range":[min(r[3] for r in rows),max(r[3] for r in rows)],"direct_call_counts":{k:len(v) for k,v in calls.items()},"mask_candidates":len(candidates),"database_sha256":sha(dest.read_bytes()),"gold_flag_setter_verified":False,"watering_producer_verified":False,"score_final_probability_verified":False,"persistent_record_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
