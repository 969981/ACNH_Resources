"""V1.8: original remake ability domain and static pattern/fence catalog.
Not an entitlement, texture availability, or live SKU authorization database.
"""
import argparse, collections, hashlib, json, sqlite3, shutil, zlib
from pathlib import Path
from acnh303_item_capability_core import load_table, ID, NAME, KIND
def read(p):return json.loads(p.read_text("utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def recover(focus):
    # Track constant bytes entering CRC32B, not the CRC alone.
    reg={}; mem={}
    for i in focus["parameter_chains"]["remake_capability"]:
        va=int(i["va"],16)
        if not 0x1aac850<=va<=0x1aaca80:continue
        op=i["mnemonic"];a=i["operands"].split(", ")
        if op=="mov" and a[0].startswith("w"):
            reg[a[0]]=b"" if a[1]=="#-1" else 0 if a[1]=="wzr" else int(a[1][1:],0) if a[1].startswith("#") else reg.get(a[1])
        elif op=="crc32b":
            reg[a[0]]=reg[a[1]]+bytes([reg[a[2]]&255])
        elif op=="mvn":reg[a[0]]=reg[a[1]]
        elif op in ("stur","str","stp"):
            mem[va]=[reg.get(k) for k in a[:2 if op=="stp" else 1]]
    en=[mem[0x1aac8c0][0]+b"ne",mem[0x1aaca6c][0],mem[0x1aaca80][0]]
    jp=[mem[0x1aac9a0][0]+bytes.fromhex("81aae38197"),mem[0x1aac9a0][0]+bytes.fromhex("839ee382a4e38387e382b6"),mem[0x1aaca30][0]]
    rows=[dict(native_index=i,english=e.decode(),japanese=j.decode(),english_crc32=crc(e.decode()),japanese_crc32=crc(j.decode())) for i,(e,j) in enumerate(zip(en,jp))]
    assert [x["english"] for x in rows]==["None","MyDesign","CommonAndMyDesign"]
    assert {x["english_crc32"] for x in rows}=={3751981041,3580584712,1950466997}
    # Require the field comparison, enum construction and final store in the same original window.
    inst={int(x["va"],16):x for x in focus["parameter_chains"]["remake_capability"]}
    for va,op,arg in [(0x1aac918,"mov","#0x7e05"),(0x1aac91c,"movk","#0x3591"),(0x1aacb88,"cmp","w24"),(0x1aacbc4,"ldr","w22"),(0x1aad090,"str","[x11, #4]"),(0x1aad0c0,"stp","w11, w8"),(0x1aad3a8,"strh","[x10, w8, sxtw #1]")]:
        assert inst[va]["mnemonic"]==op and arg in inst[va]["operands"],hex(va)
    return rows
def run(root,base,native,out):
    m=read(base/"manifest.json")
    assert m["schema"]=="acnh-item-capability-core-v1.7"
    for n,d in m["files"].items():assert sha(base/n)==d,n
    assert m["native_parameter_domain_proof"]["native_focus_sha256"]==sha(native/"adb_native_focus.json")
    focus=read(native/"adb_native_focus.json")
    modes=recover(focus);idx={x["english_crc32"]:x for x in modes}
    rr,rh=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_35917E05":4,"hash_C54EAAD9":4,"hash_FD9AF1E1":2})
    mode_rows=[dict(remake_id=int(x[ID]),ability_index=idx[int(x["hash_35917E05"])]["native_index"],
        source_crc32=int(x["hash_35917E05"]),source_row_sha256=x["_row_sha256"],runtime_verified=False) for x in rr]
    assert collections.Counter(x["ability_index"] for x in mode_rows)=={0:1026,1:122,2:158}
    cats,ch=load_table(root,"ItemRemakeCommonPatternCategory",12,44,{ID:2,"hash_87BF00E8":"text","hash_8FB1ED85":4})
    catrows=[dict(category_id=int(x[ID]),label=x["hash_87BF00E8"],label_crc32=crc(x["hash_87BF00E8"]),source_row_sha256=x["_row_sha256"]) for x in cats]
    ci={x["label_crc32"]:x for x in catrows}
    p,ph=load_table(root,"ItemRemakeCommonPattern",220,120,{ID:2,"hash_90466AFD":4,"hash_8FB1ED85":4,"hash_A6B1A7FD":4,"hash_B7CCCD84":4,"hash_5AEBBFB5":"text"})
    patterns=[dict(pattern_id=int(x[ID]),category_id=ci[int(x["hash_90466AFD"])]["category_id"],
        resource_name=x["hash_5AEBBFB5"],raw_index=int(x["hash_8FB1ED85"]),raw_color_a_crc=int(x["hash_A6B1A7FD"]),
        raw_color_b_crc=int(x["hash_B7CCCD84"]),source_row_sha256=x["_row_sha256"],runtime_verified=False) for x in p]
    assert len({x["resource_name"] for x in patterns})==220
    assert collections.Counter(x["category_id"] for x in patterns)=={i:20 for i in range(1,12)}
    f,fh=load_table(root,"FgRemakeFence",79,12,{ID:2,"hash_34E5BFBD":2,"hash_FD9AF1E1":2,"hash_C019A854":2})
    ir,ih=load_table(root,"ItemParam",11178,548,{ID:2,NAME:"text",KIND:"text","hash_CB5EB33F":2})
    items={int(x[ID]):x for x in ir};remakes={int(x[ID]):x for x in rr}
    fences=[]
    for x in f:
        item=int(x["hash_FD9AF1E1"]);v=int(x["hash_C019A854"])
        y=items.get(item);remake=int(y["hash_CB5EB33F"]) if y else None
        fences.append(dict(fence_row_id=int(x[ID]),base_item_id_candidate=item,variant_index=v,field_object_id=int(x["hash_34E5BFBD"]),
            matched_item=bool(y),item_name=y[NAME] if y else None,item_kind=y[KIND] if y else None,
            remake_id_candidate=remake,matched_remake=remake in remakes,source_row_sha256=x["_row_sha256"],runtime_verified=False))
    assert len({(x["base_item_id_candidate"],x["variant_index"]) for x in fences})==79
    # Raw field matching only; native map consumer still needs proof.
    report=dict(remake_ability_counts=dict(collections.Counter(x["ability_index"] for x in mode_rows)),
        common_pattern_count=len(patterns),common_pattern_categories=len(catrows),
        fence_row_count=len(fences),fence_base_candidates=len({x["base_item_id_candidate"] for x in fences}),
        fence_item_match_count=sum(x["matched_item"] for x in fences),fence_remake_match_count=sum(x["matched_remake"] for x in fences),
        fence_item_groups=[dict(item_id=k,variants=[x["variant_index"] for x in fences if x["base_item_id_candidate"]==k],
          name=items[k][NAME] if k in items else None) for k in sorted({x["base_item_id_candidate"] for x in fences})],
        runtime_verified=False)
    assert not out.exists();shutil.copytree(base,out)
    for n,obj in (("remake_ability_domain.json",modes),("remake_ability_rows.json",mode_rows),("common_pattern_categories.json",catrows),
        ("common_pattern_catalog.json",patterns),("fence_variant_candidates.json",fences),("remake_catalog_audit.json",report)):
        (out/n).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    with sqlite3.connect(out/"acnh_item_behavior.sqlite3") as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE remake_ability_domain(native_index INTEGER PRIMARY KEY,english TEXT UNIQUE,japanese TEXT,english_crc32 INTEGER UNIQUE,japanese_crc32 INTEGER UNIQUE);
        CREATE TABLE remake_ability(remake_id INTEGER PRIMARY KEY REFERENCES remake_selector_profile(remake_id),ability_index INTEGER NOT NULL REFERENCES remake_ability_domain(native_index),source_crc32 INTEGER NOT NULL,source_row_sha256 TEXT NOT NULL);
        CREATE TABLE common_pattern_category(category_id INTEGER PRIMARY KEY,label TEXT UNIQUE,label_crc32 INTEGER UNIQUE);
        CREATE TABLE common_pattern_catalog(pattern_id INTEGER PRIMARY KEY,category_id INTEGER NOT NULL REFERENCES common_pattern_category(category_id),resource_name TEXT UNIQUE,raw_index INTEGER,record_json TEXT);
        CREATE TABLE fence_variant_candidate(fence_row_id INTEGER PRIMARY KEY,base_item_id_candidate INTEGER,variant_index INTEGER,field_object_id INTEGER,record_json TEXT,UNIQUE(base_item_id_candidate,variant_index));
        """)
        db.executemany("INSERT INTO remake_ability_domain VALUES (?,?,?,?,?)",[(x["native_index"],x["english"],x["japanese"],x["english_crc32"],x["japanese_crc32"]) for x in modes])
        db.executemany("INSERT INTO remake_ability VALUES (?,?,?,?)",[(x["remake_id"],x["ability_index"],x["source_crc32"],x["source_row_sha256"]) for x in mode_rows])
        db.executemany("INSERT INTO common_pattern_category VALUES (?,?,?)",[(x["category_id"],x["label"],x["label_crc32"]) for x in catrows])
        db.executemany("INSERT INTO common_pattern_catalog VALUES (?,?,?,?,?)",[(x["pattern_id"],x["category_id"],x["resource_name"],x["raw_index"],json.dumps(x,ensure_ascii=False)) for x in patterns])
        db.executemany("INSERT INTO fence_variant_candidate VALUES (?,?,?,?,?)",[(x["fence_row_id"],x["base_item_id_candidate"],x["variant_index"],x["field_object_id"],json.dumps(x,ensure_ascii=False)) for x in fences])
        assert db.execute("SELECT count(*) FROM item_remake_reference JOIN remake_ability USING(remake_id)").fetchone()[0]==1785
        assert db.execute("SELECT count(*) FROM item_delivery_policy WHERE policy='enabled'").fetchone()[0]==0
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    m.update(schema="acnh-item-capability-core-v1.8",remake_catalog_audit=report,remake_ability_domain_count=3,remake_ability_row_count=1306,sku_runtime_verified=False)
    m["source_sha256"].update(rh|ch|ph|fh|ih)
    m["files"]={p.name:sha(p) for p in sorted(out.iterdir()) if p.name!="manifest.json"}
    (out/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ADB_V18",json.dumps({"report":report,"modes":modes,"sqlite":m["files"]["acnh_item_behavior.sqlite3"]},ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","base","native","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.base,a.native,a.out)
