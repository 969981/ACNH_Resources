"""Extend verified V1.4 output with independently audited raw resource relations."""
import argparse, hashlib, json, sqlite3, shutil
from pathlib import Path
def read(p):return json.loads(p.read_text("utf-8"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(base,audit,out,v16=False):
    assert not out.exists(), "output must be new"
    m=read(base/"manifest.json")
    assert m["schema"]=="acnh-item-capability-core-v1.4"
    for name,digest in m["files"].items():assert sha(base/name)==digest,name
    rr=read(audit/"remake_reference_rows.json")
    ra=read(audit/"remake_reference_audit.json")
    op=read(audit/"outfit_mask_rows.json")
    oa=read(audit/"outfit_mask_audit.json")
    assert len(rr)==1785 and len({x["remake_id"] for x in rr})==1306 and not ra["missing"]
    assert len(op)==162 and len({x["outfit_id"] for x in op})==162
    assert all(not x["runtime_verified"] for x in rr+op)
    shutil.copytree(base,out)
    for name in ("remake_reference_rows.json","remake_reference_audit.json","outfit_mask_rows.json","outfit_mask_audit.json"):
        shutil.copyfile(audit/name,out/name)
    if v16:
        files=("item_outfit_reference_rows.json","native_parameter_types.json","kind_parameter_type_rows.json")
        for name in files:shutil.copyfile(audit/name,out/name)
        refs,types,kt=[read(audit/name) for name in files]
        assert len(refs)==11178 and len(types)==6 and len(kt)==189
        assert all(not x["runtime_verified"] for x in refs+types+kt)
    with sqlite3.connect(out/"acnh_item_behavior.sqlite3") as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE item_remake_reference(
            item_id INTEGER PRIMARY KEY REFERENCES item_identity(item_id),
            remake_id INTEGER NOT NULL, selector_raw_u16 INTEGER NOT NULL,
            native_selector_candidate INTEGER NOT NULL, source_item_sha256 TEXT NOT NULL,
            source_remake_sha256 TEXT NOT NULL, runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0));
        CREATE INDEX idx_remake_reference ON item_remake_reference(remake_id);
        CREATE TABLE outfit_parameter_mask(
            row_index INTEGER PRIMARY KEY, outfit_id INTEGER UNIQUE NOT NULL,
            english TEXT NOT NULL, japanese TEXT NOT NULL, raw_u16 INTEGER NOT NULL,
            native_mask INTEGER NOT NULL, raw_5_bytes TEXT NOT NULL, csv_lossy INTEGER NOT NULL,
            source_row_sha256 TEXT NOT NULL, runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0));
        """)
        db.executemany("INSERT INTO item_remake_reference VALUES (?,?,?,?,?,?,?)",
            [(x["item_id"],x["remake_id"],x["remake_selector_raw_u16"],x["native_selector_candidate"],
              x["source_item_sha256"],x["source_remake_sha256"],0) for x in rr])
        db.executemany("INSERT INTO outfit_parameter_mask VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(x["row_index"],x["outfit_id"],x["english"],x["japanese"],x["raw_u16"],x["native_mask"],
              x["raw_5_bytes"],int(x["csv_lossy"]),x["source_row_sha256"],0) for x in op])
        assert db.execute("SELECT COUNT(*) FROM item_identity").fetchone()[0]==11178
        assert db.execute("SELECT COUNT(*) FROM item_remake_reference").fetchone()[0]==1785
        assert db.execute("SELECT COUNT(*) FROM outfit_parameter_mask").fetchone()[0]==162
        assert db.execute("SELECT COUNT(*) FROM item_delivery_policy WHERE policy='enabled'").fetchone()[0]==0
        if v16:
            db.executescript("""
            CREATE TABLE native_parameter_type(native_index INTEGER PRIMARY KEY,english TEXT UNIQUE NOT NULL,
                japanese TEXT NOT NULL,english_crc32 INTEGER UNIQUE NOT NULL,japanese_crc32 INTEGER UNIQUE NOT NULL);
            CREATE TABLE kind_parameter_type(kind_label TEXT PRIMARY KEY REFERENCES item_kind_rule(label),
                native_type_index INTEGER NOT NULL REFERENCES native_parameter_type(native_index),source_row_sha256 TEXT NOT NULL);
            CREATE TABLE item_outfit_reference(item_id INTEGER PRIMARY KEY REFERENCES item_identity(item_id),
                outfit_id INTEGER NOT NULL REFERENCES outfit_parameter_mask(outfit_id),
                source_field_value INTEGER NOT NULL, source_item_sha256 TEXT NOT NULL,
                native_enum_order_verified INTEGER NOT NULL CHECK(native_enum_order_verified=0),
                runtime_verified INTEGER NOT NULL CHECK(runtime_verified=0));
            """)
            db.executemany("INSERT INTO native_parameter_type VALUES (?,?,?,?,?)",[(x["native_index"],x["english"],x["japanese"],x["english_crc32"],x["japanese_crc32"]) for x in types])
            db.executemany("INSERT INTO kind_parameter_type VALUES (?,?,?)",[(x["kind_label"],x["native_type_index"],x["source_row_sha256"]) for x in kt])
            db.executemany("INSERT INTO item_outfit_reference VALUES (?,?,?,?,?,?)",[(x["item_id"],x["outfit_id"],x["field_crc32"],x["source_item_sha256"],0,0) for x in refs])
            assert db.execute("SELECT COUNT(*) FROM item_outfit_reference").fetchone()[0]==11178
            assert db.execute("SELECT COUNT(DISTINCT outfit_id) FROM item_outfit_reference").fetchone()[0]==157
            assert db.execute("SELECT COUNT(*) FROM kind_parameter_type").fetchone()[0]==189
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    m.update(schema="acnh-item-capability-core-v1.5",remake_reference_count=1785,
      remake_distinct_count=1306,outfit_parameter_count=162,outfit_csv_lossy_count=oa["csv_lossy_count"],
      outfit_item_join_verified=False, runtime_verified=False)
    if v16:
        m.update(schema="acnh-item-capability-core-v1.6",native_parameter_type_count=6,
            kind_parameter_type_count=189,outfit_static_crc_join_count=11178,
            outfit_static_crc_distinct_count=157,outfit_native_enum_order_verified=False,
            outfit_item_join_evidence="NATIVE_FIELD_AND_STATIC_CRC_JOIN")
    m["source_sha256"].update(ra["source_sha256"]);m["source_sha256"].update(oa["source_sha256"])
    m["files"]={p.name:sha(p) for p in sorted(out.iterdir()) if p.name!="manifest.json"}
    (out/"manifest.json").write_text(json.dumps(m,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("ADB_V16" if v16 else "ADB_V15",json.dumps(m,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("base","audit","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--v16",action="store_true")
    a=p.parse_args();run(a.base,a.audit,a.out,a.v16)
