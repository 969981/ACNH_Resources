#!/usr/bin/env python3
"""V1.1.4: inspect unknown MSBT tag bytes, shared photo names, common category names.
No guessed grammar semantics or production SKU changes.
"""
import argparse, collections, hashlib, json, sqlite3, struct, re
from pathlib import Path
from acnh_formats import decompress, parse_sarc, parse_msbt
from acnh303_r75_original_message_npc_audit import ROM
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def extract_txt2(blob):
    order="little" if blob[8:10]==b"\xff\xfe" else "big"
    assert blob[12]==1
    at=32
    for _ in range(int.from_bytes(blob[14:16],order)):
        size=int.from_bytes(blob[at+4:at+8],order)
        section=blob[at+16:at+16+size]
        if blob[at:at+4]==b"TXT2":
            n=int.from_bytes(section[:4],order)
            offsets=[int.from_bytes(section[4+4*i:8+4*i],order) for i in range(n)]+[len(section)]
            assert offsets==sorted(offsets)
            return order,[section[a:b] for a,b in zip(offsets,offsets[1:])]
        at=(at+16+size+15)&~15
    raise ValueError("TXT2 missing")
def inspect_tags(data,order):
    assert len(data)%2==0
    u=[int.from_bytes(data[i:i+2],order) for i in range(0,len(data),2)]
    pos=0;tags=[];plain=[]
    while pos<len(u):
        x=u[pos]
        if x==0:
            assert not any(u[pos:]),"unexpected embedded NUL"
            break
        if x==14:
            assert pos+4<=len(u)
            g,t,n=u[pos+1:pos+4]
            end=pos+4+n//2
            assert n%2==0 and end<=len(u)
            tags.append({"group":g,"type":t,"byte_offset":pos*2,"payload_hex":data[(pos+4)*2:end*2].hex(),"payload_u16":u[pos+4:end]})
            pos=end;continue
        if x==15:raise ValueError("unhandled end tag")
        plain.append(x);pos+=1
    return tags,b"".join(x.to_bytes(2,order) for x in plain).decode("utf-16-"+("le" if order=="little" else "be"),"strict")
