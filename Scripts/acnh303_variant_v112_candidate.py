#!/usr/bin/env python3
"""ADB photo-frame and custom design static source audit. No live writes or SKU enablement."""
import argparse, collections, hashlib, json, sqlite3, subprocess
from pathlib import Path

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text("utf-8"))
def run(root,src,native,out):
    m=read(src/"manifest.json")
    p=src/"item_variant_v111_candidate.sqlite3"
    assert m["schema"]=="acnh-item-variant-core-v1.1.1-candidate" and sha(p)==m["sqlite_sha256"]
    focus=read(native/"adb_native_focus.json")
    kind=focus["alternate_kind_label_table"]["rows"][0x74]
    assert kind["index"]==0x74 and kind["label"]=="Bromide"
    paths={
        "photo":("e3/01afe3e0",("uVar9 != 0x74","param_1 + 10) >> 3 & 1","FtrBromideFrame","FtrBromideFrameWall","%sReBody%d")),
        "design":("3a/01ae3a80",("*puVar5 >> 5 & 0xff","*puVar5 >> 3 & 3","uVar6 == 2","uVar7 < 100","uVar4 = 0x6c","DAT_04c487d4","PTR_DAT_04bc39f8","uVar6 == 1","uVar4 = 0x100")),
        "common":("ee/01afee38",("iVar2 == 2","uVar6 == 1","uVar3 < 0xdc")),
        "fabric":("ee/01afeef4",("local_40 - 1 < 2","%sReFabric0","%sReFabric%d"))
    }
    anchors={}
    for name,(fn,needles) in paths.items():
        path=root/"derived/3.0.3/ghidra12.2/c"/(fn+".c")
        content=path.read_text("utf-8")
        assert all(n in content for n in needles),(name,[n for n in needles if n not in content])
        anchors[name]={"function":fn,"sha256":sha(path),"anchors":needles}
    prefix="e10617820db06889e1638499478da0de_NCA/1/Model/"
    tree=subprocess.check_output(["git","-C",str(root),"ls-tree","-rz","HEAD","--",prefix,"assets/images/"])
    assets={}
    for row in tree.split(b"\0"):
        if not row:continue
        meta,path=row.split(b"\t",1)
        assets[path.decode("utf-8")]=meta.decode().split()[2]
    ext=".Nin_NX_NVN.zs"
    out.mkdir(parents=True,exist_ok=False)
    dbpath=out/"item_variant_v112_candidate.sqlite3"
    with sqlite3.connect(p) as old,sqlite3.connect(dbpath) as db:
        old.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE photo_frame_resource_candidate(wall_state INTEGER,body_index INTEGER,model_name TEXT,model_path TEXT,git_blob_sha1 TEXT,PRIMARY KEY(wall_state,body_index));
        CREATE TABLE photo_variant_candidate(item_id INTEGER REFERENCES variant_parent(item_id),body_index INTEGER,wall_state INTEGER,frame_model_name TEXT,sku_enabled INTEGER NOT NULL DEFAULT 0 CHECK(sku_enabled=0),PRIMARY KEY(item_id,body_index,wall_state),FOREIGN KEY(wall_state,body_index) REFERENCES photo_frame_resource_candidate(wall_state,body_index));
        CREATE TABLE photo_item_asset_candidate(item_id INTEGER REFERENCES variant_parent(item_id),role TEXT,path TEXT,git_blob_sha1 TEXT,PRIMARY KEY(item_id,role,path));
        CREATE TABLE design_selector_candidate(item_id INTEGER PRIMARY KEY REFERENCES variant_parent(item_id),body_count INTEGER,fabric_count INTEGER,ability_index INTEGER,normal_index_limit_exclusive INTEGER,conditional_index_limit_exclusive INTEGER,sku_enabled INTEGER NOT NULL DEFAULT 0 CHECK(sku_enabled=0));
        """)
        frames=[]
        for wall,stem in enumerate(("FtrBromideFrame","FtrBromideFrameWall")):
            for b in range(8):
                name=stem+"ReBody"+str(b)
                path=prefix+name+ext
                frames.append((wall,b,name,path if path in assets else None,assets.get(path)))
        db.executemany("INSERT INTO photo_frame_resource_candidate VALUES (?,?,?,?,?)",frames)
        photos=db.execute("SELECT item_id,internal_name,model_name,body_count,fabric_count,remake_id FROM variant_parent WHERE kind_label='Bromide' ORDER BY item_id").fetchall()
        assert len(photos)==479
        assert all(0<=r[3]<=8 for r in photos)
        variants=[];refs=[]
        for item,label,model,bc,fc,rid in photos:
            for b in range(bc):
                for wall,stem in enumerate(("FtrBromideFrame","FtrBromideFrameWall")):
                    variants.append((item,b,wall,stem+"ReBody"+str(b)))
            for stem in sorted({label,model}-{""}):
                for role,path in (("base_model",prefix+stem+ext),("base_layout",prefix+"Layout_FtrIcon_"+stem+ext)):
                    if path in assets:refs.append((item,role,path,assets[path]))
                for b in range(bc):
                    for directory in ("assets/images/items-rom/","assets/images/items/","assets/images/completion-original-layout/"):
                        path=directory+stem+"_Remake_"+str(b)+"_0.png"
                        if path in assets:refs.append((item,"variant_png_candidate",path,assets[path]))
        db.executemany("INSERT INTO photo_variant_candidate(item_id,body_index,wall_state,frame_model_name) VALUES (?,?,?,?)",variants)
        db.executemany("INSERT OR IGNORE INTO photo_item_asset_candidate VALUES (?,?,?,?)",refs)
        designs=db.execute("SELECT item_id,body_count,fabric_count,ability_index FROM variant_parent WHERE ordinary_candidate=1 AND fabric_count>0 AND ability_index IN (1,2)").fetchall()
        db.executemany("INSERT INTO design_selector_candidate(item_id,body_count,fabric_count,ability_index,normal_index_limit_exclusive,conditional_index_limit_exclusive) VALUES (?,?,?,?,100,108)",designs)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        for table in ("photo_variant_candidate","design_selector_candidate","variant_candidate","common_pattern_variant_candidate"):
            assert db.execute("SELECT count(*) FROM "+table+" WHERE sku_enabled!=0").fetchone()[0]==0
        stats={"photo_parent_count":len(photos),"photo_body_count_histogram":dict(collections.Counter(r[3] for r in photos)),
               "photo_fabric_count_histogram":dict(collections.Counter(r[4] for r in photos)),
               "photo_frame_model_paths_found":sum(r[3] is not None for r in frames),
               "photo_placement_variant_candidates":len(variants),
               "photo_asset_references":db.execute("SELECT count(*) FROM photo_item_asset_candidate").fetchone()[0],
               "photo_parents_with_asset":db.execute("SELECT count(DISTINCT item_id) FROM photo_item_asset_candidate").fetchone()[0],
               "custom_design_parent_candidates":len(designs),
               "custom_design_ability_histogram":dict(collections.Counter(r[3] for r in designs))}
    report={"schema":"acnh-item-variant-core-v1.1.2-candidate","source_sqlite_sha256":m["sqlite_sha256"],"sqlite_sha256":sha(dbpath),
            "kind_label_evidence":kind,"native_anchors":anchors,"counts":stats,
            "runtime_object_wall_flag_offset":10,"wall_flag_bit":3,
            "design_limits_exclusive":{"normal":100,"conditional":108},
            "sku_enabled":0,"runtime_verified":False,
            "limits":["photo model stem branch statically identified; actual item texture and storage encoding unproven",
                      "photo wall state is a runtime-object bit, not a save item offset",
                      "custom design limit expansion condition not semantically identified; no fixed SKU for design contents",
                      "asset path matching not pixel proof"]}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_VARIANT_V112",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","src","native","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.src,a.native,a.out)
