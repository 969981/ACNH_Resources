#!/usr/bin/env python3
"""Classify the original V1.4 report, rerun failed files and compare outcomes."""
import argparse,json,sys,shutil
from pathlib import Path
from collections import Counter
from acnh303_eventflow_roundtrip import run,ROM

def category(r):
    if r["status"]=="strict_graph_different":
        return r["strict_graph"]["reason"]
    s=r.get("compiler",{}).get("diagnostic","")
    if "has default value of type" in s:return "default_type"
    if "has the wrong type" in s:return "variable_type"
    if "expects parameter" in s:return "subflow_parameter"
    if "unexpected token: 'actor'" in s:return "actor_syntax"
    if "not defined" in s:return "undefined_variable"
    return "other"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-compiler-retry"))
    p.add_argument("--decompiler",type=Path,required=True)
    p.add_argument("--compiler",type=Path,required=True)
    a=p.parse_args()
    b=json.loads(a.baseline.read_text("utf-8"))
    if b["schema"]!="acnh303-eventflow-roundtrip-v1" or b["sources"]!=875 or b["counts"]["compile_failed"]!=53:raise ValueError("unexpected baseline")
    fails=[r for r in b["files"] if r["status"]=="compile_failed"]
    dif=[r for r in b["files"] if r["status"]=="strict_graph_different"]
    a.out.mkdir(parents=True,exist_ok=False)
    subset=a.out/"input"
    for r in fails:
        rel=Path(r["source"])
        if rel.is_absolute() or ".." in rel.parts:raise ValueError("invalid source path")
        dest=subset/ROM/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(a.root/ROM/rel,dest)
    run(subset,a.out/"retry",a.decompiler,a.compiler)
    new=json.loads((a.out/"retry/summary.json").read_text("utf-8"))
    lookup={r["source"]:r for r in new["files"]}
    if set(lookup)!={r["source"] for r in fails}:raise ValueError("retry source mismatch")
    rows=[{"source":r["source"],"baseline_category":category(r),"new_status":lookup[r["source"]]["status"],"new_category":category(lookup[r["source"]])} for r in fails]
    report={"schema":"acnh303-eventflow-compiler-retry-v1","baseline_failures":dict(Counter(category(r) for r in fails)),"baseline_graph_differences":dict(Counter(category(r) for r in dif)),"retry_counts":new["counts"],"rows":rows,"runtime_verified":False}
    (a.out/"retry_summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    shutil.rmtree(subset)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
if __name__=="__main__":main()
