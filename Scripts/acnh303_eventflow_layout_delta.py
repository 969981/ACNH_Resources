#!/usr/bin/env python3
"""Audit original, pinned V3.1 rebuilt, and optional compact writer output."""
from __future__ import annotations
import argparse,json
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import ROM,Reader,require
from acnh303_eventflow_layout_ir import extract,digest,decode
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_full_writer import read_ir,compile_ir
from acnh303_eventflow_transactions import exact_json

def pool_sort(s):return bin(int.from_bytes(s.encode("utf-8"),"big"))[2:][::-1]

def describe(data):
    ir=extract(data);a=audit(data);pool=a["string_pool"];ps=pool["offset"];pe=pool["end"];rp=ir["relt_offset"]
    require(not a["unknown"] and not a["unregistered_nonzero"],"pointer coverage")
    sizes={"pre_str":ps,"str":pe-ps,"pre_relt_padding":rp-pe,"relt_header":40,"relt_groups":8*len(ir["groups"]),"relt_trailer":len(decode(ir["relt_trailer"]))}
    require(sum(sizes.values())==len(data),"region size accounting")
    names=[s for _,s in pool["records"]]
    ext=a["external_string_targets"];slots=dict(ir["slots"]);targets=Counter(v for v in slots.values() if v)
    return {"size":len(data),"regions":sizes,"slots":len(slots),"null_slots":sum(v==0 for v in slots.values()),
            "groups":len(ir["groups"]),"roles":a["roles"],"pool_count":len(names),"pool_sorted":names==sorted(names,key=pool_sort),
            "pool_names":names,"external_count":len(ext),"external_values":dict(Counter(v for _,v in ext)),
            "external_shared_targets":sum(targets[p]>1 for p,_ in ext),
            "external_payload_bytes":sum(len(s.encode("utf-8"))+3 for _,s in ext),
            "dic_count":len(a["dictionaries"]),"dic_nodes":sum(len(d["nodes"]) for d in a["dictionaries"])}

def compact_candidate(ir,baseline):
    candidate=compile_ir(ir,compact_literals=True)
    require(exact_json(read_ir(candidate),ir),"compact semantic mismatch")
    require(candidate==compile_ir(ir,compact_literals=True),"compact nondeterministic")
    b=describe(baseline);c=describe(candidate)
    require(c["roles"]==b["roles"],"compact pointer roles changed")
    require(c["external_values"]==b["external_values"] and c["external_shared_targets"]==b["external_shared_targets"],"literal ownership changed")
    require(c["pool_names"]==b["pool_names"],"compact pool changed")
    # RELT grouping may offset the data-section savings. Keep the smaller
    # validated output for reported best-of-two size; compact is opt-in.
    return candidate,c

def run(root,pinned,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();totals={k:Counter() for k in ("original","baseline","compact","selected")};roles={k:Counter() for k in totals}
    files=[];prior=json.loads((pinned/"summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-full-writer-v1" and prior["counts"]["ok"]==875,"pinned baseline summary")
    expected={x["source"]:x for x in prior["files"]}
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        rel=p.relative_to(root/ROM).as_posix();row={"source":rel,"status":"failed"};files.append(row)
        try:
            original=p.read_bytes();baseline=(pinned/"rebuilt"/rel).read_bytes()
            require(digest(original)==expected[rel]["original_sha256"] and digest(baseline)==expected[rel]["rebuilt_sha256"],"pinned digest mismatch")
            ir=read_ir(original);require(exact_json(read_ir(baseline),ir),"baseline semantic mismatch")
            require(compile_ir(ir)==baseline,"default writer changed vs pinned artifact")
            a=describe(original);b=describe(baseline);candidate,c=compact_candidate(ir,baseline)
            selected=c if c["size"]<b["size"] else b
            for k,x in (("original",a),("baseline",b),("compact",c),("selected",selected)):
                totals[k].update(x["regions"])
                for field in ("size","slots","null_slots","groups","pool_count","external_count","external_shared_targets","external_payload_bytes","dic_count","dic_nodes"):
                    totals[k][field]+=x[field]
                totals[k]["sorted_pool_files"]+=x["pool_sorted"];roles[k].update(x["roles"])
            counts["ok"]+=1
            counts["baseline_smaller"]+=b["size"]<a["size"];counts["baseline_larger"]+=b["size"]>a["size"];counts["baseline_same_size"]+=b["size"]==a["size"]
            counts["compact_smaller"]+=c["size"]<b["size"];counts["compact_larger"]+=c["size"]>b["size"];counts["compact_same_size"]+=c["size"]==b["size"]
            counts["pool_same_order"]+=a["pool_names"]==b["pool_names"]
            counts["pool_same_set"]+=set(a["pool_names"])==set(b["pool_names"])
            counts["pointer_roles_same"]+=a["roles"]==b["roles"]
            counts["external_values_same"]+=a["external_values"]==b["external_values"]
            row.update(status="ok",original_sha256=digest(original),baseline_sha256=digest(baseline),compact_sha256=digest(candidate),
                       sizes={k:x["size"] for k,x in (("original",a),("baseline",b),("compact",c))},
                       regions={k:x["regions"] for k,x in (("original",a),("baseline",b),("compact",c))},
                       original_pool_sorted=a["pool_sorted"],pool_same_order=a["pool_names"]==b["pool_names"],
                       unused_original_pool_strings=sorted(set(a["pool_names"])-set(b["pool_names"])),
                       new_baseline_pool_strings=sorted(set(b["pool_names"])-set(a["pool_names"])),
                       pointer_role_delta={k:b["roles"].get(k,0)-a["roles"].get(k,0) for k in sorted(set(a["roles"])|set(b["roles"])) if b["roles"].get(k,0)!=a["roles"].get(k,0)},
                       compact_selected=c["size"]<b["size"])
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(rel,row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-layout-delta-v1","baseline_run":46551040009,"baseline_artifact":15440688228,"sources":len(files),"counts":dict(counts),
            "totals":{k:dict(x) for k,x in totals.items()},"pointer_roles":{k:dict(x) for k,x in roles.items()},
            "runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]==875 and totals["original"]["size"]==13894544 and totals["baseline"]["size"]==13756368,"corpus audit failure")
    require(totals["selected"]["size"]<=totals["baseline"]["size"],"best-of-two regression")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-layout-delta"));a=p.parse_args();run(a.root,a.baseline,a.out)
