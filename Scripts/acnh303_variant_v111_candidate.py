#!/usr/bin/env python3
"""ADB-130/132/133: static color index proof, read-only catalog views and XREF leads."""
import argparse, collections, hashlib, json, sqlite3, struct
from pathlib import Path
from acnh303_r100_nso_decode import decode
from acnh303_item_capability_xrefs import BASE
from acnh303_round11_elf_xref import adrp_target, adr_target, add_imm, ldr_uimm
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def xrefs(root,proof):
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    assert hashlib.sha256(elf).hexdigest()==proof["elf_sha256"]
    targets={}
    for lang,rows in proof["label_table_candidates"].items():
        assert len(rows)==1 and rows[0]["matches_bcsv_row_order"] and not rows[0]["matches_bcsv_id_order"]
        targets[int(rows[0]["table_va"],16)-BASE]=lang+"_labels"
    for va,r in proof["fallback_globals"].items():
        targets[int(va,16)-BASE]="fallback_slot_"+va
        if r["target_va"]:targets[int(r["target_va"],16)-BASE]="fallback_object_"+va
    for slot,r in rel.items():
        if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in targets:
            targets.setdefault(slot,"reloc_alias_"+targets[r["addend"]])
    pages={a&~4095 for a in targets}
    start,code=mapped[0]
    dis=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def window(pc):
        lo=max(start,pc-24);hi=min(start+len(code),pc+48)
        return [{"va":hex(i.address+BASE),"mnemonic":i.mnemonic,"operands":i.op_str,"bytes":bytes(i.bytes).hex()} for i in dis.disasm(code[lo-start:hi-start],lo)]
    hits=[]
    def emit(pc,site,a,form):
        hits.append(dict(adr_va=hex(pc+BASE),site_va=hex(site+BASE),target_va=hex(a+BASE),
            target_kind=targets[a],form=form,instructions=window(site)))
    for i,(word,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+i*4
        a=adr_target(word,pc)
        if a in targets:emit(pc,pc,a,"ADR")
        page=adrp_target(word,pc)
        if page not in pages:continue
        for j in range(1,7):
            at=(i+j)*4
            if at+4>len(code):break
            w=struct.unpack_from("<I",code,at)[0]
            for kind,op in (("ADRP_ADD",add_imm(w)),("ADRP_LDR",ldr_uimm(w))):
                if op and op["rn"]==(word&31) and page+op["imm"] in targets:
                    emit(pc,pc+j*4,page+op["imm"],kind)
    callers={fn:[dict(site_va=s,instructions=window(int(s,16)-BASE)) for s in sites]
        for fn,sites in proof["direct_branch_sites"].items()}
    return {"references":hits,"direct_branch_windows":callers,"runtime_verified":False,
        "limits":"bounded address formation candidates; reaching definitions and BSS writers unproven"}

def run(root,src,out):
    m=json.loads((src/"manifest.json").read_text("utf-8"))
    p=src/"item_variant_v11_candidate.sqlite3"
    assert sha(p)==m["sqlite_sha256"]
    proof=m["native_color_probe"]
    report=xrefs(root,proof)
    out.mkdir(parents=True,exist_ok=False)
    target=out/"item_variant_v111_candidate.sqlite3"
    with sqlite3.connect(p) as old,sqlite3.connect(target) as db:
        old.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE native_color_index_static(native_index INTEGER PRIMARY KEY REFERENCES item_color_source(source_index),english_table_va TEXT NOT NULL,japanese_table_va TEXT NOT NULL);
        CREATE VIEW selector_raw_color_candidate AS
          SELECT p.item_id,p.remake_id,c.selector,c.selector_index,c.channel_a AS native_index_a,c.channel_b AS native_index_b,
            a.color_id AS color_id_a,a.english AS color_a,b.color_id AS color_id_b,b.english AS color_b,
            c.source_row_sha256
          FROM variant_parent p JOIN remake_selector_channels c USING(remake_id)
          JOIN native_color_index_static na ON na.native_index=c.channel_a
          JOIN native_color_index_static nb ON nb.native_index=c.channel_b
          JOIN item_color_source a ON a.source_index=na.native_index
          JOIN item_color_source b ON b.source_index=nb.native_index
          WHERE p.ordinary_candidate=1 AND c.within_count=1;
        CREATE VIEW selector_locale_candidate AS
          SELECT n.item_id,n.selector,n.selector_index,t.locale,t.member,t.label,t.text_raw,
            CASE WHEN instr(t.text_raw,char(14))>0 OR instr(t.text_raw,char(15))>0 THEN NULL ELSE t.text_raw END AS plain_candidate,
            CASE WHEN instr(t.text_raw,char(14))>0 OR instr(t.text_raw,char(15))>0 THEN 'control_tag_review' ELSE 'raw_no_inline_tag' END AS text_status
          FROM variant_selector_name_candidate n JOIN variant_selector_name_resolution r
          ON r.item_id=n.item_id AND r.selector=n.selector AND r.selector_index=n.selector_index
          JOIN locale_text_source t ON t.member=n.member AND t.label=n.label
          WHERE r.status='unique_candidate';
        CREATE VIEW ordinary_catalog_candidate AS
          SELECT v.*,p.remake_id,p.internal_name,p.model_name,
            b.color_a AS body_raw_color_a,b.color_b AS body_raw_color_b,
            f.color_a AS fabric_raw_color_a,f.color_b AS fabric_raw_color_b
          FROM variant_candidate v JOIN variant_parent p USING(item_id)
          LEFT JOIN selector_raw_color_candidate b ON b.item_id=v.item_id AND b.selector='body' AND b.selector_index=v.body_index
          LEFT JOIN selector_raw_color_candidate f ON f.item_id=v.item_id AND f.selector='fabric' AND f.selector_index=v.fabric_index;
        CREATE VIEW common_pattern_catalog_candidate AS
          SELECT v.*,p.internal_name,p.remake_id,s.category_id,s.category_name,s.resource_name,s.model_path,
            a.english AS pattern_color_a,b.english AS pattern_color_b
          FROM common_pattern_variant_candidate v JOIN variant_parent p USING(item_id)
          JOIN common_pattern_source s USING(pattern_id)
          JOIN item_color_source a ON a.source_index=s.color_a_source_index
          JOIN item_color_source b ON b.source_index=s.color_b_source_index;
        """)
        en=proof["label_table_candidates"]["english"][0];jp=proof["label_table_candidates"]["japanese"][0]
        rows=db.execute("SELECT source_index,english,japanese FROM item_color_source ORDER BY source_index").fetchall()
        assert [(i,en["labels"][i],jp["labels"][i]) for i in range(15)]==rows
        db.executemany("INSERT INTO native_color_index_static VALUES (?,?,?)",[(i,en["table_va"],jp["table_va"]) for i in range(15)])
        def count(q):return db.execute(q).fetchone()[0]
        counts={"color_indices":count("SELECT count(*) FROM native_color_index_static"),
            "selector_raw_color_candidates":count("SELECT count(*) FROM selector_raw_color_candidate"),
            "selector_locale_candidates":count("SELECT count(*) FROM selector_locale_candidate"),
            "locale_control_tag_review":count("SELECT count(*) FROM selector_locale_candidate WHERE text_status='control_tag_review'"),
            "ordinary_catalog_candidates":count("SELECT count(*) FROM ordinary_catalog_candidate"),
            "common_pattern_catalog_candidates":count("SELECT count(*) FROM common_pattern_catalog_candidate")}
        assert counts["selector_raw_color_candidates"]==7857
        assert counts["selector_locale_candidates"]==7857*14
        assert counts["ordinary_catalog_candidates"]==13056
        assert counts["common_pattern_catalog_candidates"]==168300
        assert count("SELECT count(*) FROM ordinary_catalog_candidate WHERE sku_enabled!=0")==0
        assert count("SELECT count(*) FROM common_pattern_catalog_candidate WHERE sku_enabled!=0")==0
        baby=db.execute("SELECT selector,selector_index,native_index_a,native_index_b,color_a,color_b FROM selector_raw_color_candidate WHERE item_id=79 ORDER BY selector,selector_index").fetchall()
        assert len(baby)==15 and baby[0]==("body",0,8,12,"Beige","White")
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    (out/"native_color_xrefs.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    summary={"schema":"acnh-item-variant-core-v1.1.1-candidate","source_sqlite_sha256":m["sqlite_sha256"],
        "sqlite_sha256":sha(target),"counts":counts,"babybed_raw_color_candidates":baby,
        "reference_counts":dict(collections.Counter(x["target_kind"] for x in report["references"])),
        "direct_branch_counts":{k:len(v) for k,v in report["direct_branch_windows"].items()},
        "native_color_table_order_static_verified":True,"runtime_verified":False,"sku_enabled":0}
    (out/"manifest.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_VARIANT_V111",json.dumps(summary,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","src","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.src,a.out)
