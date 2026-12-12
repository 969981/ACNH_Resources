#!/usr/bin/env python3
"""Experimental original -> typed source -> compiler -> original graph comparison."""
from __future__ import annotations
import argparse,csv,json,subprocess,sys
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM
from acnh303_asset_batch import parse_evfl

PREFIX={"action":"EventFlowAction","query":"EventFlowQuery"}
HEADERS=("Type","Name","Parameters","Return","ConversionKey","Conversion","NegatedConversion","ParseType","ParseRule")
SCALAR={"Bool":"bool","Int":"int","Float":"float","String":"str"}

def signatures(g,raw):
    params=defaultdict(dict)
    for r in raw:
        if r["owner"] in ("ActionEvent","SwitchEvent"):
            params[r["index"]][r["key"]]=r["type"]
    ops=defaultdict(list)
    for e in g["events"]:
        for k in PREFIX:
            if k in e: ops[k,e[k]].append(e)
    rows=[]; omitted=[]
    for (k,n),events in sorted(ops.items()):
        prefix=PREFIX[k]
        if not n.startswith(prefix) or len(n)==len(prefix):
            omitted.append([k,n,"prefix"]);continue
        sets={tuple(sorted(e.get("params",{}))) for e in events}
        if len(sets)!=1:
            omitted.append([k,n,"parameter shapes"]);continue
        keys=next(iter(sets)); p=[]
        for key in keys:
            types={params[e["index"]][key] for e in events}
            # Argument is a reference, not a native string type.
            literal=types-{"Argument"}
            typ=SCALAR.get(next(iter(literal)),"any") if len(literal)==1 else "any"
            if any(c in key for c in ":;<>"):
                p=None;break
            p.append(f"{key}:{typ}")
        if p is None:
            omitted.append([k,n,"parameter grammar"]);continue
        ret=""
        if k=="query":
            vals=[c["value"] for e in events for c in e["cases"]]
            if not vals or min(vals)<0 or max(vals)>4095:
                omitted.append([k,n,"case cardinality"]);continue
            ret="int"+str(max(2,max(vals)+1))
        short=n[len(prefix):]
        rows.append([k.title(),short,";".join(p),ret,"","","","",""])
    return rows,omitted

