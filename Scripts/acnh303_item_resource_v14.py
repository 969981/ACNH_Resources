#!/usr/bin/env python3
"""Unify authenticated historical evidence without promoting candidates to runtime facts."""
import argparse,hashlib,json,shutil,sqlite3,struct,re
from collections import defaultdict,Counter
from pathlib import Path
from acnh303_item_resource_v12 import table,field,dump
from acnh303_itemparam_field_recovery import BASE,DICT,crc,candidates
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm
from acnh303_item_record_codec import selftest
from acnh303_remake_codec import vectors
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

PINS={
 "FurniturePlacementCore.v1.sqlite3":"5bb749d9c7fc073d8faa498de9eefefa5c56fc8f7cf50c12193c321c490e9d27",
 "ItemHeightParameters.v1.sqlite3":"d34f3ff35a5332a750b94ed404ede2d34bd49bfb0120e21aa26ee782c9236427",
 "item_variant.sqlite3":"ef87330522fa03ee622cf8feb31d061c37a9238f9459358b129bd60f7025d6db",
 "acnh_item_behavior.sqlite3":"38d858eca93b4c400259dc12211f3a5a1ff3e37a87c138ee1f33a30d68c507a3"}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def locate(p,n):
    found=list(p.rglob(n));assert len(found)==1,(n,found)
    return found[0]
