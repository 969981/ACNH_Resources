#!/usr/bin/env python3
"""ADB-130/132/133: color domain, locale candidate joins, common pattern catalog.
Exact source joins only; candidate label suffix rules are not native call proof.
"""
import argparse, collections, hashlib, json, re, sqlite3, subprocess, struct, zlib
from pathlib import Path
from acnh303_item_capability_core import load_table, ID
from acnh303_r100_nso_decode import decode
from acnh303_item_capability_xrefs import BASE, branch_target

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def crc(s): return zlib.crc32(s.encode("utf-8")) & 0xffffffff
def read(p): return json.loads(p.read_text("utf-8"))
def native_probe(root,colors):
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    def ptr(slot):
        r=rel.get(slot,{})
        if r.get("symbol")==0 and r.get("type") in ("RELR",1027):
            return r.get("addend")
        return None
    result={}
    for name in ("english","japanese"):
        wanted={r[name] for r in colors}; locations={}
        for label in wanted:
            needle=label.encode("utf-8")+b"\0"
            for start,blob in mapped[1:]:
                off=-1
                while True:
                    off=blob.find(needle,off+1)
                    if off<0:break
                    locations[start+off]=label
        # Locate runs of 15 relocation-backed pointers with exactly the source label set.
        slots={slot:locations[r["addend"]] for slot,r in rel.items()
            if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in locations}
        tables=[]
        for slot in sorted(slots):
            labels=[slots.get(slot+i*8) for i in range(15)]
            if set(labels)!=wanted:continue
            tables.append(dict(table_va=hex(slot+BASE),labels=labels,
                matches_bcsv_row_order=labels==[r[name] for r in colors],
                matches_bcsv_id_order=labels==[r[name] for r in sorted(colors,key=lambda x:x["color_id"])]))
        result[name]=tables
    fallback={}
    for va in (0x04BC0028,0x04BC0030,0x04BC0300,0x04BC0308):
        target=ptr(va-BASE);row={"slot_va":hex(va),"target_va":hex(target+BASE) if target is not None else None}
        if target is not None:
            try:
                data=raw(target,16);row["header_hex"]=data.hex()
                row["raw_count_u32"]=struct.unpack_from("<I",data)[0]
                array=ptr(target+8)
                row["array_target_va"]=hex(array+BASE) if array is not None else None
                n=row["raw_count_u32"]
                if array is not None and 0<n<=20000:
                    vals=[v[0] for v in struct.iter_unpack("<H",raw(array,n*2))]
                    row["static_array_sha256"]=hashlib.sha256(raw(array,n*2)).hexdigest()
                    row["static_array_histogram"]=dict(collections.Counter(vals))
            except ValueError as e: row["unmapped"]=str(e)
        fallback[hex(va)]=row
    start,code=mapped[0];targets={0x01AE3210-BASE,0x01AE3BC0-BASE}
    callers={hex(t+BASE):[] for t in targets}
    for i,(word,) in enumerate(struct.iter_unpack("<I",code)):
        target=branch_target(word,start+4*i)
        if target in targets:callers[hex(target+BASE)].append(hex(start+4*i+BASE))
    return {"elf_sha256":hashlib.sha256(elf).hexdigest(),"label_table_candidates":result,
        "fallback_globals":fallback,"direct_branch_sites":callers,"runtime_order_verified":False}

