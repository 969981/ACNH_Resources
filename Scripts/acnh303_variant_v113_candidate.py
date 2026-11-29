#!/usr/bin/env python3
"""V1.1.3: conservative MSBT display text and photo selector coverage.
Preserve raw text; only structurally validated group0/type0 ruby is stripped.
"""
import argparse, collections, hashlib, json, re, sqlite3
from pathlib import Path
from acnh303_item_capability_core import load_table, ID

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def decode_display(raw):
    # UTF-16 units rather than Python code points, so non-BMP text does not shift tag offsets.
    b=raw.encode("utf-16-le")
    units=[int.from_bytes(b[i:i+2],"little") for i in range(0,len(b),2)]
    i=0;out=[];tags=[]
    while i<len(units):
        c=units[i]
        if c==14:
            if i+4>len(units):return None,"truncated_tag",tags
            g,t,n=units[i+1:i+4]
            tag={"group":g,"type":t,"payload_bytes":n}
            tags.append(tag)
            end=i+4+n//2
            if n%2 or end>len(units):return None,"invalid_tag_length",tags
            if (g,t)!=(0,0):return None,"unknown_tag",tags
            payload=units[i+4:end]
            if len(payload)<2:return None,"invalid_ruby_header",tags
            base_bytes,ruby_bytes=payload[:2]
            if not base_bytes or not ruby_bytes or base_bytes%2 or ruby_bytes%2 or n!=4+ruby_bytes:return None,"invalid_ruby_lengths",tags
            end_base=end+base_bytes//2
            if end_base>len(units) or any(x<32 for x in units[end:end_base]):return None,"invalid_ruby_base",tags
            tag["base_bytes"]=base_bytes;tag["ruby_bytes"]=ruby_bytes
            i=end
            continue
        if c==15:return None,"unknown_end_tag",tags
        if c<32 and c not in (9,10,13):return None,"unexpected_control",tags
        if c==0xfffd:return None,"replacement_character",tags
        out.append(c);i+=1
    try:s=b"".join(x.to_bytes(2,"little") for x in out).decode("utf-16-le","strict")
    except UnicodeError:return None,"invalid_utf16",tags
    return s,"ruby_stripped_candidate" if tags else "plain_source",tags

def selftest():
    assert decode_display("\x0e\x00\x00\x08\x04\x04むじ無地ホワイト")[:2]==("無地ホワイト","ruby_stripped_candidate")
    assert decode_display("😀白色")[:2]==("😀白色","plain_source")
    assert decode_display("\x0e\x01\x00\x00")[0] is None
    assert decode_display("\x0e\x00\x00\x08\x04\x04むじ無")[0] is None
    assert decode_display("\x0f\x00")[0] is None