def integrate(root,inp,out):
    raw,cols,rows,_=table(root,"ItemParam")
    assert hashlib.sha256(raw).hexdigest()=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    original={int.from_bytes(field(b,cols,"54706054"),"little"):b for b in rows};assert len(original)==11178
    files={n:locate(inp,n) for n in PINS}
    for n,p in files.items():assert sha(p)==PINS[n],n
    base=locate(inp,"item_resource_core.sqlite3");native=locate(inp,"native_domain_evidence.sqlite3")
    outdb=out/"item_resource_unified.sqlite3";assert not outdb.exists();shutil.copyfile(base,outdb)
    origins={"base":sha(base),"native":sha(native),**PINS}
    counts={}
    with sqlite3.connect(outdb) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for i,b in db.execute("SELECT item_id,raw_bytes FROM item_raw"):assert original[i]==b
        assert db.execute("SELECT count(*) FROM item_raw").fetchone()[0]==len(original)
        def copy(alias,path,tables):
            db.execute("ATTACH DATABASE ? AS "+alias,(str(path),))
            assert db.execute("PRAGMA "+alias+".integrity_check").fetchone()[0]=="ok"
            for t,expected in tables.items():
                assert re.fullmatch("[a-z_]+",t)
                # Explicit provenance tables; preserve all source columns/values.
                # CTAS copies content, not constraints, so enforce key and orphan tests below.
                target="hist_"+t
                db.execute(f"CREATE TABLE {target} AS SELECT * FROM {alias}.{t}")
                n=db.execute(f"SELECT count(*) FROM {target}").fetchone()[0]
                assert expected is None or n==expected,(t,n,expected)
                counts[target]=n
            db.commit();db.execute("DETACH DATABASE "+alias)
        copy("g",files["FurniturePlacementCore.v1.sqlite3"],{"placement":11178})
        copy("h",files["ItemHeightParameters.v1.sqlite3"],{"item_height":11178})
        copy("v",files["item_variant.sqlite3"],{"variant_parent":1741,"variant_candidate":13056,"variant_resource":46838,"remake_selector_property":10448,"remake_fabric_property":10448,"remake_selector_channels":20896,"remake_property_domain":11,"remake_raw_fields":1306})
        copy("c",files["acnh_item_behavior.sqlite3"],{"item_identity":11178,"item_record_codec_profile":11178,"item_record_field_evidence":None,"native_parameter_type":6,"kind_parameter_type":189,"remake_selector_profile":1306,"item_remake_reference":1785,"remake_ability":1306,"remake_ability_domain":3,"common_pattern_catalog":220,"common_pattern_category":12,"fence_variant_candidate":79})
        copy("n",native,{"native_domain":351,"item_native_enum":22356})
        for t in ("placement","item_height","item_identity","item_record_codec_profile","variant_parent","item_remake_reference"):
            db.execute(f"CREATE UNIQUE INDEX hist_{t}_id ON hist_{t}(item_id)")
            assert db.execute(f"SELECT count(*) FROM hist_{t} x LEFT JOIN item i ON x.item_id=i.id WHERE i.id IS NULL").fetchone()[0]==0
        db.execute("CREATE UNIQUE INDEX hist_variant_key ON hist_variant_candidate(variant_key)")
        db.execute("CREATE UNIQUE INDEX hist_variant_combo ON hist_variant_candidate(item_id,body_index,fabric_index)")
        db.execute("CREATE INDEX hist_variant_resource_key ON hist_variant_resource(variant_key)")
        assert db.execute("SELECT count(*) FROM hist_variant_candidate c LEFT JOIN hist_variant_parent p USING(item_id) WHERE p.item_id IS NULL").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM hist_variant_resource r LEFT JOIN hist_variant_candidate c USING(variant_key) WHERE c.variant_key IS NULL").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM hist_variant_candidate WHERE sku_enabled!=0 OR runtime_verified!=0").fetchone()[0]==0
        # Independently tie historic source-row hashes to the same original record.
        for i,h in db.execute("SELECT item_id,source_row_sha256 FROM hist_item_identity"):assert hashlib.sha256(original[i]).hexdigest()==h
        for t in ("placement","item_height"):
            for i,r in db.execute(f"SELECT item_id,record_json FROM hist_{t}"):
                j=json.loads(r);assert j["item_id"]==i and j["itemparam_sha256"]==hashlib.sha256(original[i]).hexdigest(),(t,i)
        db.execute("CREATE TABLE evidence_source(name TEXT PRIMARY KEY,sha256 TEXT NOT NULL)")
        db.executemany("INSERT INTO evidence_source VALUES(?,?)",origins.items())
        db.execute("""CREATE VIEW item_resource_unified AS SELECT i.*,g.kind_enum,g.place_enum,g.size_enum,g.ordinary_profile AS placement_profile_candidate,h.extent AS native_extent_parameter,h.support_offset AS native_support_offset_parameter,c.model AS free_param_quantity_model,t.native_type_index,nt.english AS native_parameter_type,r.remake_id AS referenced_remake_id,v.body_count AS body_count_candidate,v.fabric_count AS fabric_count_candidate,0 AS runtime_verified
        FROM item_resource_readable i JOIN hist_placement g ON g.item_id=i.id JOIN hist_item_height h ON h.item_id=i.id
        JOIN hist_item_record_codec_profile c ON c.item_id=i.id JOIN hist_item_identity k ON k.item_id=i.id
        JOIN hist_kind_parameter_type t ON t.kind_label=k.base_kind JOIN hist_native_parameter_type nt ON nt.native_index=t.native_type_index
        LEFT JOIN hist_item_remake_reference r ON r.item_id=i.id LEFT JOIN hist_variant_parent v ON v.item_id=i.id""")
        assert db.execute("SELECT count(*) FROM item_resource_unified").fetchone()[0]==11178
        free=dict(db.execute("SELECT free_param_quantity_model,count(*) FROM item_resource_unified GROUP BY 1"))
        assert free=={"opaque":10808,"ordinary_count_low_byte_conditional":252,"denomination_id_lookup_only":118},free
        types=dict(db.execute("SELECT native_parameter_type,count(*) FROM item_resource_unified GROUP BY 1"))
        assert sum(types.values())==11178
        assert db.execute("SELECT count(*) FROM item_resource_unified WHERE runtime_verified!=0").fetchone()[0]==0
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    selftest();vs=vectors()
    for x in vs:
        if x["expected"] is not None:assert (x["expected"]&0xe007)==(x["word"]&0xe007)
    dump(out/"remake_codec_vectors.json",vs)
    return {"source_sha256":origins,"table_counts":counts,"item_rows":11178,"free_param_quantity_models":free,"native_parameter_types":types,"remake_codec_vectors":len(vs),"database_sha256":sha(outdb)}

