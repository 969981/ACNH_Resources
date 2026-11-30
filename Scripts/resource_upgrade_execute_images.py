#!/usr/bin/env python3
"""Execute verified image queue into a new version directory."""
import argparse
import json
from collections import Counter
from pathlib import Path
from resource_upgrade_images import source_list, fingerprint, process, write_json
from resource_upgrade_inventory import sha256
from resource_upgrade_legacy_images import gather, verify


def execute(root,repo,queue,output,cache,decoder=None):
    root,repo,output,cache=(x.resolve() for x in (root,repo,output,cache))
    if any(p.is_relative_to(r) or r.is_relative_to(p) for p in (output,cache) for r in (root,repo)) or output.is_relative_to(cache) or cache.is_relative_to(output):
        raise ValueError("output/cache must be separate from source/repository and each other")
    if queue.get("schema")!=1:
        raise ValueError("unknown image queue schema")
    recs={r[1]:r for r in source_list(root)}
    rows=queue["sources"]
    if len(rows)!=len(recs) or {r["source"] for r in rows}!=set(recs):
        raise ValueError("queue must match complete current image inventory")
    for r in rows:
        if sha256(recs[r["source"]][0])!=r["sha256"]:
            raise ValueError("stale queue: "+r["source"])
        if r["action"] not in ("reuse_verified_historical","decode_or_current_cache","manual_review"):
            raise ValueError("unknown queue action")
    paths=sorted((repo/"assets/evidence/rom-items").glob("batch-*.json"))+sorted((repo/"assets/evidence/rom-villager").glob("batch-*.json"))+sorted((repo/"assets/evidence/rom-completeness/native-layout-batches").glob("*.json"))
    index=gather(repo,paths)
    fp=None
    if any(r["action"]=="decode_or_current_cache" for r in rows):
        if decoder is None or not decoder.is_file():raise ValueError("decoder required for pending queue")
        decoder=decoder.resolve()
        fp,_=fingerprint(decoder)
    output.mkdir(parents=True,exist_ok=False)
    results=[]
    for row in rows:
        rel=row["source"]; rec=recs[rel]
        try:
            if row["action"]=="manual_review":
                result={"source":rel,"status":"manual_review"}
            elif row["action"]=="reuse_verified_historical":
                result=verify(repo,rec,index.get(rel,[]),output/"png")
            else:
                result=process(rec,decoder,cache/fp,output/"png")
            if result.get("source_sha256",row["sha256"])!=row["sha256"]:
                raise ValueError("source changed after queue validation")
        except Exception as e:
            result={"source":rel,"status":"failed","error":str(e)[:500]}
        results.append(result)
    counts=dict(Counter(x["status"] for x in results))
    ok={"historical_png_reused","source_cache_hit","bntx_cache_hit","decoded"}
    report={"schema":1,"counts":counts,"results":results,"complete":all(x["status"] in ok for x in results),
            "publication_ready":False}
    write_json(output/"execution-manifest.json",report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("romfs","repo","audit","out","cache"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--wimgt",type=Path)
    a=p.parse_args()
    manifest=json.loads((a.audit/"upgrade-manifest.json").read_text("utf-8"))
    stage=manifest["stages"]["image-queue"]
    path=a.audit/"image-queue.json"
    if not manifest["audit_complete"] or stage["status"]!="completed" or sha256(path)!=stage["sha256"]:
        raise ValueError("missing or corrupted verified image queue")
    result=execute(a.romfs,a.repo,json.loads(path.read_text("utf-8")),a.out,a.cache,a.wimgt)
    print(json.dumps(result["counts"]))
    return 0 if result["complete"] else 1


if __name__=="__main__":
    raise SystemExit(main())
