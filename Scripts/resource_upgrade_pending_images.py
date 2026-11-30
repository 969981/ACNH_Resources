#!/usr/bin/env python3
"""Run only the needs_decode historical audit sources; retain all failures for review."""
import argparse
import json
from pathlib import Path
from resource_upgrade_images import source_list, run, write_json
from resource_upgrade_inventory import sha256

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("romfs","history","wimgt","cache","out","report"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    if a.report.exists() or a.report.resolve().is_relative_to(a.romfs.resolve()):
        p.error("report must be new and outside RomFS")
    history=json.loads(a.history.read_text("utf-8"))
    if not history.get("historical_only") or history.get("partial") is not False:
        raise ValueError("full historical audit required")
    records={r[1]:r for r in source_list(a.romfs)}
    rows=history["results"]
    if len(rows)!=len(records) or {r["source"] for r in rows}!=set(records):
        raise ValueError("historical inventory coverage mismatch")
    selected=[]
    for r in rows:
        if r["status"]=="historical_png_reused":
            if sha256(records[r["source"]][0])!=r["source_sha256"]:
                raise ValueError("stale historical source")
        elif r["status"]=="needs_decode":
            selected.append(r["source"])
        else:
            raise ValueError("historical audit contains unresolved failure")
    if a.out.exists(): raise ValueError("use a new output folder")
    result=run(a.romfs,a.wimgt,a.cache,a.out,selected=selected)
    result["pending_source_count"]=len(selected)
    result["pending_complete"]=not result["counts"].get("failed",0) and result["attempted"]==len(selected)
    write_json(a.report,result)
    print(json.dumps(result["counts"]))
    return 0 if result["pending_complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
