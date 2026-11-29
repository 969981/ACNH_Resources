"""ItemVariantCore V1.0: native ordinary-body/fabric candidate catalog.
Exact committed resource names/blob IDs; no live writes, SKU authorization or pixel proof.
"""
import argparse, collections, hashlib, json, sqlite3, subprocess, re
from pathlib import Path
from acnh303_item_capability_core import load_table, ID, NAME
def read(p):return json.loads(p.read_text("utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(root,base,native,out):
    m=read(base/"manifest.json")
    assert m["schema"]=="acnh-item-capability-core-v1.8"
    for n,d in m["files"].items():assert sha(base/n)==d,n
    focus=read(native/"adb_native_focus.json")
    assert m["native_parameter_domain_proof"]["native_focus_sha256"]==sha(native/"adb_native_focus.json")
    labels=focus["parameter_labels"]
    en,jp=(labels[k]["rows"] for k in ("remake_property_en","remake_property_jp"))
    assert len(en)==len(jp)==11 and all(x["index"]==i for rows in (en,jp) for i,x in enumerate(rows))
    assert len({x["crc32"] for x in en})==len({x["crc32"] for x in jp})==11
    domain=[dict(index=i,english=e["label"],japanese=j["label"],english_crc32=e["crc32"],japanese_crc32=j["crc32"]) for i,(e,j) in enumerate(zip(en,jp))]
    index={x["english_crc32"]:x["index"] for x in domain}
    fields=["924C8D08","8331E771","3ACA3C99","A1CB3383","1830E86B","094D8212","B0B659FA"]
    fabric_fields=["9938D8A6","20C3034E","31BE6937","8845B2DF","1344BDC5","AABF662D","BBC20C54","0239D7BC"]
    # Additional contiguous columns retained as raw data, not named color IDs.
    raw_a=["1B98FDF8","A3249A9D","F45A96C6","4CE6F1A3","1F6D2DC5","A7D14AA0","F0AF46FB","4813219E","12735D82","AACF3AE7","FDB136BC","450D51D9","16868DBF","AE3AEADA","F944E681","41F881E4"]
    raw_b=["545F8769","ECE3E00C","BB9DEC57","03218B32","50AA5754","E8163031","BF683C6A","07D45B0F","5DB42713","E5084076","B2764C2D","0ACA2B48","5941F72E","E1FD904B","B6839C10","0E3FFB75"]
    from acnh303_variant_source_audit import verify_selector_fields
    selector_proof=verify_selector_fields(root,raw_a,raw_b)
    rr,rh=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_C54EAAD9":4,**{"hash_"+f:4 for f in fields+fabric_fields},**{"hash_"+f:1 for f in raw_a+raw_b}})
    profiles={x["remake_id"]:x for x in read(base/"remake_selector_profiles.json")}
    props=[]
    rawfields=[]
    channel_rows=[]
    fabric_props=[]
    fabric_prop_map={}
    prop_map={}
    for x in rr:
        rid=int(x[ID]);n=profiles[rid]["selector_a_count"]
        values=[index[int(x["hash_C54EAAD9"])]]+[int(x["hash_"+f]) for f in fields]
        assert all(0<=v<11 for v in values)
        for i,v in enumerate(values):
            props.append((rid,i,v,int(i<n),x["_row_sha256"]))
            prop_map[rid,i]=v
        for i,field in enumerate(fabric_fields):
            v=int(x["hash_"+field]);assert 0<=v<11
            fabric_props.append((rid,i,v,int(i<profiles[rid]["selector_b_count"]),x["_row_sha256"]))
            fabric_prop_map[rid,i]=v
        # 01AE3210 / 01AE3BC0 select adjacent raw u8 fields by body/fabric index.
        for channel,field_list,count in (("body",raw_a,n),("fabric",raw_b,profiles[rid]["selector_b_count"])):
            for i in range(8):
                a,b=(int(x["hash_"+z]) for z in field_list[2*i:2*i+2])
                assert 0<=a<15 and 0<=b<15
                channel_rows.append((rid,channel,i,a,b,int(i<count),x["_row_sha256"]))
        rawfields.append((rid,json.dumps({f:int(x["hash_"+f]) for f in raw_a+raw_b},separators=(",",":")),x["_row_sha256"]))
    assert len(props)==len(fabric_props)==1306*8
    assert len(channel_rows)==1306*16
    ir,ih=load_table(root,"ItemParam",11178,548,{ID:2,NAME:"text","hash_48EF0398":"text","hash_CB5EB33F":2})
    items={int(x[ID]):x for x in ir}
    with sqlite3.connect(base/"acnh_item_behavior.sqlite3") as db:
        parents=db.execute("""SELECT i.item_id,i.internal_name,i.base_kind,r.remake_id,p.selector_a_count,p.selector_b_count,a.ability_index
        FROM item_identity i JOIN item_remake_reference r USING(item_id)
        JOIN remake_selector_profile p USING(remake_id) JOIN remake_ability a USING(remake_id)
        JOIN kind_parameter_type k ON k.kind_label=i.base_kind WHERE k.native_type_index=1 ORDER BY i.item_id""").fetchall()
    # Source tree identities without downloading large binary assets.
    prefix="e10617820db06889e1638499478da0de_NCA/1/Model/"
    tree=subprocess.check_output(["git","-C",str(root),"ls-tree","-rz","HEAD","--",prefix,"assets/images/"])
    paths={}
    for row in tree.split(b"\0"):
        if not row:continue
        meta,p=row.split(b"\t",1);_,kind,blob=meta.decode().split()
        if kind=="blob":paths[p.decode("utf-8")]=blob
    assert len(paths)>10000
    pngdirs=["assets/images/items-rom/","assets/images/items/","assets/images/completion-original-layout/"]
    ext=".Nin_NX_NVN.zs"
    def lookup(path):return paths.get(path)
    candidates=[];sources=[];parentrows=[];stats=collections.Counter();missing=[];excluded=collections.Counter()
    for item,label,kind,rid,bc,fc,ability in parents:
        model=items[item]["hash_48EF0398"]
        # Photo-specific stem selection depends on instance flags.
        eligible=kind!="Bromide" and bool(model) and (bc>0 or fc>0)
        parentrows.append((item,label,model,kind,rid,bc,fc,ability,int(eligible)))
        stats["parent_count"]+=1
        if not eligible:
            stats["excluded_parent_count"]+=1;excluded["photo_special" if kind=="Bromide" else "empty_model" if not model else "zero_selectors"]+=1;continue
        for b in range(max(1,bc)):
            for f in range(max(1,fc)):
                key=f"{item}:{b}:{f}"
                stems=sorted({x for x in (label,model) if x})
                ls=[];ps=[]
                for stem in stems:
                    # Exact expected ordinary icon naming; distinct label/model kept as candidates.
                    n=f"{stem}_Remake_{b}_{f}"
                    lp=prefix+"Layout_FtrIcon_"+n+ext
                    if lookup(lp):ls.append(lp)
                    for d in pngdirs:
                        pp=d+n+".png"
                        if lookup(pp):ps.append(pp)
                body=prefix+model+"ReBody"+str(b)+ext if bc else None
                fabric=prefix+model+"ReFabric"+str(f)+ext if fc else None
                for role,files in (("layout",ls),("png",ps),("body",[body] if body and lookup(body) else []),("fabric",[fabric] if fabric and lookup(fabric) else [])):
                    for p in sorted(set(files)):sources.append((key,role,p,paths[p]))
                candidates.append((key,item,b,f,b|(f<<5),(fabric_prop_map[rid,f] if fc else 0) or (prop_map[rid,b] if bc else 0) or None,
                    len(set(ls)),len(set(ps)),int(bool(body and lookup(body))),int(bool(fabric and lookup(fabric)))))
                stats["candidate_count"]+=1
                stats["layout_candidate_count"]+=bool(ls)
                stats["png_candidate_count"]+=bool(ps)
                stats["multiple_layout_candidates"]+=len(set(ls))>1
                stats["missing_layout_and_png"]+=not(ls or ps)
                if not(ls or ps):missing.append(dict(item_id=item,internal_name=label,model_name=model,body_index=b,fabric_index=f,expected_icon_names=[f"{stem}_Remake_{b}_{f}.png" for stem in stems]))
    assert candidates and stats["layout_candidate_count"]>0
    baby=[x for x in candidates if x[1]==79]
    assert len(baby)==56 and all(x[6]>0 for x in baby)
    out.mkdir(parents=True,exist_ok=False)
    with sqlite3.connect(out/"item_variant.sqlite3") as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE remake_property_domain(native_index INTEGER PRIMARY KEY,english TEXT UNIQUE,japanese TEXT,english_crc32 INTEGER UNIQUE,japanese_crc32 INTEGER UNIQUE);
        CREATE TABLE remake_selector_property(remake_id INTEGER,body_index INTEGER,property_index INTEGER REFERENCES remake_property_domain(native_index),within_body_count INTEGER,source_row_sha256 TEXT,PRIMARY KEY(remake_id,body_index));
        CREATE TABLE remake_fabric_property(remake_id INTEGER,fabric_index INTEGER,property_index INTEGER REFERENCES remake_property_domain(native_index),within_fabric_count INTEGER,source_row_sha256 TEXT,PRIMARY KEY(remake_id,fabric_index));
        CREATE TABLE remake_selector_channels(remake_id INTEGER,selector TEXT,selector_index INTEGER,channel_a INTEGER,channel_b INTEGER,within_count INTEGER,source_row_sha256 TEXT,PRIMARY KEY(remake_id,selector,selector_index));
        CREATE TABLE remake_raw_fields(remake_id INTEGER PRIMARY KEY,raw_json TEXT,source_row_sha256 TEXT);
        CREATE TABLE variant_parent(item_id INTEGER PRIMARY KEY,internal_name TEXT,model_name TEXT,kind_label TEXT,remake_id INTEGER,body_count INTEGER,fabric_count INTEGER,ability_index INTEGER,ordinary_candidate INTEGER);
        CREATE TABLE variant_candidate(variant_key TEXT PRIMARY KEY,item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,fabric_index INTEGER,parameter_word_candidate INTEGER,property_index INTEGER REFERENCES remake_property_domain(native_index),layout_count INTEGER,png_count INTEGER,body_resource_exists INTEGER,fabric_resource_exists INTEGER, runtime_verified INTEGER DEFAULT 0 CHECK(runtime_verified=0), sku_enabled INTEGER DEFAULT 0 CHECK(sku_enabled=0), UNIQUE(item_id,body_index,fabric_index));
        CREATE TABLE variant_resource(variant_key TEXT REFERENCES variant_candidate(variant_key),role TEXT,path TEXT,git_blob_sha1 TEXT,PRIMARY KEY(variant_key,role,path));
        """)
        db.executemany("INSERT INTO remake_property_domain VALUES (?,?,?,?,?)",[(x["index"],x["english"],x["japanese"],x["english_crc32"],x["japanese_crc32"]) for x in domain])
        db.executemany("INSERT INTO remake_selector_property VALUES (?,?,?,?,?)",props)
        db.executemany("INSERT INTO remake_fabric_property VALUES (?,?,?,?,?)",fabric_props)
        db.executemany("INSERT INTO remake_selector_channels VALUES (?,?,?,?,?,?,?)",channel_rows)
        db.executemany("INSERT INTO remake_raw_fields VALUES (?,?,?)",rawfields)
        db.executemany("INSERT INTO variant_parent VALUES (?,?,?,?,?,?,?,?,?)",parentrows)
        db.executemany("INSERT INTO variant_candidate(variant_key,item_id,body_index,fabric_index,parameter_word_candidate,property_index,layout_count,png_count,body_resource_exists,fabric_resource_exists) VALUES (?,?,?,?,?,?,?,?,?,?)",candidates)
        db.executemany("INSERT INTO variant_resource VALUES (?,?,?,?)",sources)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM variant_candidate WHERE sku_enabled=1").fetchone()[0]==0
    report={"schema":"acnh-item-variant-core-v1.0.1","selector_field_proof":selector_proof,"source_commit":subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip(),
        "base_manifest_sha256":sha(base/"manifest.json"),"native_focus_sha256":sha(native/"adb_native_focus.json"),"source_sha256":rh|ih,
        "property_domain":domain,"property_row_count":len(props),"fabric_property_row_count":len(fabric_props),"raw_field_row_count":len(rawfields),"statistics":dict(stats),
        "resource_ref_count":len(sources),"selector_channel_rows":len(channel_rows),"missing_icon_candidates":missing,"excluded_parent_reasons":dict(excluded),"sku_enabled":0,"runtime_verified":False,"pixel_verified":False,
        "limitations":["ordinary candidate grid not proof of combination legality","tree names/blob IDs only; PNG provenance and decode not independently verified","special photo, custom design and common patterns excluded","word candidate requires native resolved parameter pointer","property_index follows nonzero ordinary fabric then body, fallback ItemParam property unresolved; not a variant display name","two adjacent u8 channels 0..14 are native selector-dependent raw values; business names not verified"]}
    report["sqlite_sha256"]=sha(out/"item_variant.sqlite3")
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ADB_VARIANT_V1",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","base","native","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.base,a.native,a.out)
