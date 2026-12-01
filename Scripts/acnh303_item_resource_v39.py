#!/usr/bin/env python3
"""V3.9 verified historical catalog + rebuilt V3.8 + offline typed facade."""
import argparse,hashlib,json,sqlite3
from pathlib import Path
from collections import Counter
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
from acnh303_item_resource_v38 import run as rebuild
from acnh303_item_instance_core import ItemInstanceCore,ItemRecord
from acnh303_item_record_codec import STACK_LIMITS
def sha(b):return hashlib.sha256(b).hexdigest()
def run(root,inputs,history,out):
    stage=out/"rebuild_v38";stage.mkdir()
    rebuild(root,inputs,stage)
    src=stage/"item_instance_v38.sqlite3"
    prior=locate(history,"item_resource_unified.sqlite3")
    assert sha(prior.read_bytes())=="800df6ef09b81e39dc9a65fe2d32d05fda6b22f17f6e457c691314b602284d5a"
    raw,ic,ir,_=table(root,"ItemParam")
    assert sha(raw)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    original={int.from_bytes(field(r,ic,"54706054"),"little"):r for r in ir}
    k,kc,kr,_=table(root,"ItemKind")
    limits={field(r,kc,"87BF00E8").split(b"\0",1)[0].decode():int.from_bytes(field(r,kc,"4C9BA961")[:2],"little",signed=True) for r in kr}
    assert len(limits)==189
    dest=out/"item_instance_core.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db,sqlite3.connect(prior) as h:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        assert h.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        db.executescript("CREATE TABLE instance_catalog(item_id INTEGER PRIMARY KEY REFERENCES item_outfit_native_link(item_id),quantity_model TEXT NOT NULL,stack_limit INTEGER,nominal_unit TEXT,nominal_amount INTEGER,native_parameter_type TEXT NOT NULL,counter_eligible INTEGER,effective_limit INTEGER,remake_id INTEGER,remake_count_a INTEGER,remake_count_b INTEGER,remake_ability INTEGER,source_row_sha256 TEXT NOT NULL,runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0),UNIQUE(nominal_unit,nominal_amount));")
        rows=[]
        for iid,model,j,kind,rs,typ,rid,ca,cb,ability in h.execute("""SELECT c.item_id,c.model,c.record_json,k.base_kind,k.source_row_sha256,nt.english,r.remake_id,p.selector_a_count,p.selector_b_count,a.ability_index FROM hist_item_record_codec_profile c JOIN hist_item_identity k USING(item_id) JOIN hist_kind_parameter_type t ON t.kind_label=k.base_kind JOIN hist_native_parameter_type nt ON nt.native_index=t.native_type_index LEFT JOIN hist_item_remake_reference r USING(item_id) LEFT JOIN hist_remake_selector_profile p USING(remake_id) LEFT JOIN hist_remake_ability a USING(remake_id)"""):
            assert sha(original[iid])==rs
            q=json.loads(j)
            ce,lim,rs2=db.execute("SELECT static_counter_eligible,effective_limit,source_row_sha256 FROM item_outfit_native_link WHERE item_id=?",(iid,)).fetchone()
            assert rs2==rs
            stack=limits[kind] if model=="ordinary_count_low_byte_conditional" else None
            rows.append((iid,model,stack,q["nominal_unit"],q["nominal_amount"],typ,ce,lim,rid,ca,cb,ability,rs,0))
        assert len(rows)==11178 and len({r[0] for r in rows})==11178
        assert dict(Counter(r[1] for r in rows))=={"opaque":10808,"ordinary_count_low_byte_conditional":252,"denomination_id_lookup_only":118}
        db.executemany("INSERT INTO instance_catalog VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",rows)
        core=ItemInstanceCore(db);counts=Counter()
        def reject(f):
            try:f()
            except ValueError:counts["negative_gate"]+=1
            else:raise AssertionError("missing gate rejection")
        for iid,model,stack,unit,amount,typ,eligible,lim,rid,ca,cb,ab,rs,_ in rows:
            rec=ItemRecord(iid,0xa5,0x5a,0xfc00aa00)
            assert core.inventory(rec.encode())==rec;counts["inventory_roundtrip"]+=1
            reject(lambda:core.quantity(rec));reject(lambda:core.counter(rec));reject(lambda:core.remake(rec))
            if model=="ordinary_count_low_byte_conditional" and stack in STACK_LIMITS:
                for q in range(1,stack+1):
                    x=core.with_quantity(rec,q,gate=True)
                    assert core.quantity(x,gate=True)==q and (x.free_param^rec.free_param)&0xffffff00==0;counts["quantity"]+=1
            else:reject(lambda:core.with_quantity(rec,1,gate=True))
            if eligible==1:
                for v in (0,1,999,1023):
                    x=core.with_counter(rec,v,gate=True)
                    assert core.counter(x,gate=True)==v and (x.free_param^rec.free_param)&0xfc00ffff==0;counts["counter"]+=1
                if lim>0:assert core.remaining(rec,gate=True)==lim
            else:reject(lambda:core.with_counter(rec,0,gate=True))
            if model=="denomination_id_lookup_only":
                assert core.denomination(unit,amount)==iid;counts["denomination"]+=1
            if typ in ("Ftr","Tool","Smartphone","SettingLadder") and cb is not None and 1<=cb<=8 and ab in (0,1,2):
                for v in range(cb):
                    x=core.with_remake(rec,0,v,gate=True)
                    assert core.remake(x,gate=True)[1:3]==(0,v) and (x.free_param^rec.free_param)&0xffffe007==0;counts["remake"]+=1
            reject(lambda:core.flower(rec.encode()))
        for iid, in db.execute("SELECT plant_id FROM flower_stage"):
            rec=ItemRecord(iid,0xa5,0x5a,0xfedcba98)
            z=core.with_flower_genes(rec.encode(),(2,2,2,0),field_gate=True)
            assert z[:4]==rec.encode()[:4] and z[5:]==rec.encode()[5:] and z[4]==63;counts["field_gene"]+=1
            reject(lambda:core.flower(rec.encode()))
        assert counts["field_gene"]==184 and counts["denomination"]==118
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    report={"schema":"acnh-item-instance-core-v1.0","catalog_rows":len(rows),"tests":dict(counts),"quantity_candidates":252,"denomination_rows":118,"remake_reference_rows":sum(r[8] is not None for r in rows),"counter_eligible_rows":sum(r[6]==1 for r in rows),"source_v14_sha256":sha(prior.read_bytes()),"source_v38_sha256":sha(src.read_bytes()),"database_sha256":sha(dest.read_bytes()),"runtime_verified":False,"studio_integrated":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","history","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.history,a.out)