def writecsv(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(HEADERS);w.writerows(rows)

def payload_index(raw):
    return { (r["owner"],r["index"],r["key"]):(r["tag"],r["value"]) for r in raw }

def labels(g,raw):
    idx=payload_index(raw);out=[]
    for n in g["events"]:
        t=n["type"];i=n["index"]
        pars={k:idx[t,i,k] for k in n.get("params",{})}
        out.append((t,n.get("actor"),n.get("action"),n.get("query"),n.get("flowchart"),n.get("entrypoint"),pars))
    return out

def outgoing(n):
    t=n["type"]
    if t=="SwitchEvent": return [("case",c["value"],c["target"]) for c in sorted(n["cases"],key=lambda c:c["value"])]
    if t=="ForkEvent": return [("fork",i,v) for i,v in enumerate(n["forks"])]+[("join",0,n["join"])]
    return [("next",0,n["next"])] if "next" in n else []

def compare(a,ar,b,br):
    """Strict rooted labeled graph comparison, permitting node renumbering/duplication.
    Does not prove runtime equivalence; restructuring may fail strict comparison.
    """
    ae={e["name"]:e["main_event"] for e in a["entrypoints"]};be={e["name"]:e["main_event"] for e in b["entrypoints"]}
    if set(ae)!=set(be):
        return {"equal":False,"reason":"entry names","missing":sorted(set(ae)-set(be)),"extra":sorted(set(be)-set(ae))}
    al,bl=labels(a,ar),labels(b,br)
    pending=[(ae[k],be[k],k) for k in sorted(ae)]
    seen=set()
    while pending:
        i,j,entry=pending.pop()
        if (i,j) in seen:continue
        seen.add((i,j))
        if i is None or j is None:
            if i!=j:return {"equal":False,"reason":"terminal mismatch","entry":entry,"original":i,"compiled":j}
            continue
        if al[i]!=bl[j]:
            return {"equal":False,"reason":"node label or typed parameter mismatch","entry":entry,"original":i,"compiled":j}
        ax=outgoing(a["events"][i]);bx=outgoing(b["events"][j])
        if [x[:2] for x in ax]!=[x[:2] for x in bx]:
            return {"equal":False,"reason":"edge labels mismatch","entry":entry,"original":i,"compiled":j}
        pending.extend((x[2],y[2],entry) for x,y in zip(ax,bx))
    return {"equal":True,"paired_states":len(seen)}

def invoke(tool,args):
    try:
        p=subprocess.run([sys.executable,str(tool.resolve()/"main.py"),*map(str,args)],cwd=tool,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60)
        return {"returncode":p.returncode,"diagnostic":(p.stdout+p.stderr)[-5000:]}
    except (OSError,subprocess.TimeoutExpired) as e:return {"returncode":-1,"diagnostic":str(e)}

def run(root,out,decompiler,compiler):
    if out.exists() and any(out.iterdir()):raise ValueError("output must be empty")
    out.mkdir(parents=True,exist_ok=True)
    counts=Counter();rows=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        rel=p.relative_to(root/ROM); dest=out/"files"/rel.with_suffix("")
        dest.mkdir(parents=True,exist_ok=True)
        r={"source":rel.as_posix(),"status":"failed"}; rows.append(r)
        try:
            raw=p.read_bytes();g=parse_evfl(raw); evidence=Reader(raw).read(g)
            sig,omitted=signatures(g,evidence)
            writecsv(dest/"functions.csv",sig)
            r.update(signatures=len(sig),omitted=omitted)
            counts["signature_rows"]+=len(sig)
            counts["omitted_rows"]+=len(omitted)
            d=invoke(decompiler,["--functions",(dest/"functions.csv").resolve(),"--out-dir",dest.resolve(),p.resolve()])
            r["decompiler"]=d
            txt=dest/(p.stem+".evfl.txt")
            if d["returncode"] or not txt.is_file() or not txt.stat().st_size:
                r["status"]="decompile_failed";continue
            counts["decompile_ok"]+=1
            # Compiler uses file stem for the output flowchart name.
            src=dest/(p.stem+".evfl");txt.rename(src)
            target=dest/(p.stem+".bfevfl")
            c=invoke(compiler,["--functions",(dest/"functions.csv").resolve(),"-o",target.resolve(),src.resolve()])
            r["compiler"]=c
            if c["returncode"] or not target.is_file() or not target.stat().st_size:
                r["status"]="compile_failed";continue
            counts["compile_ok"]+=1
            compiled=target.read_bytes(); cg=parse_evfl(compiled); cr=Reader(compiled).read(cg)
            counts["reparse_ok"]+=1
            r["original_nodes"]=len(g["events"]);r["compiled_nodes"]=len(cg["events"])
            r["strict_graph"]=compare(g,evidence,cg,cr)
            r["byte_identical"]=raw==compiled
            r["status"]="strict_graph_equal" if r["strict_graph"]["equal"] else "strict_graph_different"
            # Keep compiled files only as experimental artifacts; never overwrite originals.
        except Exception as e:r["error"]=f"{type(e).__name__}: {e}"
        finally:
            counts[r["status"]]+=1
            print(r["source"],r["status"],flush=True)
    report={"schema":"acnh303-eventflow-roundtrip-v1","sources":len(rows),"counts":dict(counts),"runtime_verified":False,"entrypoint_metadata_verified":False,"files":rows}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    if not rows:raise ValueError("no source files")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-roundtrip"));p.add_argument("--decompiler",type=Path,required=True);p.add_argument("--compiler",type=Path,required=True);a=p.parse_args()
    run(a.root,a.out,a.decompiler,a.compiler)
