#!/usr/bin/env python3
"""Static parallel-region and SubFlow dependency audit; not runtime scheduling."""
from __future__ import annotations
import argparse,json
from collections import Counter,deque
from pathlib import Path

def successors(e,join=True):
    t=e["type"]
    if t=="ForkEvent":return e["forks"]+([e["join"]] if join else [])
    if t=="SwitchEvent":return [c["target"] for c in e["cases"]]
    return [e["next"]] if "next" in e and e["next"] is not None else []

def walk(events,start,join=True,stop=None):
    seen=set();pending=[start];hit=False
    while pending:
        i=pending.pop()
        if i is None:continue
        if type(i)!=int or not 0<=i<len(events):raise ValueError("index bounds")
        if stop is not None and i==stop:hit=True;continue
        if i in seen:continue
        seen.add(i);pending.extend(successors(events[i],join))
    return seen,hit

def has_cycle(events,seen):
    degree={i:0 for i in seen}
    for i in seen:
        for j in successors(events[i]):
            if j in degree:degree[j]+=1
    q=deque(i for i,v in degree.items() if not v);count=0
    while q:
        i=q.popleft();count+=1
        for j in successors(events[i]):
            if j in degree:
                degree[j]-=1
                if not degree[j]:q.append(j)
    return count!=len(seen)

def reachable_subflows(events,start,join=True):
    return {i for i in walk(events,start,join)[0] if events[i]["type"]=="SubFlowEvent"}

def analyze(ir):
    events=ir["events"];counts=Counter();entries=[];forks=[];owners=Counter(e["join"] for e in events if e["type"]=="ForkEvent")
    for i,e in enumerate(events):
        if e["type"]!="ForkEvent":continue
        j=e["join"]
        if not 0<=j<len(events) or events[j]["type"]!="JoinEvent":raise ValueError("invalid join")
        counts["forks"]+=1;counts["branches"]+=len(e["forks"]);counts["shared_join_forks"]+=owners[j]>1
        b=[];union=set();overlap=set()
        for start in e["forks"]:
            a,hit=walk(events,start,True,j);terminals=[k for k in a if not successors(events[k])];nested=[k for k in a if events[k]["type"]=="ForkEvent"];cyc=has_cycle(events,a)
            overlap|=union&a;union|=a
            counts["branches_reach_join"]+=hit;counts["branches_with_terminal"]+=bool(terminals);counts["branches_with_nested_fork"]+=bool(nested);counts["branches_with_cycle"]+=cyc;counts["branches_revisit_fork"]+=i in a
            for k in terminals:counts["terminal_"+events[k]["type"]]+=1
            b.append({"start":start,"reachable_nodes":len(a),"reaches_designated_join":hit,"terminal_nodes":sorted(terminals),"nested_forks":sorted(nested),"cycle":cyc,"revisits_parent":i in a})
        counts["forks_with_branch_overlap"]+=bool(overlap);counts["forks_with_nested_fork"]+=any(x["nested_forks"] for x in b);counts["forks_with_no_branch_reaching_join"]+=not any(x["reaches_designated_join"] for x in b)
        forks.append({"event":i,"join":j,"join_next":events[j]["next"],"branches":b,"overlap":sorted(overlap)})
    for e in ir["entries"]:
        s=set(e["subflows"]);a=reachable_subflows(events,e["main_event"],False);b=reachable_subflows(events,e["main_event"],True)
        counts["entries"]+=1;counts["listed_indices"]+=len(e["subflows"]);counts["duplicate_index_entries"]+=len(s)!=len(e["subflows"])
        counts["branch_only_exact"]+=s==a;counts["join_inclusive_exact"]+=s==b;counts["branch_only_extra"]+=len(s-a);counts["join_inclusive_extra"]+=len(s-b);counts["branch_only_missing"]+=len(a-s);counts["join_inclusive_missing"]+=len(b-s);counts["join_explained_indices"]+=len((b-a)&s);counts["entries_changed"]+=a!=b;counts["entries_resolved"]+=s!=a and s==b
        if s!=a or s!=b:entries.append({"entry":e["name"],"branch_only_extra":sorted(s-a),"branch_only_missing":sorted(a-s),"join_inclusive_extra":sorted(s-b),"join_inclusive_missing":sorted(b-s),"explained":sorted((b-a)&s)})
    counts["join_nodes"]=sum(e["type"]=="JoinEvent" for e in events);counts["unreferenced_joins"]=sum(e["type"]=="JoinEvent" and i not in owners for i,e in enumerate(events))
    return counts,entries,forks

def run(root,baseline,out):
    from acnh303_eventflow_raw_types import ROM,require
    from acnh303_eventflow_layout_ir import digest
    from acnh303_eventflow_full_writer import read_ir
    from acnh303_eventflow_transactions import exact_json
    out.mkdir(parents=True,exist_ok=False)
    summary=json.loads((baseline/"summary.json").read_text("utf-8"));require(summary["schema"]=="acnh303-eventflow-full-writer-v1" and summary["counts"]["ok"]==875,"pinned V3.1 summary")
    expected={x["source"]:x for x in summary["files"]};totals=Counter();files=[];seen=set()
    with (baseline/"semantic_ir.jsonl").open(encoding="utf-8") as f:
        for line in f:
            x=json.loads(line);rel=Path(x["source"]);require(not rel.is_absolute() and ".." not in rel.parts and x["source"] not in seen,"invalid source path")
            seen.add(x["source"]);prior=expected[x["source"]];raw=(root/ROM/rel).read_bytes();rebuilt=(baseline/"rebuilt"/rel).read_bytes()
            require(digest(raw)==prior["original_sha256"] and digest(rebuilt)==prior["rebuilt_sha256"],"pinned digest")
            ir=x["ir"];require(exact_json(read_ir(raw),ir) and exact_json(read_ir(rebuilt),ir),"semantic IR mismatch")
            c,e,forks=analyze(ir);totals.update(c);files.append({"source":x["source"],"counts":dict(c),"entries":e,"forks":forks})
    report={"schema":"acnh303-eventflow-parallel-audit-v1","baseline_run":46551040009,"baseline_artifact":15440688228,"sources":len(files),"counts":dict(totals),"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(seen==set(expected) and len(files)==875,"corpus coverage")
    require(totals["entries"]==5827 and totals["listed_indices"]==12272 and totals["branch_only_extra"]==411,"prior coverage changed")
    require(totals["join_inclusive_exact"]==5827 and not totals["join_inclusive_extra"] and not totals["join_inclusive_missing"] and not totals["duplicate_index_entries"],"dependency coverage")
    require(totals["forks"]==totals["join_nodes"]==916 and totals["branches"]==2331,"parallel corpus changed")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-parallel-audit"));a=p.parse_args();run(a.root,a.baseline,a.out)
