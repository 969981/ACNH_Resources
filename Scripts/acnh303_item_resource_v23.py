#!/usr/bin/env python3
"""V2.3 seed genotype catalog, exceptional flower stage graph and native gold/water leads."""
import argparse,hashlib,json,sqlite3,struct,re
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text())
    src=locate(inputs,"flower_gene_lookup_v22.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.2"
    assert sha(src.read_bytes())==prev["database_sha256"]=="13c829728366074d531fd2872d7f658130d51053a28515ab3d9f3c3d8872bf03"
    f,fc,fr,_=table(root,"FgFlowerHeredity");m,mc,mr,_=table(root,"FgMainParam")
    assert sha(f)=="b5ca86e91bff7cd9f5716504774d0f6ea67d1c182954db4a54285c2718d166d7"
    assert sha(m)=="a3484de1d6432fb167988fd2f9a769b39c71d06553eca65e364ae12ec132702c"
    plants={u(r,mc,"54706054"):r for r in mr}
    with sqlite3.connect(src) as old:
        assert old.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        species={h:(i,k) for i,k,h in old.execute("SELECT native_index,kind,species_hash FROM species")}
        seeds=[];flags=Counter()
        for j,r in enumerate(fr):
            pid=u(r,fc,"6AA33BF0");alt=u(r,fc,"753336DD");flag=u(r,fc,"08D23365")
            flags[(flag,alt!=65534)]+=1
            if alt==65534:continue
            i,k=species[u(r,fc,"9B7AA0A0")]
            g=[u(r,fc,h) for h in ("C7208ADE","D5952530","6D294255","F0FE7AEC")]
            byte=sum([0,1,3][x]<<(2*n) for n,x in enumerate(g))
            assert u(plants[alt],mc,"F5A73337")==0
            assert old.execute("SELECT original_row,primary_id,secondary_id FROM gene_lookup WHERE native_index=? AND gene_byte=?",(i,byte)).fetchone()==(j,pid,alt)
            seeds.append((alt,i,k,s(plants[alt],mc,"87BF00E8"),byte,*g,pid,j,flag,sha(r)))
        assert flags=={(0,False):246,(1,True):24}
        assert len(seeds)==24 and len({x[0] for x in seeds})==24 and Counter(x[2] for x in seeds)=={k:3 for _,k in species.values()}
        assert {x[0] for x in seeds}=={x[0] for x in old.execute("SELECT plant_id FROM flower_stage WHERE stage=0")}-{60155}
        special=old.execute("SELECT plant_id,label,stage,next_id_raw,reset_id_raw FROM flower_stage WHERE kind IN ('PltFlwRoseGold','PltFlwLily') OR plant_id IN (60155,60153) ORDER BY plant_id").fetchall()
        dest=out/"flower_instance_v23.sqlite3"
        with sqlite3.connect(dest) as db:old.backup(db)
    with sqlite3.connect(dest) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE flower_seed_genotype(seed_plant_id INTEGER PRIMARY KEY REFERENCES flower_stage(plant_id),native_index INTEGER REFERENCES species(native_index),kind TEXT,label TEXT,canonical_gene_byte INTEGER,gene_a INTEGER,gene_b INTEGER,gene_c INTEGER,gene_d INTEGER,primary_id INTEGER REFERENCES flower_stage(plant_id),heredity_row INTEGER UNIQUE,flag_raw INTEGER,source_row_sha256 TEXT,FOREIGN KEY(native_index,canonical_gene_byte) REFERENCES gene_lookup(native_index,gene_byte));")
        db.executemany("INSERT INTO flower_seed_genotype VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",seeds)
        assert db.execute("SELECT count(*) FROM flower_seed_genotype").fetchone()[0]==24
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo);q=min(end,hi)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    # Exact immediate materialization of special IDs; not proof of plant type or water flag.
    ids={60284,60285,60286,60155,60153}
    candidates=defaultdict(list);calls=defaultdict(list);targets={x-BASE for x in (0x01240360,0x01240CD0,0x0124C030,0x0123DB50)}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
        if (w&0x7fe00000)==0x52800000:
            n=(w>>5)&65535
            if n in ids:candidates[str(n)].append({"site":va(p),"context":win(p-24,p+48)})
    # Exact original text strings for water/gold flower/seed; retain names only as leads.
    names=[]
    for a,b in mapped[1:]:
        for hit in re.finditer(rb"[A-Za-z_][A-Za-z0-9_]{0,100}\x00",b):
            n=hit.group()[:-1].decode("ascii");k=n.lower()
            if any(x in k for x in ("watering","watercount","watered","waterflower","flowerwater","goldrose","rosegold","flowerseed","seedflower")):
                names.append({"name":n,"va":va(a+hit.start())})
    child=win(0x012186D4-BASE,0x01218A00-BASE)
    initializer=win(0x01241780-BASE,0x01241970-BASE)
    dump(out/"flower_v23_native_evidence.json",{"code_sha256":sha(code),"special_id_materializations":dict(candidates),"named_water_seed_gold_leads":names,"direct_callers":dict(calls),"child_followup":child,"gene_initializer":initializer,"watering_verified":False,"gold_generation_verified":False,"persistent_record_verified":False})
    print("CHILD_FOLLOWUP",json.dumps([x["va"]+" "+x["instruction"] for x in child[:48]]))
    print("INITIALIZER",json.dumps([x["va"]+" "+x["instruction"] for x in initializer[-48:]]))
    report={"schema":"acnh-item-resource-v2.3","seed_rows":len(seeds),"seed_flag_distribution":{"zero_no_secondary":246,"one_with_secondary":24},"stage_zero_excluded":60155,"seed_genotypes":[{"seed_plant_id":x[0],"label":x[3],"gene_byte":x[4],"genes":list(x[5:9]),"primary_id":x[9]} for x in seeds],"special_stage_rows":special,"special_id_candidate_sites":{k:[x["site"] for x in v] for k,v in candidates.items()},"named_water_seed_gold_leads":names,"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"watering_verified":False,"gold_generation_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