def run(root,base,variant,locale,out):
    vm=read(variant/"manifest.json");lm=read(locale/"manifest.json")
    assert vm["schema"]=="acnh-item-variant-core-v1.0.1"
    assert sha(variant/"item_variant.sqlite3")==vm["sqlite_sha256"]
    assert sha(locale/"variant_locale_sources.sqlite3")==lm["sqlite_sha256"]
    assert lm["total"]==136920 and all(x["same_keys"] for x in lm["member_key_parity"].values())
    raw,proof=load_table(root,"ItemColor",15,72,{ID:2,"hash_87BF00E8":"text","hash_977ADFCE":"text"})
    colors=[dict(source_index=int(r["_row_index"]),color_id=int(r[ID]),english=r["hash_87BF00E8"],
        japanese=r["hash_977ADFCE"],english_crc32=crc(r["hash_87BF00E8"]),row_sha256=r["_row_sha256"]) for r in raw]
    assert {r["color_id"] for r in colors}==set(range(15))
    assert colors[14]["english"]=="None"
    bycrc={r["english_crc32"]:r for r in colors}
    assert len(bycrc)==15
    patterns,pproof=load_table(root,"ItemRemakeCommonPattern",220,120,{ID:2,"hash_90466AFD":4,
        "hash_A6B1A7FD":4,"hash_B7CCCD84":4,"hash_8FB1ED85":4,"hash_87BF00E8":"text","hash_5AEBBFB5":"text"})
    categories,cproof=load_table(root,"ItemRemakeCommonPatternCategory",12,44,{ID:2,"hash_87BF00E8":"text","hash_8FB1ED85":4})
    cat_by_crc={crc(r["hash_87BF00E8"]):r for r in categories}
    remakes,rproof=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_FD9AF1E1":2})
    reverse={int(r[ID]):int(r["hash_FD9AF1E1"]) for r in remakes}
    native=native_probe(root,colors)
    out.mkdir(parents=True,exist_ok=False)
    dbpath=out/"item_variant_v11_candidate.sqlite3"
    # Preserve previously accepted SQLite data byte-for-byte in source; use SQLite backup for the extension.
    with sqlite3.connect(variant/"item_variant.sqlite3") as src, sqlite3.connect(dbpath) as db:
        src.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE item_color_source(source_index INTEGER PRIMARY KEY,color_id INTEGER UNIQUE,english TEXT UNIQUE,japanese TEXT,english_crc32 INTEGER UNIQUE,row_sha256 TEXT);
        CREATE TABLE common_pattern_source(pattern_id INTEGER PRIMARY KEY,category_id INTEGER,category_name TEXT,resource_name TEXT UNIQUE,color_a_source_index INTEGER REFERENCES item_color_source(source_index),color_b_source_index INTEGER REFERENCES item_color_source(source_index),source_row_sha256 TEXT,model_path TEXT,model_blob_sha1 TEXT);
        CREATE TABLE locale_text_source(locale TEXT,member TEXT,label TEXT,text_index INTEGER,text_raw TEXT NOT NULL,PRIMARY KEY(locale,member,label));
        CREATE TABLE variant_selector_name_candidate(item_id INTEGER REFERENCES variant_parent(item_id),selector TEXT,selector_index INTEGER,member TEXT,label TEXT,match_basis TEXT,PRIMARY KEY(item_id,selector,selector_index,member,label));
        CREATE TABLE variant_selector_name_resolution(item_id INTEGER REFERENCES variant_parent(item_id),selector TEXT,selector_index INTEGER,candidate_count INTEGER,status TEXT,PRIMARY KEY(item_id,selector,selector_index));
        CREATE TABLE common_pattern_variant_candidate(item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,pattern_id INTEGER REFERENCES common_pattern_source(pattern_id),parameter_word_candidate INTEGER,sku_enabled INTEGER DEFAULT 0 CHECK(sku_enabled=0),PRIMARY KEY(item_id,body_index,pattern_id));
        """)
        db.executemany("INSERT INTO item_color_source VALUES (?,?,?,?,?,?)",[(r["source_index"],r["color_id"],r["english"],r["japanese"],r["english_crc32"],r["row_sha256"]) for r in colors])
        tree=subprocess.check_output(["git","-C",str(root),"ls-tree","-rz","HEAD","--","e10617820db06889e1638499478da0de_NCA/1/Model/"])
        models={}
        for entry in tree.split(b"\0"):
            if not entry:continue
            meta,path=entry.split(b"\t",1)
            models[path.decode("utf-8")]=meta.decode().split()[2]
        pattern_rows=[]
        for r in patterns:
            i=int(r[ID]);assert i==int(r["_row_index"])==int(r["hash_8FB1ED85"])
            cat=cat_by_crc[int(r["hash_90466AFD"])]
            a=bycrc[int(r["hash_A6B1A7FD"])];b=bycrc[int(r["hash_B7CCCD84"])]
            path="e10617820db06889e1638499478da0de_NCA/1/Model/"+r["hash_5AEBBFB5"]+".Nin_NX_NVN.zs"
            pattern_rows.append((i,int(cat[ID]),cat["hash_87BF00E8"],r["hash_5AEBBFB5"],
                a["source_index"],b["source_index"],r["_row_sha256"],path if path in models else None,models.get(path)))
        db.executemany("INSERT INTO common_pattern_source VALUES (?,?,?,?,?,?,?,?,?)",pattern_rows)
        db.execute("ATTACH DATABASE ? AS locale_db",(str((locale/"variant_locale_sources.sqlite3").resolve()),))
        db.execute("INSERT INTO locale_text_source SELECT locale,member,label,text_index,text_raw FROM locale_db.locale_text")
        # Per-language keys are equal; store association once, independently of translated text.
        lookup=collections.defaultdict(list)
        for member,label in db.execute("SELECT member,label FROM locale_text_source WHERE locale='CNzh'"):
            m=re.fullmatch(r"(.+)_(\d{5})_(\d+)",label)
            if m and member in ("Remake/STR_Remake_BodyColor.msbt","Remake/STR_Remake_FabricColor.msbt"):
                selector="body" if "BodyColor" in member else "fabric"
                lookup[selector,int(m[2]),int(m[3])].append((member,label))
        counts=collections.Counter();links=[];resolution=[];common=[];samples=[]
        parents=db.execute("SELECT item_id,remake_id,body_count,fabric_count,ability_index FROM variant_parent WHERE ordinary_candidate=1 ORDER BY item_id").fetchall()
        for item,rid,bc,fc,ability in parents:
            for selector,n in (("body",bc),("fabric",fc)):
                for i in range(n):
                    found={}
                    for source_id,basis in ((item,"item_id_suffix"),(reverse[rid],"remake_reverse_item_id_suffix")):
                        for member,label in lookup[selector,source_id,i]:
                            found.setdefault((member,label),[]).append(basis)
                    status="unique_candidate" if len(found)==1 else "ambiguous" if found else "missing"
                    counts[selector+"_"+status]+=1
                    resolution.append((item,selector,i,len(found),status))
                    for (member,label),basis in sorted(found.items()):
                        links.append((item,selector,i,member,label,"+".join(basis)))
                        if item==79:
                            names=dict(db.execute("SELECT locale,text_raw FROM locale_text_source WHERE member=? AND label=? AND locale IN ('CNzh','JPja','USen')",(member,label)))
                            samples.append(dict(item_id=item,selector=selector,index=i,label=label,text=names))
            if ability==2 and fc>0:
                for b in range(max(1,bc)):
                    for pattern in range(220):
                        common.append((item,b,pattern,b|8|(pattern<<5)))
        db.executemany("INSERT INTO variant_selector_name_candidate VALUES (?,?,?,?,?,?)",links)
        db.executemany("INSERT INTO variant_selector_name_resolution VALUES (?,?,?,?,?)",resolution)
        db.executemany("INSERT INTO common_pattern_variant_candidate(item_id,body_index,pattern_id,parameter_word_candidate) VALUES (?,?,?,?)",common)
        assert db.execute("SELECT count(*) FROM locale_text_source").fetchone()[0]==136920
        assert db.execute("SELECT count(*) FROM common_pattern_source").fetchone()[0]==220
        assert db.execute("SELECT count(*) FROM variant_candidate WHERE sku_enabled!=0").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM common_pattern_variant_candidate WHERE sku_enabled!=0").fetchone()[0]==0
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    report={"schema":"acnh-item-variant-core-v1.1-candidate","source_hashes":proof|pproof|cproof|rproof,
        "input_variant_sha256":vm["sqlite_sha256"],"input_locale_sha256":lm["sqlite_sha256"],"sqlite_sha256":sha(dbpath),
        "item_color_source_rows":len(colors),"common_pattern_count":len(pattern_rows),
        "common_pattern_model_paths_found":sum(x[8] is not None for x in pattern_rows),
        "common_pattern_variant_candidates":len(common),"common_pattern_parent_count":len({x[0] for x in common}),
        "selector_name_resolution":dict(counts),"selector_name_candidate_links":len(links),"babybed_samples":samples,
        "native_color_probe":native,"sku_enabled":0,"runtime_verified":False,"verified_variant_name_joins":0,
        "limits":["suffix candidate only; shared/common labels unresolved","ItemColor source row and ID distinct; runtime order unresolved","common pattern candidates are static, not proved selectable or rendered"]}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ADB_VARIANT_V11",json.dumps({k:v for k,v in report.items() if k!="source_hashes"},ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","base","variant","locale","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.base,a.variant,a.locale,a.out)
