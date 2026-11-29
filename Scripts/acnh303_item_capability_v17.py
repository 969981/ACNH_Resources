"""Join original ELF string proof to audited resource DB, preserve unknown bits."""
import argparse, hashlib, json, sqlite3, shutil, collections
from pathlib import Path
from acnh303_item_capability_core import load_table, ID
def read(p):return json.loads(p.read_text("utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(root,base,native,out):
    m=read(base/"manifest.json")
    assert m["schema"]=="acnh-item-capability-core-v1.6"
    for n,d in m["files"].items():assert sha(base/n)==d,n
    focus=read(native/"adb_native_focus.json")
    summary=read(native/"adb_native_summary.json")
    assert summary["build_id"]=="ff1d1c05670db6021c85b624a710b96300000000000000000000000000000000"
    labels=focus["parameter_labels"]
    op=read(base/"outfit_mask_rows.json")
    types=read(base/"native_parameter_types.json")
    for name,expected,key in (("outfit_inline",op,"japanese"),("outfit_alternate",op,"english"),("six_type_a",types,"japanese"),("six_type_b",types,"english")):
        rows=labels[name]["rows"]
        assert len(rows)==labels[name]["resolved"]==len(expected)
        assert len({r["crc32"] for r in rows})==len(rows)
        assert all(r["index"]==i and r["label"]==x[key] for i,(r,x) in enumerate(zip(rows,expected))),name
    rr,rh=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_B0304B0D":1,"hash_0CB402A3":2})
    profiles=[]
    for x in rr:
        b=int(x["hash_B0304B0D"]);p=int(x["hash_0CB402A3"])&255
        # 01AD7260 and 01AFCFA0 use signed low byte + 1 when <8.
        signed=lambda n:n if n<128 else n-256
        c=signed(b);d=signed(p)
        profiles.append({"remake_id":int(x[ID]),"selector_a_raw":b,"selector_a_count":c+1 if c<8 else 0,
            "selector_b_raw":p,"selector_b_count":d+1 if d<8 else 0,"source_row_sha256":x["_row_sha256"],
            "runtime_verified":False})
    assert all(0<=x["selector_a_count"]<=8 and 0<=x["selector_b_count"]<=8 for x in profiles)
    proof={"build_id":summary["build_id"],"native_focus_sha256":sha(native/"adb_native_focus.json"),
        "domains":{k:{"table_va":v["table_va"],"count":v["resolved"]} for k,v in labels.items()},
        "runtime_verified":False}
    assert not out.exists()
    shutil.copytree(base,out)
    for name,obj in (("native_parameter_domain_proof.json",proof),("remake_selector_profiles.json",profiles)):
        (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    refs=read(out/"item_outfit_reference_rows.json")
    for x in refs:x["native_enum_order_verified"]=True
    (out/"item_outfit_reference_rows.json").write_text(json.dumps(refs,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    with sqlite3.connect(out/"acnh_item_behavior.sqlite3") as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        ALTER TABLE item_outfit_reference RENAME TO item_outfit_reference_previous;
        CREATE TABLE item_outfit_reference(item_id INTEGER PRIMARY KEY REFERENCES item_identity(item_id),
            outfit_id INTEGER NOT NULL REFERENCES outfit_parameter_mask(outfit_id),
            source_field_value INTEGER NOT NULL, source_item_sha256 TEXT NOT NULL,
            native_enum_order_verified INTEGER NOT NULL CHECK(native_enum_order_verified IN (0,1)),
            runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0));
        INSERT INTO item_outfit_reference SELECT item_id,outfit_id,source_field_value,source_item_sha256,1,0 FROM item_outfit_reference_previous;
        DROP TABLE item_outfit_reference_previous;
        CREATE TABLE remake_selector_profile(remake_id INTEGER PRIMARY KEY,selector_a_raw INTEGER NOT NULL,
            selector_a_count INTEGER NOT NULL,selector_b_raw INTEGER NOT NULL,selector_b_count INTEGER NOT NULL,
            source_row_sha256 TEXT NOT NULL,runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0));
        """)
        db.executemany("INSERT INTO remake_selector_profile VALUES (?,?,?,?,?,?,?)",[(x["remake_id"],x["selector_a_raw"],x["selector_a_count"],x["selector_b_raw"],x["selector_b_count"],x["source_row_sha256"],0) for x in profiles])
        assert db.execute("SELECT count(*) FROM item_outfit_reference WHERE native_enum_order_verified=1").fetchone()[0]==11178
        assert db.execute("SELECT count(*) FROM item_remake_reference r JOIN remake_selector_profile p USING(remake_id)").fetchone()[0]==1785
        assert db.execute("SELECT count(*) FROM item_delivery_policy WHERE policy='enabled'").fetchone()[0]==0
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    m.update(schema="acnh-item-capability-core-v1.7",outfit_native_enum_order_verified=True,
       outfit_item_join_verified=True,outfit_item_join_evidence="NATIVE_FIELD_ENUM_ORDER_AND_STATIC_CRC_JOIN",
       remake_selector_profile_count=len(profiles),selector_a_count_distribution=dict(collections.Counter(x["selector_a_count"] for x in profiles)),
       selector_b_count_distribution=dict(collections.Counter(x["selector_b_count"] for x in profiles)),
       native_parameter_domain_proof=proof)
    m["source_sha256"].update(rh)
    m["files"]={p.name:sha(p) for p in sorted(out.iterdir()) if p.name!="manifest.json"}
    (out/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ADB_V17",json.dumps(m,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","base","native","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.base,a.native,a.out)
