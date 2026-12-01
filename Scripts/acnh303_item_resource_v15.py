#!/usr/bin/env python3
"""V1.5: scoped GOT loads, conditional FreeParam and unknown-field evidence.
No native binding or instance eligibility inferred from a static match.
"""
import argparse, hashlib, json, sqlite3, struct
from collections import Counter, defaultdict
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from acnh303_item_resource_v12 import table, field, dump
from acnh303_item_resource_v14 import locate
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf, get_bytes_va, adrp_target, add_imm
from acnh303_item_record_codec import ItemRecord, selftest as record_test
from acnh303_remake_codec import vectors, decode as remake_decode

FOCUS={"164A5F24":"clothing_style_candidate","263C3CED":"npc_behavior_candidate","094E5AF8":"direction_candidate"}
SOURCE="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ldr64(w):
    if w & 0xffc00000 != 0xf9400000:return None
    return ((w>>5)&31,w&31,((w>>10)&4095)*8)
def va(p):return f"0x{p+BASE:08X}"
def regnum(name):
    if name in ("sp","wsp","xzr","wzr"):return 31
    if name.startswith(("x","w")) and name[1:].isdigit():return int(name[1:])
    return None
def stops(ins):
    # Stop at any control-flow boundary; never follow a speculative path.
    return ins.mnemonic in ("b","bl","br","blr","ret","eret","cbz","cbnz","tbz","tbnz","brk") or ins.mnemonic.startswith(("b.","blra","bra","reta"))
def context(ins):return {"va":va(ins.address),"bytes":bytes(ins.bytes).hex(),"instruction":ins.mnemonic+" "+ins.op_str}
def trace(cs,code,start,p,pg,slots):
    i=p-start
    ins=list(cs.disasm(code[i:min(len(code),i+52)],p))
    if not ins:return []
    reg=struct.unpack_from("<I",code,i)[0]&31
    if reg==31:return []
    addr={reg:pg}; found=[]; tracked={}
    for op in ins[1:]:
        w=int.from_bytes(op.bytes,"little")
        if stops(op):
            if op.mnemonic=="blr":
                rn=(w>>5)&31
                if rn in tracked:tracked[rn]["indirect_call_candidate_va"]=va(op.address)
            if op.mnemonic=="bl":
                for r,row in tracked.items():
                    if r<8:row["direct_call_argument_candidate"]={"register":f"x{r}","site_va":va(op.address),"target_operand":op.op_str}
            break
        ad=add_imm(w);ld=ldr64(w)
        new_addr=None;new_track=None
        if ad and ad["rn"] in addr and ad["rd"]!=31 and op.mnemonic=="add" and op.op_str.startswith("x"):
            new_addr=(ad["rd"],addr[ad["rn"]]+ad["imm"])
        if ld:
            rn,rt,off=ld
            if rn in addr and rt!=31 and addr[rn]+off in slots:
                slot=addr[rn]+off
                row={"adrp_va":va(p),"load_va":va(op.address),"slot_va":va(slot),"target_table_va":va(slots[slot]["target"]),"field_hashes":sorted(slots[slot]["fields"]),"load_register":f"x{rt}","binding_proven":False}
                found.append(row);new_track=(rt,row)
        try:_,writes=op.regs_access()
        except Exception:break
        for r in writes:
            n=regnum(op.reg_name(r))
            addr.pop(n,None);tracked.pop(n,None)
        if new_addr:addr[new_addr[0]]=new_addr[1]
        if new_track:tracked[new_track[0]]=new_track[1]
    for row in found:row["bounded_context"]=[context(x) for x in ins]
    return found
def native(root,prior,out):
    elf,nso,mapped,_,_,_,rel=decode(root)
    segs=parse_elf(elf);base=min(s["vaddr"] for s in segs)&~4095;ex=[s for s in segs if s["flags"]&1]
    start,code=mapped[0]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    tables=defaultdict(set)
    for row in prior:
        if row["field_hash"] not in FOCUS:continue
        for cand in row["candidates"]:
            tables[int(cand["table_va"],16)-BASE].add(row["field_hash"])
    slots={p:{"target":r["addend"],"fields":tables[r["addend"]]} for p,r in rel.items() if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in tables}
    pages={p&~4095 for p in slots};pages|={p-4096 for p in list(pages)} # bounded ADD can cross a page
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    hits=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x9f000000!=0x90000000:continue
        p=start+i*4;pg=adrp_target(w,p)
        if pg in pages:hits.extend(trace(cs,code,start,p,pg,slots))
    dump(out/"got_enum_candidates.json",{"source_code_sha256":hashlib.sha256(code).hexdigest(),"candidate_tables":{va(t):sorted(h) for t,h in tables.items()},"relative_pointer_slots":[{"slot_va":va(p),"table_va":va(r["target"]),"fields":sorted(r["fields"])} for p,r in sorted(slots.items())],"loads":hits,"new_binding_proven":0})
    return {"candidate_tables":len(tables),"relative_slots":len(slots),"loads":len(hits),"indirect_calls":sum("indirect_call_candidate_va" in x for x in hits),"direct_call_arguments":sum("direct_call_argument_candidate" in x for x in hits)}