def native_probe(root,inp,out):
    d=json.loads((root/DICT).read_text());unknown=[f for f in d["fields"] if not f["exact_name"]]
    assert len(unknown)==16
    prior=json.loads(locate(inp,"native_enum_pointer_candidates.json").read_text())
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~0xfff;start,code=mapped[0];end=start+len(code)
    ex=[s for s in es if s["flags"]&1]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def va(a):return f"0x{a+BASE:08X}"
    def window(p,left=16,right=80):
        lo=max(start,p-left);hi=min(end,p+right)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[lo-start:hi-start],lo)]
    domains=defaultdict(set);unknown_labels={}
    for x in prior:
        if not x["candidates"]:continue
        best=x["candidates"][0];a=int(best["table_va"],16)-BASE
        domains[a].add(x["field_hash"])
        if x["field_name"] is None:unknown_labels[x["field_hash"]]=[r["label"] for r in best["labels"]]
    alias=defaultdict(set)
    for p,r in rel.items():
        a=r.get("addend")
        if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and a in domains:alias[p].update(domains[a])
    addresses={**domains,**alias};pages={a&~4095 for a in addresses};refs=defaultdict(list)
    calls=defaultdict(list);callees={v-BASE for v in (0x01A900D0,0x01A63910,0x01A67DF8)}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4
        if w&0xfc000000==0x94000000:
            v=w&0x3ffffff;v-=0x4000000 if v&0x2000000 else 0;t=p+v*4
            if t in callees:calls[va(t)].append({"caller_va":va(p),"context":window(p)})
        a=adr_target(w,p)
        if a in addresses:
            for h in addresses[a]:refs[h].append({"site_va":va(p),"address_va":va(a),"form":"ADR","context":window(p)})
        pg=adrp_target(w,p)
        if pg not in pages:continue
        reg=w&31
        for step in range(1,7):
            pos=j*4+step*4
            if pos+4>len(code):break
            z=struct.unpack_from("<I",code,pos)[0];ad=add_imm(z)
            if ad and ad["rn"]==reg and pg+ad["imm"] in addresses:
                a=pg+ad["imm"]
                for h in addresses[a]:refs[h].append({"site_va":va(p),"consumer_va":va(p+4*step),"address_va":va(a),"form":"ADRP_ADD","context":window(p)})
            if ad and ad["rd"]==reg:break
    unknown_xrefs=defaultdict(list)
    for h,reg,a,b in candidates(code,{int(f["hash"],16) for f in unknown}):
        unknown_xrefs[f"{h:08X}"].append({"movz":va(start+a),"movk":va(start+b),"context":window(start+a)})
    # Only exact original strings that hash as field declarations may yield new name candidates.
    # Do not generate guessed field labels from semantic similarity.
    keyset={int(f["hash"],16) for f in unknown};name_hits=defaultdict(list)
    for s,data in mapped[1:]:
        for m in re.finditer(rb"[A-Za-z_][A-Za-z0-9_. ]{1,95}\x00",data):
            label=m.group()[:-1].decode("ascii")
            if crc(label) in keyset:name_hits[f"{crc(label):08X}"].append({"string":label,"va":va(s+m.start())})
    outj={"unknown_fields":[{**f,"pointer_candidate_labels":unknown_labels.get(f["hash"],[]),"hash_xrefs":unknown_xrefs[f["hash"]],"pointer_xrefs":refs[f["hash"]],"exact_string_hash_candidates":name_hits[f["hash"]]} for f in unknown],"pointer_xrefs":dict(refs),"callee_direct_callers":dict(calls),"callee_entry_windows":{va(p):window(p,0,256) for p in sorted(callees)},"new_binding_proven":0}
    dump(out/"native_enum_followup.json",outj)
    return {"unknown_field_count":len(unknown),"unknown_pointer_labels":unknown_labels,"unknown_fields_with_hash_xrefs":sum(bool(unknown_xrefs[f["hash"]]) for f in unknown),"unknown_field_name_string_hits":dict(name_hits),"fields_with_pointer_xrefs":sum(bool(x) for x in refs.values()),"pointer_xref_count":sum(map(len,refs.values())),"callee_direct_call_counts":{k:len(v) for k,v in calls.items()},"new_binding_proven":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for x in ("root","inputs","out"):p.add_argument("--"+x,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    report={"schema":"acnh-item-resource-v1.4","integration":integrate(a.root,a.inputs,a.out),"native":native_probe(a.root,a.inputs,a.out),"runtime_verified":False}
    dump(a.out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
