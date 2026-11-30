#!/usr/bin/env python3
"""Assemble and verify a versioned read-only release candidate from accepted schema."""
import argparse,hashlib,json,os,shutil,sqlite3
from pathlib import Path
VERSION="1.2.0-rc.1"
SCHEMA="acnh-item-variant-release-v1.2.0-rc.1"
FILES=("openapi.json","python/server.py","python/benchmark.py","typescript/variant-client.ts","typescript/test.ts","csharp/VariantClient.cs","csharp/VariantClient.csproj","csharp/Program.cs")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+"\n","utf-8")
def inspect(dbpath):
    with sqlite3.connect(dbpath.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        expected={
            "variant_parent":1741,"variant_candidate":13056,"common_pattern_variant_candidate":168300,
            "photo_variant_candidate":7664,"photo_png_selector_coverage":3832,"photo_shared_name_group":8,
            "design_selector_candidate":229,"common_pattern_source":220,"common_category_name_candidate":154,
            "locale_text_source":136920,"locale_display_candidate":136920,"locale_unknown_control_evidence":128,
            "selector_display_candidate":109998,"photo_selector_display_candidate":53648}
        counts={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in expected}
        assert counts==expected,counts
        for table in ("variant_candidate","common_pattern_variant_candidate","photo_variant_candidate","design_selector_candidate"):
            assert db.execute("SELECT count(*) FROM "+table+" WHERE sku_enabled!=0").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM variant_candidate WHERE runtime_verified!=0").fetchone()[0]==0
        assert db.execute("SELECT count(DISTINCT locale) FROM locale_text_source").fetchone()[0]==14
        assert db.execute("SELECT count(*) FROM locale_display_candidate WHERE status='unknown_tag' AND display_text IS NULL").fetchone()[0]==128
        missing=[dict(zip(("item_id","body_index","fabric_index"),row)) for row in db.execute("SELECT item_id,body_index,fabric_index FROM variant_candidate WHERE layout_count=0 AND png_count=0 ORDER BY item_id,body_index,fabric_index")]
        assert all(x["item_id"]==14735 for x in missing),missing
        assert db.execute("SELECT count(*) FROM photo_png_selector_coverage WHERE png_count=0").fetchone()[0]==0
        return counts,missing
def build(root,src,perf,out):
    m=read(src/"manifest.json");p=src/"item_variant_v114_candidate.sqlite3"
    assert m["schema"]=="acnh-item-variant-core-v1.1.4-candidate" and m["runtime_verified"] is False and m["sku_enabled"]==0
    assert sha(p)==m["sqlite_sha256"]
    counts,missing=inspect(p)
    report=read(perf/"query-perf.json")
    assert report["schema"]=="variant-api-query-perf-v1" and report["batch_request"]["query_count"]==4
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(p,out/"item_variant.sqlite3")
    (out/"evidence").mkdir()
    shutil.copyfile(src/"manifest.json",out/"evidence/v114-manifest.json")
    shutil.copyfile(perf/"query-perf.json",out/"evidence/v113-query-perf.json")
    for f in FILES:
        target=out/"sdk"/f;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(root/"sdk/item-variant"/f,target)
    shutil.copyfile(root/"sdk/item-variant/README.md",out/"README.md")
    shutil.copyfile(root/"sdk/item-variant/python/package_rc.py",out/"sdk/python/package_rc.py")
    files={p.relative_to(out).as_posix():{"sha256":sha(p),"bytes":p.stat().st_size} for p in sorted(out.rglob("*")) if p.is_file()}
    manifest={"schema":SCHEMA,"version":VERSION,"database_schema":m["schema"],"database_file":"item_variant.sqlite3",
        "sqlite_sha256":sha(out/"item_variant.sqlite3"),"source_commit":os.environ.get("GITHUB_SHA"),
        "build_run_id":os.environ.get("GITHUB_RUN_ID"),"upstream_verified_run_id":os.environ.get("VARIANT_UPSTREAM_RUN_ID"),"counts":counts,"missing_ordinary_icon_candidates":missing,
        "runtime_verified":False,"pixel_verified":False,"sku_enabled":0,"files":files,
        "limits":["static candidates only","unknown MSBT text remains null","photo placement not separate SKU","custom design content not portable","performance report measured on V1.1.3; not a network benchmark"]}
    write(out/"manifest.json",manifest)
    verify(out,full=False)
    print("ADB_VARIANT_RC1",json.dumps({k:v for k,v in manifest.items() if k!="files"},ensure_ascii=False,separators=(",",":")))
def verify(out,full=True):
    m=read(out/"manifest.json")
    assert m["schema"]==SCHEMA and m["database_file"]=="item_variant.sqlite3" and m["version"]==VERSION
    assert m["runtime_verified"] is False and m["pixel_verified"] is False and m["sku_enabled"]==0
    actual={p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}-{"manifest.json"}
    assert actual==set(m["files"])
    for name,info in m["files"].items():
        p=out/name;assert p.is_file() and p.stat().st_size==info["bytes"] and sha(p)==info["sha256"],name
    p=out/m["database_file"]
    assert sha(p)==m["sqlite_sha256"]
    if full:
        counts,missing=inspect(p);assert counts==m["counts"] and missing==m["missing_ordinary_icon_candidates"]
    print("ADB_VARIANT_RC1_INTEGRITY PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--src",type=Path);p.add_argument("--perf",type=Path);p.add_argument("--out",type=Path,required=True);p.add_argument("--verify",action="store_true");p.add_argument("--hash-only",action="store_true")
    a=p.parse_args()
    if a.verify:verify(a.out,full=not a.hash_only)
    else:
        if not a.src or not a.perf:p.error("--src and --perf required for build")
        build(a.root,a.src,a.perf,a.out)
