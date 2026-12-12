#!/usr/bin/env python3
"""Ordered SubFlow index recovery and conservative Argument/dynamic actor scope audit."""
from __future__ import annotations
import argparse,json
from collections import Counter,deque
from pathlib import Path
from acnh303_eventflow_parallel_audit import successors

def traverse(events,root,mode="dfs"):
    seen=set();out=[];q=deque([root])
    while q:
        i=q.popleft() if mode=="bfs" else q.pop()
        if i is None or i in seen:continue
        if type(i)!=int or not 0<=i<len(events):raise ValueError("index bounds")
        seen.add(i);e=events[i]
        if e["type"]=="SubFlowEvent":out.append(i)
        children=successors(e)
        q.extend(children if mode=="bfs" else reversed(children))
    return seen,out

def analyze(irs):
    counts=Counter();arg_names=Counter();owners=Counter();reqs={};calls=[];dynamic=[];orders=[]
    for source,ir in irs:
        flow=ir["flowchart"];es=ir["events"]
        counts["flows"]+=1
        for i,e in enumerate(es):
            for p in e.get("params",[]):
                if p["tag"]==0:arg_names[p["value"]]+=1;owners[e["type"]]+=1
            if e["type"]=="SubFlowEvent":calls.append((flow,i,e))
            if e["type"]=="SwitchEvent":
                cs=e["cases"];counts["switches"]+=1
                if [c["value"] for c in cs]!=sorted(c["value"] for c in cs):
                    orders.append({"source":source,"event":i,"case_order":[c["value"] for c in cs]});counts["nonascending_switches"]+=1
        sorted_events=[dict(e,cases=sorted(e["cases"],key=lambda c:c["value"])) if e["type"]=="SwitchEvent" else e for e in es]
        for i,a in enumerate(ir["actors"]):
            if a["argument"]:dynamic.append({"flow":flow,"actor_index":i,"name":a["name"],"secondary":a["secondary"],"entry":a["entry"],"argument":a["argument"]})
            for p in a["params"]:
                if p["tag"]==0:owners["actor"]+=1;arg_names[p["value"]]+=1
        for ent in ir["entries"]:
            seen,dfs=traverse(es,ent["main_event"]);_,ordered_json=traverse(sorted_events,ent["main_event"]);_,bfs=traverse(sorted_events,ent["main_event"],"bfs")
            actual=ent["subflows"];counts["entries"]+=1;counts["native_dfs_exact"]+=actual==dfs;counts["sorted_dfs_exact"]+=actual==ordered_json;counts["sorted_bfs_exact"]+=actual==bfs;counts["ascending_exact"]+=actual==sorted(dfs)
            refs={p["value"] for i in seen for p in es[i].get("params",[]) if p["tag"]==0}
            bound={a["argument"] for a in ir["actors"] if a["entry"]==ent["name"] and a["argument"]}
            defs={v["key"] for v in ent["variables"]}
            key=(flow,ent["name"])
            if key in reqs:raise ValueError("duplicate flow entry")
            reqs[key]={"references":sorted(refs),"dynamic_arguments":sorted(bound),"defaults":sorted(defs)}
            counts["entries_with_argument_refs"]+=bool(refs);counts["entries_with_dynamic_bindings"]+=bool(bound);counts["entries_with_defaults"]+=bool(defs)
            counts["distinct_refs_per_entry"]+=len(refs);counts["refs_matching_default_names"]+=len(refs&defs)
    exceptions=[];bindings=[];callrows=[]
    for f,i,e in calls:
        dest=(e["flowchart"] or f,e["entrypoint"]);counts["calls"]+=1
        req=reqs.get(dest)
        if req is None:counts["unresolved"]+=1;continue
        counts["resolved"]+=1
        refs=set(req["references"]);bound=set(req["dynamic_arguments"]);defs=set(req["defaults"])
        keys={p["key"] for p in e["params"]}
        missing=sorted((refs|bound)-keys-defs)
        counts["calls_with_parameters"]+=bool(e["params"]);counts["target_with_refs"]+=bool(refs);counts["target_with_dynamic"]+=bool(bound);counts["target_with_defaults"]+=bool(defs)
        counts["calls_cover_refs"]+=refs<=keys;counts["calls_cover_refs_or_default_names"]+=refs<=keys|defs;counts["calls_cover_dynamic"]+=bound<=keys
        counts["calls_cover_refs_dynamic_or_default_names"]+=(refs|bound)<=keys|defs
        row={"caller":f,"event":i,"target":list(dest),"provided_keys":sorted(keys),"missing_names":missing}
        callrows.append(row)
        if missing:exceptions.append(row)
        if bound:
            bindings.append({**row,"bindings":[p for p in e["params"] if p["key"] in bound]})
            counts["dynamic_bindings_tag12"]+=sum(p["tag"]==12 and p["key"] in bound for p in e["params"])
    return {"counts":dict(counts),"argument_names":dict(arg_names),"argument_owners":dict(owners),"case_order_exceptions":orders,"scope_exceptions":exceptions,"dynamic_actors":dynamic,"dynamic_calls":bindings,"entries":[{"flow":f,"entry":e,**v} for (f,e),v in sorted(reqs.items())],"calls":callrows}

def run(root,out):
    from acnh303_eventflow_raw_types import ROM,require
    from acnh303_eventflow_full_writer import read_ir,compile_ir
    from acnh303_eventflow_pointer_semantics import audit
    from acnh303_eventflow_transactions import exact_json
    from acnh303_eventflow_layout_ir import digest
    out.mkdir(parents=True,exist_ok=False);irs=[];rebuilt=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        data=p.read_bytes();ir=read_ir(data,preserve_case_order=True);result=compile_ir(ir)
        require(exact_json(read_ir(result,preserve_case_order=True),ir),"ordered IR mismatch")
        a=audit(result);require(not a["unknown"] and not a["unregistered_nonzero"],"relocation mismatch")
        rel=p.relative_to(root/ROM).as_posix();irs.append((rel,ir));rebuilt.append({"source":rel,"original_sha256":digest(data),"rebuilt_sha256":digest(result)})
        print(rel,"ok",flush=True)
    report={"schema":"acnh303-eventflow-scope-order-v1","runtime_verified":False,"native_abi_verified":False,**analyze(irs),"ordered_rebuilds":rebuilt}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    c=report["counts"];print(json.dumps({k:report[k] for k in ("schema","counts","argument_owners","case_order_exceptions","scope_exceptions","dynamic_actors","dynamic_calls")},ensure_ascii=False,indent=2))
    require(c["flows"]==875 and c["entries"]==5827 and c["native_dfs_exact"]==5827 and c["sorted_dfs_exact"]==5821 and c["nonascending_switches"]==34,"ordered dependency coverage")
    require(c["calls"]==c["resolved"]==9154 and len(report["scope_exceptions"])==2 and c["dynamic_bindings_tag12"]==8,"scope observation coverage")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-scope-order"));a=p.parse_args();run(a.root,a.out)
