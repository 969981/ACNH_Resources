#!/usr/bin/env python3
"""V3.3 native remaining durability and conditional fortune model."""
import argparse,hashlib,json,sqlite3,struct
from collections import defaultdict
from pathlib import Path
from fractions import Fraction
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
from acnh303_tool_counter_codec import get_count,add_count
from acnh303_item_record_codec import ItemRecord
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def remaining(record,limit,*,eligible=False):
    if eligible is not True:raise ValueError("native eligibility required")
    return limit-get_count(record,eligible=True)
def fortune_delta(delta,fortune,random32,*,fortune_enabled):
    if not 0<=delta<=0x7fffffff-1024 or not 0<=random32<1<<32:raise ValueError("bounded input required")
    if not fortune_enabled:return delta
    if fortune==5:return 0
    if fortune==6:return delta+int((random32*99>>32)<30)
    return delta
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v32.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.2"
    assert sha(src.read_bytes())==prev["database_sha256"]=="4b5b168f9f2552451437974af1842c2dcf336a263065b1d2f52a7fc70ac7298f"
    sources={}
    for p,h in (("55/01ae5538.c","bb08870790c95edf357e6719791f8862d8767a8a"),("69/02556920.c","e561a39aba5d1f93d32066bdabba3f6ece653fae"),("6d/02556d7c.c","323e4e92ef650fd0dc2f3a586efb57d737dfb889"),("71/02557120.c","d656c726959a2c5988e02a7a0c618a1ce7431163"),("57/01ae5784.c","a771b0ff067e1231722920344ccd16901dd2875e")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    def check(a,t):
        v=win(a,a+4);assert v and v[0]["instruction"]==t,(hex(a),v)
    check(0x01AE56A8,"mov w20, w0")
    check(0x01AE5760,"ldrh w8, [x21, #2]")
    check(0x01AE5764,"and w8, w8, #0x3ff")
    check(0x01AE5770,"sub w0, w20, w8")
    for a,t in ((0x01AE56A4,0x01AE5210),(0x02557064,0x01AE4C0C),(0x025572C8,0x01AE5210),(0x02BD4DEC,0x01AE4E50),(0x03590CCC,0x01AE4E50)):
        p=a-BASE;assert bl_target(struct.unpack_from("<I",code,p-start)[0],p)==t-BASE
    # Uniform integer threshold probability, not the distribution of actual system-tick RNG.
    N=1<<32;cut=(30*N+98)//99
    assert ((cut-1)*99>>32)==29 and (cut*99>>32)==30
    fv=0
    for d in range(201):
        for f in range(8):
            for enabled in (False,True):
                for r in (0,cut-1,cut,N-1):
                    z=fortune_delta(d,f,r,fortune_enabled=enabled)
                    assert z==(0 if enabled and f==5 else d+1 if enabled and f==6 and r<cut else d);fv+=1
    dest=out/"item_instance_v33.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE tool_remaining_model(item_id INTEGER REFERENCES tool_resource(item_id),use_count INTEGER,raw_limit INTEGER,remaining_signed INTEGER,PRIMARY KEY(item_id,use_count)); CREATE TABLE tool_native_operation(name TEXT PRIMARY KEY,va TEXT,evidence TEXT); CREATE TABLE tool_fortune_rule(fortune_value INTEGER PRIMARY KEY,delta_rule TEXT,random_scale INTEGER,threshold_exclusive INTEGER,accepted_values INTEGER,denominator INTEGER);")
        tools=db.execute("SELECT t.item_id,o.raw_use_parameter FROM tool_resource t JOIN tool_outfit_use_link l USING(item_id) JOIN outfit_use_parameter o USING(outfit_hash)").fetchall()
        assert len(tools)==37 and all(limit>0 for _,limit in tools)
        rows=[]
        for iid,limit in tools:
            for c in range(1024):
                r=ItemRecord(iid,0,0,0xfc00abcd|(c<<16))
                v=remaining(r,limit,eligible=True);assert v==limit-c
                rows.append((iid,c,limit,v))
        db.executemany("INSERT INTO tool_remaining_model VALUES(?,?,?,?)",rows)
        db.executemany("INSERT INTO tool_native_operation VALUES(?,?,?)",[("remaining_signed","0x01AE5538","eligible context: effective limit minus use count"),("use_limit","0x01AE5210","68DB76C2 signed short; category fallback"),("consume_with_fortune","0x02556D7C","TodayFortune 5/6; category and mode gates"),("equipped_update","0x02556920","conditional record commit and notification"),("fortune_category_exclusion","0x01AE5784","native kind index 0x3A..0x43"),("use_limit_wrapper","0x02557120","eligible outfit limit"),("reset_candidate_1","0x02BD4DEC","counter clear near remake access"),("reset_candidate_2","0x03590CCC","counter clear near remake access")])
        db.executemany("INSERT INTO tool_fortune_rule VALUES(?,?,?,?,?,?)",[(5,"zero",None,None,None,None),(6,"conditional_plus_one",99,30,cut,N)])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    targets={x-BASE for x in (0x01AE5538,0x02556D7C,0x02556920,0x02557120,0x01AE5784,0x01AE4E50)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    contexts={k:[{"site":a,"context":win(int(a,16)-32,int(a,16)+96)} for a in v[:128]] for k,v in calls.items()}
    for k,v in contexts.items():print("NATIVE_CALLS",k,json.dumps(v))
    dump(out/"tool_v33_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"direct_callers":dict(calls),"caller_contexts":contexts,"fortune_gate":{"excluded_native_kind_range":[58,67],"mode_comparison_raw":"0xDB5D97B8","random_scale":99,"threshold_exclusive":30},"reset_candidates":["0x02BD4DEC","0x03590CCC"],"break_path_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.3","tool_remaining_rows":len(rows),"fortune_vectors":fv,"fortune_extra_uniform_numerator":cut,"fortune_extra_uniform_denominator":N,"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"remaining_static_verified":True,"fortune_static_verified":True,"break_path_verified":False,"reset_action_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
