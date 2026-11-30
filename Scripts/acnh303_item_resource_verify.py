#!/usr/bin/env python3
"""Independent export verifier and SQLite builder; original values stay opaque."""
import argparse,csv,gzip,hashlib,json,sqlite3,zlib
from collections import Counter
from pathlib import Path
NCA="e10617820db06889e1638499478da0de_NCA/1/Bcsv"
LOCALES="CNzh TWzh JPja KRko USen EUen USes EUes USfr EUfr EUde EUit EUnl EUru".split()
def read(p):
    with p.open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))
def crc(s):return zlib.crc32(s.encode())&0xffffffff
def main(root,out):
    d=root/"Research/ItemMetadataReadable"; dec=root/"UnPack/1/Bcsv"
    raw=(root/NCA/"ItemParam.bcsv").read_bytes()
    schema=json.loads((dec/"ItemParam.json").read_text())["columns"]
    records=read(out/"items_complete.csv"); items={int(r["item_id"]):r for r in records}
    assert len(records)==len(items)==11178
    assert len({r["base_kind"] for r in records})==186
    assert Counter(int(r["stack_raw_s16"]) for r in records)=={0:10808,3:4,5:2,10:183,30:26,50:36,99:1,-1:118}
    assert all(not r["stack_candidate"] for r in records if r["stack_raw_s16"]=="-1")
    sizes={int(r["label_crc32_hex"],16):r for r in read(d/"native_size_index.csv")}
    assert len(sizes)==28
    seen=set(); name_counts=Counter()
    dbpath=out/"item_resource_core.sqlite3"
    if dbpath.exists():raise FileExistsError(dbpath)
    with sqlite3.connect(dbpath) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE item(id INTEGER PRIMARY KEY, internal_name TEXT NOT NULL, base_kind TEXT NOT NULL,
            original_kind TEXT NOT NULL, size_label TEXT, width_tiles REAL, depth_or_height_tiles REAL,
            stack_raw_s16 INTEGER NOT NULL, stack_candidate INTEGER, record_json TEXT NOT NULL);
        CREATE TABLE item_locale(item_id INTEGER REFERENCES item(id),locale TEXT, name TEXT,status TEXT,source_member TEXT,source_label TEXT,PRIMARY KEY(item_id,locale));
        CREATE TABLE item_raw(item_id INTEGER PRIMARY KEY REFERENCES item(id),row_offset INTEGER,raw_bytes BLOB,field_hex_json TEXT NOT NULL);
        CREATE TABLE recipe(id INTEGER PRIMARY KEY,output_item_id INTEGER NOT NULL,output_item_known INTEGER NOT NULL,source_offset INTEGER NOT NULL);
        CREATE TABLE ingredient(recipe_id INTEGER REFERENCES recipe(id),slot INTEGER,material_id INTEGER NOT NULL,quantity INTEGER NOT NULL,material_item_known INTEGER NOT NULL,PRIMARY KEY(recipe_id,slot));
        CREATE INDEX item_kind ON item(base_kind);
        CREATE INDEX item_name ON item_locale(locale,name);
        CREATE INDEX recipe_output ON recipe(output_item_id);
        CREATE INDEX recipe_material ON ingredient(material_id);
        """)
        with gzip.open(out/"items_raw107_and_names.jsonl.gz","rt",encoding="utf8") as f:
            for line in f:
                o=json.loads(line);r=o["item"];i=r["item_id"];assert i in items and i not in seen
                seen.add(i);off=r["source_row_offset"];b=raw[off:off+548]
                assert len(b)==548 and b.hex()==o["raw_row_hex"] and hashlib.sha256(b).hexdigest()==r["source_row_sha256"]
                assert int.from_bytes(b[280:282],"little")==i and r["id_le_hex"]==b[280:282].hex().upper()
                assert len(o["raw_values"])==len(o["raw_field_hex"])==107
                for c in schema:assert o["raw_field_hex"][c["name"]]==b[c["offset"]:c["offset"]+c["width_hint"]].hex()
                sc=int.from_bytes(b[200:204],"little");s=sizes.get(sc)
                assert r["size_crc32_hex"]==f"0x{sc:08X}"
                if s:
                    assert r["size_label"]==s["label"] and r["width_tiles"]==float(s["width_tiles"]) and r["depth_or_height_tiles"]==float(s["depth_or_height_tiles"])
                else:assert r["size_label"] is None
                assert set(o["names"])==set(LOCALES)
                db.execute("INSERT INTO item VALUES(?,?,?,?,?,?,?,?,?,?)",(i,r["internal_name"],r["base_kind"],r["original_kind"],r["size_label"],r["width_tiles"],r["depth_or_height_tiles"],r["stack_raw_s16"],r["stack_candidate"],json.dumps(r,ensure_ascii=False)))
                for loc,n in o["names"].items():
                    assert r["name_"+loc]==n["name"]
                    name_counts["missing" if n["name"] is None else "present"]+=1
                    db.execute("INSERT INTO item_locale VALUES(?,?,?,?,?,?)",(i,loc,n["name"],n["status"],n["member"],n["label"]))
                db.execute("INSERT INTO item_raw VALUES(?,?,?,?)",(i,off,b,json.dumps(o["raw_field_hex"])))
        assert seen==set(items)
        recipes=read(d/"recipe_outputs.csv"); ingredients=read(d/"recipe_ingredients.csv")
        assert len(recipes)==924 and len(ingredients)==1809
        rawrecipe=(root/NCA/"RecipeCraftParam.bcsv").read_bytes()
        rschema={c["crc32"]:c for c in json.loads((dec/"RecipeCraftParam.json").read_text())["columns"]}
        def val(b,name):
            c=rschema[f"{crc(name+' u16'):08X}"]; assert c["width_hint"]==2
            return int.from_bytes(b[c["offset"]:c["offset"]+2],"little")
        byrecipe={}
        for r in recipes:
            rid=int(r["recipe_id"]);iid=int(r["output_item_id"]);off=int(r["source_offset"]);b=rawrecipe[off:off+140]
            assert val(b,"UniqueID")==rid and val(b,"Item")==iid and rid not in byrecipe
            byrecipe[rid]=b
            db.execute("INSERT INTO recipe VALUES(?,?,?,?)",(rid,iid,int(iid in items),off))
        seen_slots=set()
        for r in ingredients:
            rid=int(r["recipe_id"]);slot=int(r["slot"]);mid=int(r["material_item_id"]);q=int(r["quantity"])
            assert 1<=slot<=6 and q>0 and (rid,slot) not in seen_slots
            b=byrecipe[rid];assert val(b,"Material"+str(slot))==mid and val(b,"Amount"+str(slot))==q
            seen_slots.add((rid,slot))
            db.execute("INSERT INTO ingredient VALUES(?,?,?,?,?)",(rid,slot,mid,q,int(mid in items)))
        for rid,b in byrecipe.items():
            for slot in range(1,7):
                if (rid,slot) not in seen_slots:assert val(b,"Material"+str(slot))==65534 and val(b,"Amount"+str(slot))==0
        assert db.execute("SELECT COUNT(*) FROM item_locale").fetchone()[0]==156492
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        report={"item_count":len(seen),"name_slots":sum(name_counts.values()),"name_coverage":dict(name_counts),"recipe_count":len(recipes),"ingredient_count":len(ingredients),"unknown_recipe_outputs":db.execute("SELECT count(*) FROM recipe WHERE output_item_known=0").fetchone()[0],"unknown_ingredient_references":db.execute("SELECT count(*) FROM ingredient WHERE material_item_known=0").fetchone()[0],"size_matches":db.execute("SELECT count(*) FROM item WHERE size_label IS NOT NULL").fetchone()[0],"runtime_verified":False}
    (out/"verification.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root,a.out)
