#!/usr/bin/env python3
"""Conservative observed EventFlow function typing; not a native ABI registry."""
from __future__ import annotations
import argparse, csv, hashlib, json, sqlite3, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

HEADERS=("Type","Name","Parameters","Return","ConversionKey","Conversion","NegatedConversion")
SCALARS={"bool","int","float","str"}

def tag(v):
    if type(v) is bool: return "bool"
    if type(v) is int: return "int"
    if type(v) is float: return "float"
    if type(v) is str: return "str"
    if v is None: return "null"
    if isinstance(v,list): return "array"
    if isinstance(v,dict):
        if "_type" in v: return "encoded:"+str(v["_type"])
        if set(v)=={"name","sub_name"}: return "actor_candidate"
        return "object"
    raise ValueError("unexpected JSON value")

def dump(p,v):
    p.write_text(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def observe(db,out):
    out.mkdir(parents=True,exist_ok=True)
    records={}
    for kind,name,actor,flow,idx,params,raw in db.execute("SELECT kind,operation,actor,flow,idx,params_json,raw_json FROM node WHERE kind IS NOT NULL ORDER BY kind,operation,flow,idx"):
        r=records.setdefault((kind,name),{"kind":kind,"name":name,"calls":0,"actors":Counter(),"flows":set(),"params":defaultdict(Counter),"case_values":Counter(),"shapes":Counter()})
        r["calls"]+=1; r["actors"][actor]+=1; r["flows"].add(flow)
        p=json.loads(params)
        r["shapes"][tuple(sorted(p))]+=1
        for k,v in p.items(): r["params"][k][tag(v)]+=1
        for c in json.loads(raw).get("cases",[]): r["case_values"][c["value"]]+=1
    declared=set(db.execute("SELECT DISTINCT kind,name FROM declaration"))
    summary=Counter()
    catalog=[]
    rows=[]
    for key,r in sorted(records.items()):
        params=[]
        safe=[]
        for name,c in sorted(r["params"].items()):
            observed=sum(c.values())
            uniform=len(c)==1 and next(iter(c)) in SCALARS
            required=observed==r["calls"]
            # Strings can include serialized Argument subclasses or nonfinite floats.
            # Do not assign str from JSON alone. Also reject unsafe CSV grammar.
            chosen=next(iter(c)) if uniform and required and next(iter(c))!="str" and not any(x in name for x in ":;<>") else None
            if chosen: safe.append(f"{name}:{chosen}")
            params.append({"name":name,"present":observed,"absent":r["calls"]-observed,"types":dict(c),"candidate":chosen})
            summary["parameter_names"]+=1
            summary["mixed_type_parameters"]+=len(c)>1
            summary["optional_observed_parameters"]+=not required
            summary["candidate_parameters"]+=chosen is not None
        # Only emit CSV rows where every observed call has the same parameter keys,
        # and every key has a conservative scalar candidate. Otherwise let upstream infer.
        eligible=len(r["shapes"])==1 and len(safe)==len(params)
        # Upstream Type(intN) represents cardinality, not a native return type.
        # Use observed lower bound only as experimental tool hint, never bool/enum.
        ret=""
        if r["kind"]=="query":
            if not r["case_values"] or min(r["case_values"])<0 or max(r["case_values"])>4095:
                eligible=False
            else: ret="int"+str(max(2,max(r["case_values"])+1))
        if eligible:
            rows.append([r["kind"].title(),r["name"],";".join(safe),ret,"","",""])
        summary["eligible_csv_operations"]+=eligible
        catalog.append({"kind":r["kind"],"name":r["name"],"calls":r["calls"],"actors":dict(r["actors"]),"flows":len(r["flows"]),"parameters":params,"observed_switch_values":dict(sorted(r["case_values"].items())),"parameter_shapes":[{"keys":list(k),"count":v} for k,v in sorted(r["shapes"].items())],"csv_candidate":eligible})
    summary.update({"operations":len(records),"observed_calls":sum(r["calls"] for r in records.values()),"declared_operations":len(declared),"declared_without_calls":len(declared-set(records))})
    dump(out/"observations.json",catalog)
    dump(out/"unused_declarations.json",sorted(declared-set(records)))
    with (out/"functions.candidate.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(HEADERS);w.writerows(rows)
    extras=[]
    for f,e,d,t,x in db.execute("SELECT flow,entry,declared_json,transitive_json,extra_json FROM dependency_audit WHERE extra_json!='[]' ORDER BY flow,entry"):
        extras.append({"flow":f,"entry":e,"declared":json.loads(d),"static_closure":json.loads(t),"extra":json.loads(x)})
    dump(out/"dependency_extras.json",extras)
    summary["extra_dependency_entries"]=len(extras)
    report={"schema":"acnh303-eventflow-observed-types-v1","counts":dict(summary),"native_signature_verified":False,"candidate_csv_sha256":hashlib.sha256((out/"functions.candidate.csv").read_bytes()).hexdigest()}
    dump(out/"summary.json",report)
    print(json.dumps(report,indent=2))
    return report

def experiment(root,tool,out,functions):
    source=root/"e10617820db06889e1638499478da0de_NCA/1/EventFlow"
    rows=[]
    for p in sorted(source.rglob("*.bfevfl")):
        target=out/"decompiled"/p.relative_to(source).parent
        target.mkdir(parents=True,exist_ok=True)
        expected=target/(p.stem+".evfl.txt")
        try:
            r=subprocess.run([sys.executable,str(tool.resolve()/"main.py"),"--functions",str(functions.resolve()),"--out-dir",str(target.resolve()),str(p.resolve())],cwd=tool,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=45)
            ok=r.returncode==0 and expected.is_file() and expected.stat().st_size>0
            row={"source":p.relative_to(source).as_posix(),"ok":ok,"returncode":r.returncode}
            # A zero returncode does not prove losslessness. Preserve warnings.
            if r.stderr: row["stderr_tail"]=r.stderr[-3000:]
        except (OSError,subprocess.TimeoutExpired) as exc:
            ok=False;row={"source":p.relative_to(source).as_posix(),"ok":False,"error":str(exc)}
        rows.append(row)
    report={"sources":len(rows),"ok":sum(r["ok"] for r in rows),"failed":sum(not r["ok"] for r in rows),"semantic_roundtrip_verified":False,"files":rows}
    dump(out/"candidate_decompile.json",report)
    print("CANDIDATE_DECOMPILE",json.dumps({k:v for k,v in report.items() if k!="files"}))
    # Experimental failures are retained; do not promote candidate text as authoritative.

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,default=Path("artifacts/eventflow-core/eventflow.sqlite3"))
    p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-types"))
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--decompiler",type=Path)
    a=p.parse_args()
    if a.out.exists() and any(a.out.iterdir()): p.error("output must be empty")
    with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        observe(db,a.out)
    if a.decompiler: experiment(a.root,a.decompiler,a.out,a.out/"functions.candidate.csv")