def run(root,src,out):
    m=read(src/"manifest.json");p=src/"item_variant_v113_candidate.sqlite3"
    assert m["schema"]=="acnh-item-variant-core-v1.1.3-candidate" and sha(p)==m["sqlite_sha256"]
    out.mkdir(parents=True,exist_ok=False);dbpath=out/"item_variant_v114_candidate.sqlite3"
    with sqlite3.connect(p) as old,sqlite3.connect(dbpath) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE locale_unknown_control_evidence(locale TEXT,member TEXT,label TEXT,text_index INTEGER,raw_txt2_hex TEXT,raw_txt2_sha256 TEXT,byte_order TEXT,tag_json TEXT,without_tags_diagnostic TEXT,archive_sha256 TEXT,member_sha256 TEXT,PRIMARY KEY(locale,member,label),FOREIGN KEY(locale,member,label) REFERENCES locale_text_source(locale,member,label));
        CREATE TABLE photo_shared_name_group(remake_id INTEGER,body_index INTEGER,member TEXT,label TEXT,parent_count INTEGER,PRIMARY KEY(remake_id,body_index,member,label));
        CREATE TABLE common_category_name_candidate(category_id INTEGER,locale TEXT,member TEXT,label TEXT,display_text TEXT,display_status TEXT,PRIMARY KEY(category_id,locale));
        CREATE VIEW photo_catalog_candidate AS
          SELECT v.*,p.internal_name,p.remake_id,f.model_path,f.git_blob_sha1 AS frame_blob_sha1,c.png_count,c.distinct_blob_count
          FROM photo_variant_candidate v JOIN variant_parent p USING(item_id)
          JOIN photo_frame_resource_candidate f USING(wall_state,body_index)
          JOIN photo_png_selector_coverage c USING(item_id,body_index);
        """)
        unknown=db.execute("""SELECT t.locale,t.member,t.label,t.text_index,t.text_raw
          FROM locale_text_source t JOIN locale_display_candidate d USING(locale,member,label)
          WHERE d.status='unknown_tag' ORDER BY t.locale,t.member,t.label""").fetchall()
        assert len(unknown)==128
        cache={};rows=[];payloads=collections.Counter();examples=[]
        for loc,member,label,idx,raw in unknown:
            if loc not in cache:
                archive=(root/ROM/("String_"+loc+".sarc.zs")).read_bytes()
                _,members=parse_sarc(decompress(archive,limit=30*1024*1024)[0])
                cache[loc]=(hashlib.sha256(archive).hexdigest(),{n:b for n,b in members if n.startswith("Remake/")})
            archive_sha,members=cache[loc];blob=members[member]
            order,strings=extract_txt2(blob);entry=strings[idx]
            assert entry.decode("utf-16-"+("le" if order=="little" else "be"),"replace").rstrip("\x00")==raw
            tags,plain=inspect_tags(entry,order)
            assert any((t["group"],t["type"])==(50,0) for t in tags),(loc,member,label,tags)
            rows.append((loc,member,label,idx,entry.hex(),hashlib.sha256(entry).hexdigest(),order,json.dumps(tags,separators=(",",":")),plain,archive_sha,hashlib.sha256(blob).hexdigest()))
            for t in tags:payloads[(loc,t["group"],t["type"],t["payload_hex"])]+=1
            if len(examples)<20:examples.append({"locale":loc,"member":member,"label":label,"payloads":[t["payload_hex"] for t in tags],"without_tags_diagnostic":plain})
        db.executemany("INSERT INTO locale_unknown_control_evidence VALUES (?,?,?,?,?,?,?,?,?,?,?)",rows)
        db.execute("""INSERT INTO photo_shared_name_group SELECT p.remake_id,n.body_index,n.member,n.label,count(DISTINCT n.item_id)
          FROM photo_selector_name_candidate n JOIN variant_parent p USING(item_id)
          GROUP BY p.remake_id,n.body_index,n.member,n.label""")
        groups=db.execute("SELECT remake_id,body_index,member,label,parent_count FROM photo_shared_name_group ORDER BY remake_id,body_index,label").fetchall()
        assert sum(r[4] for r in groups)==3832
        categories=db.execute("SELECT DISTINCT category_id FROM common_pattern_source ORDER BY category_id").fetchall()
        assert [x[0] for x in categories]==list(range(1,12))
        for cid, in categories:
            label="Cmn_%04d"%cid
            db.execute("""INSERT INTO common_category_name_candidate SELECT ?,locale,member,label,display_text,status
              FROM locale_display_candidate WHERE member='Remake/STR_Remake_CmnFabricCategory.msbt' AND label=?""",(cid,label))
        assert db.execute("SELECT count(*) FROM common_category_name_candidate").fetchone()[0]==154
        assert db.execute("SELECT count(*) FROM photo_catalog_candidate").fetchone()[0]==7664
        assert db.execute("SELECT count(*) FROM photo_catalog_candidate WHERE sku_enabled!=0").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM locale_unknown_control_evidence").fetchone()[0]==128
        assert db.execute("SELECT count(*) FROM locale_display_candidate WHERE status='unknown_tag' AND display_text IS NULL").fetchone()[0]==128
        stats={"unknown_text_rows":len(rows),"unknown_tag_payload_shapes":len({(g,t,p) for _,g,t,p in payloads}),
            "photo_shared_name_groups":len(groups),"photo_shared_name_parent_counts":dict(collections.Counter(r[4] for r in groups)),
            "photo_remake_ids":len({r[0] for r in groups}),"photo_render_candidates":7664,"common_category_locale_candidates":154}
        samples=db.execute("SELECT category_id,label,display_text FROM common_category_name_candidate WHERE locale='CNzh' ORDER BY category_id").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    report={"schema":"acnh-item-variant-core-v1.1.4-candidate","source_sqlite_sha256":m["sqlite_sha256"],"sqlite_sha256":sha(dbpath),"counts":stats,
        "payload_histogram":[{"locale":l,"group":g,"type":t,"payload_hex":p,"count":n} for (l,g,t,p),n in sorted(payloads.items())],
        "unknown_examples":examples,"photo_group_samples":groups[:20],"common_category_cn_samples":samples,"sku_enabled":0,"runtime_verified":False,
        "limits":["group50 tag semantics unresolved; diagnostic without tags never promoted to display_text","photo grouping by exact label and remake ID is static evidence","common category numeric suffix association is a candidate"]}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_VARIANT_V114",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("root","src","out"):a.add_argument("--"+n,type=Path,required=True)
    p=a.parse_args();run(p.root,p.src,p.out)