def profiles(root,base,out):
    raw,cols,rows,_=table(root,"ItemParam")
    assert hashlib.sha256(raw).hexdigest()==SOURCE and len(rows)==11178 and len(cols)==107
    assert {h:cols[h] for h in FOCUS}=={"164A5F24":(140,4),"263C3CED":(172,4),"094E5AF8":(72,4)}
    with sqlite3.connect(base) as src:
        assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        original=dict(src.execute("SELECT item_id,raw_bytes FROM item_raw"))
        kinds=dict(src.execute("SELECT item_id,base_kind FROM hist_item_identity"))
        by_kind=src.execute("SELECT k.base_kind,u.native_parameter_type,u.free_param_quantity_model,count(*) FROM item_resource_unified u JOIN hist_item_identity k ON k.item_id=u.id GROUP BY 1,2,3 ORDER BY 1,2,3").fetchall()
    assert len(original)==len(kinds)==len(rows)
    counts=Counter();members=[]
    for b in rows:
        i=int.from_bytes(field(b,cols,"54706054"),"little");assert original[i]==b
        for h in FOCUS:
            v=field(b,cols,h).hex();u=int.from_bytes(bytes.fromhex(v),"little")
            counts[h,kinds[i],u]+=1;members.append((i,h,u))
    dbpath=out/"item_resource_v15_evidence.sqlite3";assert not dbpath.exists()
    with sqlite3.connect(dbpath) as db:
        db.executescript("""
        CREATE TABLE unknown_field(hash TEXT PRIMARY KEY,offset INTEGER,span INTEGER,semantic_candidate TEXT,exact_name TEXT CHECK(exact_name IS NULL));
        CREATE TABLE unknown_item_value(item_id INTEGER,hash TEXT REFERENCES unknown_field(hash),raw_u32 INTEGER,PRIMARY KEY(item_id,hash));
        CREATE TABLE unknown_kind_value(hash TEXT,kind TEXT,raw_u32 INTEGER,item_count INTEGER,PRIMARY KEY(hash,kind,raw_u32));
        CREATE TABLE freeparam_kind_profile(kind TEXT,native_type TEXT,quantity_model TEXT,item_count INTEGER,PRIMARY KEY(kind,native_type,quantity_model));
        CREATE TABLE freeparam_rule(rule_id TEXT PRIMARY KEY,mask_hex TEXT,evidence_scope TEXT,instance_gate_required INTEGER,runtime_verified INTEGER CHECK(runtime_verified=0));
        """)
        db.execute("PRAGMA foreign_keys=ON")
        db.executemany("INSERT INTO unknown_field VALUES(?,?,?,?,NULL)",[(h,*cols[h],v) for h,v in FOCUS.items()])
        db.executemany("INSERT INTO unknown_item_value VALUES(?,?,?)",members)
        db.executemany("INSERT INTO unknown_kind_value VALUES(?,?,?,?)",[(h,k,v,c) for (h,k,v),c in sorted(counts.items())])
        db.executemany("INSERT INTO freeparam_kind_profile VALUES(?,?,?,?)",by_kind)
        db.executemany("INSERT INTO freeparam_rule VALUES(?,?,?,1,0)",[
            ("ordinary_count","000000FF","record+4 low byte, conditional eligibility; quantity=raw+1"),
            ("remake_word_mode","0018","16-bit parameter word only; record location not inferred"),
            ("remake_word_value","1FE0","16-bit parameter word only; record location not inferred"),
            ("remake_word_preserve","E007","16-bit parameter word only; preserve raw bits"),
            ("denomination_id",None,"ID lookup only, not a FreeParam mask"),
            ("tool_durability",None,"unresolved"),("fence",None,"unresolved"),("ladder",None,"unresolved"),
            ("phone",None,"unresolved"),("flower_genes_water",None,"unresolved")])
        assert db.execute("SELECT count(*) FROM unknown_item_value").fetchone()[0]==33534
        assert db.execute("SELECT sum(item_count) FROM freeparam_kind_profile").fetchone()[0]==11178
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    return {"unknown_members":len(members),"unknown_kind_value_groups":len(counts),"kind_profiles":len(by_kind),"distinct_values":{h:len({v for f,k,v in counts if f==h}) for h in FOCUS},"database_sha256":sha(dbpath)}
def tests():
    record_test();assert ldr64(0xf9400420)==(1,0,8) and ldr64(0xb9400420) is None
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    # ADRP x1; LDR x0,[x1,#8]; BLR x0. A clobber must suppress the indirect edge.
    words=[0x90000001,0xf9400420,0xd63f0000]
    def run(ws):return trace(cs,struct.pack("<"+"I"*len(ws),*ws),0,0,0x1000,{0x1008:{"target":0x2000,"fields":{"164A5F24"}}})
    hit=run(words);assert len(hit)==1 and "indirect_call_candidate_va" in hit[0]
    hit=run(words[:2]+[0xd2800000,words[2]]);assert len(hit)==1 and "indirect_call_candidate_va" not in hit[0]
    assert not run([words[0],0xd2800001,*words[1:]])
    for x in vectors():
        if x["expected"] is not None:
            assert (x["word"]&0xe007)==(x["expected"]&0xe007)
            a,m,v,z=remake_decode(x["expected"]);assert m==x["mode"] and v==x["value"]+(100 if x["special"] else 0)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();tests();a.out.mkdir(parents=True,exist_ok=True)
    base=locate(a.inputs,"item_resource_unified.sqlite3")
    manifest=json.loads(locate(a.inputs,"manifest-v14.json").read_text())
    assert sha(base)==manifest["integration"]["database_sha256"] and manifest["integration"]["item_rows"]==11178
    prior=json.loads(locate(a.inputs,"native_enum_pointer_candidates.json").read_text())
    report={"schema":"acnh-item-resource-v1.5","v14_database_sha256":sha(base),"profiles":profiles(a.root,base,a.out),"native":native(a.root,prior,a.out),"new_exact_names":0,"runtime_verified":False}
    dump(a.out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
