#!/usr/bin/env python3
"""V2.4 default flower gene selection and seed inventory link audit."""
import argparse,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text())
    src=locate(inputs,"flower_instance_v23.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.3"
    assert sha(src.read_bytes())==prev["database_sha256"]=="7e80834dbec6a6fc5bb5f673df482a39a5a2a40a63421d6d4448ecd0cd8e7399"
    f,fc,fr,_=table(root,"FgFlowerHeredity");m,mc,mr,_=table(root,"FgMainParam");ip,ic,ir,_=table(root,"ItemParam")
    assert sha(f)=="b5ca86e91bff7cd9f5716504774d0f6ea67d1c182954db4a54285c2718d166d7"
    assert sha(m)=="a3484de1d6432fb167988fd2f9a769b39c71d06553eca65e364ae12ec132702c"
    assert sha(ip)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    plants={u(r,mc,"54706054"):r for r in mr};items={u(r,ic,"54706054"):r for r in ir}
    assert len(items)==11178
    sources={}
    for p,h in (("10/01241050.c","9b15981b1ed0d6acabea35d017683183b54dfc3b"),("18/012418e0.c","d014fd9659a8d6cd08790e5c4de14de80767ad68"),("c1/0124c150.c","2bdb6dc03b681cb47d142c534650db010436a2d6")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    groups=defaultdict(list)
    for j,r in enumerate(fr):
        pid=u(r,fc,"6AA33BF0");flag=u(r,fc,"08D23365")
        g=[u(r,fc,h) for h in ("C7208ADE","D5952530","6D294255","F0FE7AEC")]
        byte=sum([0,1,3][v]<<(2*i) for i,v in enumerate(g))
        groups[pid].append((j,byte,flag))
    defaults=[]
    for pid,rows in sorted(groups.items()):
        preferred=[r for r in rows if r[2]]
        assert len(preferred)<=1
        selected=preferred[0] if preferred else rows[-1]
        defaults.append((pid,*selected,len(rows),"first_flagged_match" if preferred else "last_match_fallback_candidate"))
    assert len(defaults)==52 and sum(x[3] for x in defaults)==24
    # Direct static inventory linkage via FgMainParam +20. Validate the actual item row and retain kind hash.
    with sqlite3.connect(src) as old:
        seeds=old.execute("SELECT seed_plant_id,kind,label,canonical_gene_byte,primary_id FROM flower_seed_genotype ORDER BY seed_plant_id").fetchall()
        links=[]
        for pid,k,label,g,primary in seeds:
            plant=plants[pid];iid=u(plant,mc,"6AC5A6DF");assert iid!=65534 and iid in items
            row=items[iid];links.append((iid,pid,k,label,g,primary,s(row,ic,"B8CC232C"),s(row,ic,"48EF0398"),u(row,ic,"5270EB75"),sha(row)))
        assert len(links)==24 and len({r[0] for r in links})==24
        dest=out/"flower_instance_v24.sqlite3"
        with sqlite3.connect(dest) as db:old.backup(db)
    with sqlite3.connect(dest) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE seed_inventory_link(item_id INTEGER PRIMARY KEY,seed_plant_id INTEGER UNIQUE REFERENCES flower_seed_genotype(seed_plant_id),kind TEXT,plant_label TEXT,gene_byte INTEGER,primary_id INTEGER,item_name TEXT,res_name TEXT,item_kind_hash INTEGER,item_row_sha256 TEXT); CREATE TABLE flower_default_gene_candidate(primary_id INTEGER PRIMARY KEY REFERENCES flower_stage(plant_id),heredity_row INTEGER,gene_byte INTEGER,flag_raw INTEGER,matching_rows INTEGER,selection_rule TEXT);")
        db.executemany("INSERT INTO seed_inventory_link VALUES(?,?,?,?,?,?,?,?,?,?)",links)
        db.executemany("INSERT INTO flower_default_gene_candidate VALUES(?,?,?,?,?,?)",defaults)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    gold={hex(a):win(a-64,a+100) for a in (0x012188C4,0x01218C5C,0x0124C16C,0x0124F52C)}
    calltargets={x-BASE for x in (0x01241050,0x012418E0,0x0124C150)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in calltargets:calls[va(t)].append(va(p))
    for k,v in gold.items():print("GOLD_CONTEXT",k,json.dumps([r["va"]+" "+r["instruction"] for r in v]))
    init=win(0x0124C150,0x0124C210)
    print("GENE_INIT",json.dumps([r["va"]+" "+r["instruction"] for r in init]))
    dump(out/"flower_v24_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"gold_candidate_contexts":gold,"default_gene_initializer":init,"direct_callers":dict(calls),"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.4","seed_inventory_links":[{"item_id":r[0],"plant_id":r[1],"item_name":r[6],"resource_name":r[7],"kind_hash":f"{r[8]:08X}","gene_byte":r[4]} for r in links],"inventory_link_count":len(links),"inventory_kind_hash_counts":dict(Counter(f"{r[8]:08X}" for r in links)),"default_candidates":len(defaults),"flagged_default_candidates":sum(x[3] for x in defaults),"last_match_fallback_candidates":sum(not x[3] for x in defaults),"gold_initializer_exclusions":[60284,60285,60286],"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"watering_verified":False,"gold_generation_verified":False,"runtime_verified":False,"persistent_record_verified":False,"tool_durability_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
