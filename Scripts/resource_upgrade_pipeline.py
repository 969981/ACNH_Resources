#!/usr/bin/env python3
"""Version upgrade audit and image work queue; never publishes game resources."""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from resource_upgrade_inventory import scan, diff, sha256
from resource_upgrade_bcsv import compare_roots
from resource_upgrade_records import diff_records

HERE = Path(__file__).resolve().parent


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def image_queue(old, new, history=None):
    old_files, new_files = old["files"], new["files"]
    images = {p:v for p,v in new_files.items() if v["category"].startswith("image:")}
    evidence = {}
    if history is not None:
        if history.get("schema") != 1 or not history.get("historical_only") or history.get("partial") is not False:
            raise ValueError("historical report must be a full schema-1 historical audit")
        for row in history["results"]:
            p = row["source"]
            if p in evidence or p not in images:
                raise ValueError("duplicate or foreign history source")
            evidence[p] = row
        if set(evidence) != set(images):
            raise ValueError("historical report does not cover exact new image inventory")
    result = []
    for p,v in sorted(images.items()):
        prior = old_files.get(p)
        change = "added" if prior is None else "unchanged" if prior == v else "changed"
        row = evidence.get(p,{})
        status = row.get("status")
        if status == "historical_png_reused":
            if row.get("source_sha256") != v["sha256"]:
                raise ValueError("historical audit is stale for "+p)
            action = "reuse_verified_historical"
        elif status == "failed":
            action = "manual_review"
        elif status in (None,"needs_decode"):
            action = "decode_or_current_cache"
        else:
            raise ValueError("unknown historical status: "+str(status))
        result.append({"source":p,"sha256":v["sha256"],"category":v["category"],
                       "change":change,"action":action})
    removed = sorted(p for p,v in old_files.items() if v["category"].startswith("image:") and p not in images)
    return {"schema":1,"counts":dict(Counter(r["action"] for r in result)),
            "sources":result,"removed_sources":removed,
            "historical_audit_provided":history is not None}


def run(old_root,new_root,old_version,new_version,out,history=None):
    old_root,new_root,out=(x.resolve() for x in (old_root,new_root,out))
    if any(out.is_relative_to(r) or r.is_relative_to(out) for r in (old_root,new_root)):
        raise ValueError("output directory must be separate from both RomFS trees")
    if out.exists():
        raise ValueError("use a new output directory")
    out.mkdir(parents=True)
    stages={}
    report={"schema":1,"old_version":old_version,"new_version":new_version,
            "stages":stages,"audit_complete":False,"publication_ready":False}
    def stage(name,func):
        try:
            value=func()
            file=out/(name+".json")
            save(file,value)
            stages[name]={"status":"completed","file":file.name,"sha256":sha256(file)}
            return value
        except Exception as e:
            stages[name]={"status":"failed","error":str(e)[:1000]}
            raise
    try:
        old=stage("old-inventory",lambda:scan(old_root,old_version))
        new=stage("new-inventory",lambda:scan(new_root,new_version))
        stage("resource-diff",lambda:diff(old,new))
        schemas=stage("bcsv-schema-diff",lambda:compare_roots(old_root,new_root))
        key="Bcsv/ItemParam.bcsv"
        if schemas["tables"].get(key,{}).get("status") in ("unchanged","content_changed"):
            stage("item-record-diff",lambda:diff_records(old_root/key,new_root/key,"54706054"))
        else:
            stages["item-record-diff"]={"status":"manual_review","reason":"ItemParam absent or schema changed"}
        message=out/"message-diff.json"
        try:
            subprocess.run([sys.executable,str(HERE/"resource_upgrade_msbt.py"),
                            "--old-romfs",str(old_root),"--new-romfs",str(new_root),
                            "--out",str(message)],check=True)
            stages["message-diff"]={"status":"completed","file":message.name,"sha256":sha256(message)}
        except Exception as e:
            stages["message-diff"]={"status":"failed","error":str(e)[:1000]}
            raise
        queue=stage("image-queue",lambda:image_queue(old,new,history))
        report["image_counts"]=queue["counts"]
        report["schema_review_required"]=bool(schemas["added_tables"] or schemas["removed_tables"] or
            any(v["status"]=="schema_changed" for v in schemas["tables"].values()))
        report["audit_complete"]=True
    finally:
        save(out/"upgrade-manifest.json",report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--old-romfs",type=Path,required=True)
    p.add_argument("--new-romfs",type=Path,required=True)
    p.add_argument("--old-version",required=True)
    p.add_argument("--new-version",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--historical-report",type=Path)
    a=p.parse_args()
    history=json.loads(a.historical_report.read_text("utf-8")) if a.historical_report else None
    result=run(a.old_romfs,a.new_romfs,a.old_version,a.new_version,a.out,history)
    print(json.dumps(result,ensure_ascii=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