def run(root,src,out):
    selftest()
    m=read(src/"manifest.json")
    p=src/"item_variant_v112_candidate.sqlite3"
    assert m["schema"]=="acnh-item-variant-core-v1.1.2-candidate" and sha(p)==m["sqlite_sha256"]
    remakes,proof=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_FD9AF1E1":2})
    reverse={int(r[ID]):int(r["hash_FD9AF1E1"]) for r in remakes}
    out.mkdir(parents=True,exist_ok=False)
    dbpath=out/"item_variant_v113_candidate.sqlite3"
    with sqlite3.connect(p) as old,sqlite3.connect(dbpath) as db:
        old.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE locale_display_candidate(locale TEXT,member TEXT,label TEXT,display_text TEXT,status TEXT NOT NULL,tag_count INTEGER NOT NULL,tag_json TEXT NOT NULL,PRIMARY KEY(locale,member,label),FOREIGN KEY(locale,member,label) REFERENCES locale_text_source(locale,member,label));
        CREATE TABLE photo_selector_name_candidate(item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,member TEXT,label TEXT,basis TEXT,PRIMARY KEY(item_id,body_index,member,label));
        CREATE TABLE photo_selector_name_resolution(item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,candidate_count INTEGER,status TEXT,PRIMARY KEY(item_id,body_index));
        CREATE TABLE photo_png_selector_coverage(item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,png_count INTEGER,distinct_blob_count INTEGER,PRIMARY KEY(item_id,body_index));
        CREATE VIEW selector_display_candidate AS
          SELECT s.*,d.display_text,d.status AS display_status,d.tag_count
          FROM selector_locale_candidate s JOIN locale_display_candidate d USING(locale,member,label);
        CREATE VIEW photo_selector_display_candidate AS
          SELECT n.item_id,n.body_index,d.locale,n.member,n.label,d.display_text,d.status AS display_status
          FROM photo_selector_name_candidate n JOIN photo_selector_name_resolution r USING(item_id,body_index)
          JOIN locale_display_candidate d ON n.member=d.member AND n.label=d.label
          WHERE r.status='unique_candidate';
        """)
        display=[];status=collections.Counter();tags=collections.Counter()
        for loc,member,label,raw in db.execute("SELECT locale,member,label,text_raw FROM locale_text_source"):
            value,state,ts=decode_display(raw)
            display.append((loc,member,label,value,state,len(ts),json.dumps(ts,separators=(",",":"))))
            status[state]+=1
            for t in ts:tags[(loc,t["group"],t["type"])]+=1
        db.executemany("INSERT INTO locale_display_candidate VALUES (?,?,?,?,?,?,?)",display)
        assert len(display)==136920
        member="Remake/STR_Remake_BodyColor.msbt"
        keymap=collections.defaultdict(list)
        for label, in db.execute("SELECT label FROM locale_text_source WHERE locale='CNzh' AND member=?",(member,)):
            match=re.fullmatch(r"(.+)_(\d{5})_(\d+)",label)
            if match:keymap[int(match[2]),int(match[3])].append(label)
        names=[];res=[];coverage=[];photo_examples=[]
        for item,rid,bc in db.execute("SELECT item_id,remake_id,body_count FROM variant_parent WHERE kind_label='Bromide' ORDER BY item_id").fetchall():
            refs=db.execute("SELECT path,git_blob_sha1 FROM photo_item_asset_candidate WHERE item_id=? AND role='variant_png_candidate'",(item,)).fetchall()
            for b in range(bc):
                found=collections.defaultdict(set)
                for source,basis in ((item,"item_id_suffix"),(reverse[rid],"remake_reverse_item_id_suffix")):
                    for label in keymap[source,b]:found[label].add(basis)
                state="unique_candidate" if len(found)==1 else "ambiguous" if found else "missing"
                res.append((item,b,len(found),state))
                for label,basis in found.items():names.append((item,b,member,label,"+".join(sorted(basis))))
                matches=[(path,blob) for path,blob in refs if path.endswith("_Remake_"+str(b)+"_0.png")]
                coverage.append((item,b,len(matches),len({blob for _,blob in matches})))
            if len(photo_examples)<5:photo_examples.append({"item_id":item,"remake_id":rid,"reverse_item_id":reverse[rid]})
        db.executemany("INSERT INTO photo_selector_name_candidate VALUES (?,?,?,?,?)",names)
        db.executemany("INSERT INTO photo_selector_name_resolution VALUES (?,?,?,?)",res)
        db.executemany("INSERT INTO photo_png_selector_coverage VALUES (?,?,?,?)",coverage)
        assert len(res)==len(coverage)==3832
        baby=db.execute("SELECT display_text,display_status FROM selector_display_candidate WHERE item_id=79 AND selector='fabric' AND selector_index=0 AND locale='JPja'").fetchone()
        assert baby==("無地ホワイト","ruby_stripped_candidate"),baby
        stats={"locale_display_status":dict(status),"ordinary_display_status":dict(db.execute("SELECT display_status,count(*) FROM selector_display_candidate GROUP BY display_status")),
               "photo_name_resolution":dict(collections.Counter(x[3] for x in res)),
               "photo_name_links":len(names),"photo_localized_unique_names":db.execute("SELECT count(*) FROM photo_selector_display_candidate").fetchone()[0],
               "photo_png_slots_with_path":sum(x[2]>0 for x in coverage),"photo_png_slots_missing":sum(x[2]==0 for x in coverage),
               "photo_png_slots_multiple_distinct_blobs":sum(x[3]>1 for x in coverage),
               "photo_parents_complete_png_paths":db.execute("SELECT count(*) FROM (SELECT item_id FROM photo_png_selector_coverage GROUP BY item_id HAVING min(png_count)>0)").fetchone()[0]}
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM photo_variant_candidate WHERE sku_enabled!=0").fetchone()[0]==0
    report={"schema":"acnh-item-variant-core-v1.1.3-candidate","source_sqlite_sha256":m["sqlite_sha256"],"sqlite_sha256":sha(dbpath),
        "source_hashes":proof,"counts":stats,"tag_histogram":[{"locale":l,"group":g,"type":t,"count":n} for (l,g,t),n in sorted(tags.items())],
        "babybed_japanese_fabric0":baby,"photo_examples":photo_examples,"sku_enabled":0,"runtime_verified":False,
        "limits":["ruby stripping is a structural display candidate; unknown/malformed tags remain null","photo suffix joins and exact PNG paths are candidates only; no pixel validation","no wall-state thumbnail proof"]}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_VARIANT_V113",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","src","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.src,a.out)
