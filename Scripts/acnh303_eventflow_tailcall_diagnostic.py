#!/usr/bin/env python3
"""Conservative structural diagnostic for compiler-introduced local tail calls.
Not runtime equivalence; never modifies compiled or original binaries.
"""
from __future__ import annotations
import argparse,json
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_roundtrip import compare,labels,outgoing
from acnh303_eventflow_metadata_audit import metadata

def eligible(n,entries,blocked):
    if n["type"]!="SubFlowEvent" or n.get("flowchart") or n.get("params") or n.get("next") is not None:return None
    target=n["entrypoint"]
    if target in blocked or target not in entries or entries[target] is None:return None
    return entries[target]

def normalize_compare(a,ar,b,br,am,bm):
    ae={e["name"]:e["main_event"] for e in a["entrypoints"]}
    be={e["name"]:e["main_event"] for e in b["entrypoints"]}
    if set(ae)!=set(be):return {"equal":False,"reason":"entry names","expanded":0}
    # Exclude any target with default variables, dynamic actor bindings or reserved metadata.
    blocked={k for k,e in bm["entries"].items() if e["variables"] or e["reserved"]}
    blocked.update(x["entry"] for x in bm["actors"] if x["entry"] is not None)
    # Do not normalize calls to a target whose original entry has variables/bindings.
    blocked.update(k for k,e in am["entries"].items() if e["variables"] or e["reserved"])
    blocked.update(x["entry"] for x in am["actors"] if x["entry"] is not None)
    al,bl=labels(a,ar),labels(b,br)
    pending=[(ae[k],be[k],k) for k in sorted(ae)]
    seen=set();expanded=set();failures=[]
    while pending:
        i,j,entry=pending.pop()
        # Expand only when the original is not a call and the compiled side is a
        # parameterless, terminal local call. Detect pure-call loops separately.
        hops=set()
        while i is not None and j is not None and a["events"][i]["type"]!="SubFlowEvent" and b["events"][j]["type"]=="SubFlowEvent":
            dest=eligible(b["events"][j],be,blocked)
            if dest is None or j in hops:break
            hops.add(j);expanded.add(j);j=dest
        if (i,j) in seen:continue
        seen.add((i,j))
        if i is None or j is None:
            if i!=j:failures.append({"reason":"terminal","entry":entry,"original":i,"compiled":j})
            continue
        if al[i]!=bl[j]:
            failures.append({"reason":"node","entry":entry,"original":i,"compiled":j});continue
        ax=outgoing(a["events"][i]);bx=outgoing(b["events"][j])
        if [x[:2] for x in ax]!=[x[:2] for x in bx]:
            failures.append({"reason":"edge","entry":entry,"original":i,"compiled":j});continue
        pending.extend((x[2],y[2],entry) for x,y in zip(ax,bx))
    return {"equal":not failures,"expanded":len(expanded),"first_failure":failures[0] if failures else None,"failure_pairs":len(failures)}

def reach(g,start):
    seen=set();pending=[start]
    while pending:
        i=pending.pop()
        if i is None or i in seen:continue
        seen.add(i)
        pending.extend(x[2] for x in outgoing(g["events"][i]) if x[0]!="join")
    return seen

def index_audit(g,m):
    result=Counter()
    for e in g["entrypoints"]:
        actual=m["entries"][e["name"]]["subflow_indices"]
        expected={i for i in reach(g,e["main_event"]) if g["events"][i]["type"]=="SubFlowEvent"}
        listed=set(actual)
        result["entries"]+=1
        result["exact"]+=listed==expected and len(actual)==len(listed)
        result["missing_entries"]+=bool(expected-listed)
        result["extra_entries"]+=bool(listed-expected)
        result["duplicate_entries"]+=len(actual)!=len(listed)
        result["missing_indices"]+=len(expected-listed)
        result["extra_indices"]+=len(listed-expected)
    return result

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    b=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(b["sources"]==875 and b["counts"]["compile_ok"]==875,"expected V1.6 artifact")
    counts=Counter();oi=Counter();ci=Counter();rows=[]
    for row in b["files"]:
        rel=Path(row["source"]);require(not rel.is_absolute() and ".." not in rel.parts,"unsafe path")
        a=(root/ROM/rel).read_bytes();c=(baseline/"files"/rel.with_suffix("")/rel.name).read_bytes()
        ag=parse_evfl(a);cg=parse_evfl(c);ar=Reader(a).read(ag);cr=Reader(c).read(cg)
        am=metadata(a,ag);cm=metadata(c,cg)
        strict=compare(ag,ar,cg,cr)["equal"];require(strict==row["strict_graph"]["equal"],"strict baseline mismatch")
        n=normalize_compare(ag,ar,cg,cr,am,cm)
        counts["files"]+=1;counts["strict_equal"]+=strict
        counts["normalized_equal"]+=n["equal"]
        counts["strict_different_normalized_equal"]+=not strict and n["equal"]
        counts["strict_equal_normalized_different"]+=strict and not n["equal"]
        counts["files_with_expansion"]+=bool(n["expanded"])
        ao=index_audit(ag,am);co=index_audit(cg,cm);oi.update(ao);ci.update(co)
        rows.append({"source":row["source"],"strict_equal":strict,"normalized":n,"original_subflow_index":dict(ao),"compiled_subflow_index":dict(co)})
    require(counts["files"]==875 and counts["strict_equal"]==595,"baseline changed")
    require(not counts["strict_equal_normalized_different"],"normalization regressed strict match")
    report={"schema":"acnh303-eventflow-tailcall-diagnostic-v1","counts":dict(counts),"original_index_audit":dict(oi),"compiled_index_audit":dict(ci),"runtime_verified":False,"files":rows}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-tailcall-diagnostic"));a=p.parse_args();run(a.root,a.baseline,a.out)
