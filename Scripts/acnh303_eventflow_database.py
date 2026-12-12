#!/usr/bin/env python3
"""Build an indexed SQLite research database from verified EventFlowCore artifacts."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

def load(p):
    return json.loads(p.read_text(encoding="utf-8"))

def enc(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)

def targets(node):
    if node["type"] == "SwitchEvent":
        return [("case", str(c["value"]), c["target"]) for c in node["cases"]]
    if node["type"] == "ForkEvent":
        return [("fork", str(i), x) for i,x in enumerate(node["forks"])] + [("join-reference","",node["join"])]
    return [("next","",node["next"])] if "next" in node else []

def local_reach(graph, start):
    seen = set()
    pending = [start]
    while pending:
        n = pending.pop()
        if n is None or n in seen:
            continue
        if not isinstance(n,int) or not 0 <= n < len(graph):
            raise ValueError("invalid event index")
        seen.add(n)
        pending.extend(t for kind,_,t in targets(graph[n]) if kind != "join-reference")
    return seen

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE flow(name TEXT PRIMARY KEY,source TEXT NOT NULL UNIQUE,sha256 TEXT NOT NULL,size INTEGER NOT NULL);
CREATE TABLE node(flow TEXT REFERENCES flow(name),idx INTEGER,type TEXT NOT NULL,name TEXT NOT NULL,actor TEXT,kind TEXT,operation TEXT,params_json TEXT NOT NULL,raw_json TEXT NOT NULL,PRIMARY KEY(flow,idx));
CREATE TABLE entry(flow TEXT REFERENCES flow(name),name TEXT,start INTEGER,raw_json TEXT NOT NULL,PRIMARY KEY(flow,name),FOREIGN KEY(flow,start) REFERENCES node(flow,idx));
CREATE TABLE actor(flow TEXT REFERENCES flow(name),ordinal INTEGER,identifier TEXT,raw_json TEXT NOT NULL,PRIMARY KEY(flow,ordinal));
CREATE TABLE declaration(flow TEXT,actor_ordinal INTEGER,kind TEXT,ordinal INTEGER,name TEXT,PRIMARY KEY(flow,actor_ordinal,kind,ordinal),FOREIGN KEY(flow,actor_ordinal) REFERENCES actor(flow,ordinal));
CREATE TABLE edge(flow TEXT,src INTEGER,ordinal INTEGER,kind TEXT,label TEXT,dst INTEGER,PRIMARY KEY(flow,src,ordinal),FOREIGN KEY(flow,src) REFERENCES node(flow,idx),FOREIGN KEY(flow,dst) REFERENCES node(flow,idx));
CREATE TABLE subflow(flow TEXT,idx INTEGER,target_flow TEXT,target_entry TEXT,PRIMARY KEY(flow,idx),FOREIGN KEY(flow,idx) REFERENCES node(flow,idx),FOREIGN KEY(target_flow,target_entry) REFERENCES entry(flow,name));
CREATE TABLE binding(kind TEXT,ordinal INTEGER,alias TEXT,target TEXT,PRIMARY KEY(kind,ordinal));
CREATE TABLE product_entry(flow TEXT,entry TEXT,raw_json TEXT NOT NULL,PRIMARY KEY(flow,entry),FOREIGN KEY(flow,entry) REFERENCES entry(flow,name));
CREATE TABLE product_dependency(flow TEXT,entry TEXT,ordinal INTEGER,target_flow TEXT REFERENCES flow(name),PRIMARY KEY(flow,entry,ordinal),FOREIGN KEY(flow,entry) REFERENCES product_entry(flow,entry));
CREATE TABLE reachable_node(flow TEXT,entry TEXT,idx INTEGER,PRIMARY KEY(flow,entry,idx),FOREIGN KEY(flow,entry) REFERENCES entry(flow,name),FOREIGN KEY(flow,idx) REFERENCES node(flow,idx));
CREATE TABLE entry_call(flow TEXT,entry TEXT,idx INTEGER,target_flow TEXT,target_entry TEXT,PRIMARY KEY(flow,entry,idx),FOREIGN KEY(flow,entry) REFERENCES entry(flow,name),FOREIGN KEY(flow,idx) REFERENCES subflow(flow,idx),FOREIGN KEY(target_flow,target_entry) REFERENCES entry(flow,name));
CREATE TABLE dependency_audit(flow TEXT,entry TEXT,declared_json TEXT,direct_json TEXT,transitive_json TEXT,missing_json TEXT,extra_json TEXT,PRIMARY KEY(flow,entry),FOREIGN KEY(flow,entry) REFERENCES entry(flow,name));
CREATE INDEX node_operation ON node(kind,operation,actor);
CREATE INDEX subflow_target ON subflow(target_flow,target_entry);
CREATE INDEX binding_alias ON binding(kind,alias);
CREATE INDEX binding_target ON binding(kind,target);
CREATE INDEX dependency_target ON product_dependency(target_flow);
CREATE VIEW operation_usage AS SELECT kind,operation,actor,count(*) AS nodes,count(DISTINCT flow) AS flows FROM node WHERE kind IS NOT NULL GROUP BY kind,operation,actor;
CREATE VIEW bound_usage AS SELECT n.flow,n.idx,n.actor,n.kind,n.operation,b.ordinal,b.target FROM node n JOIN binding b ON n.kind=b.kind AND n.operation=b.alias;
"""

def build(root,out):
    manifest=load(root/"manifest.json")
    if manifest["primary_ok"] != manifest["sources"] or manifest["independent"].get("ok") != manifest["flowcharts"]:
        raise ValueError("input corpus not fully verified")
    if manifest["subflow_resolution"].get("resolved",0) != sum(manifest["subflow_resolution"].values()):
        raise ValueError("unresolved subflow")
    graphs={}
    rows={r["flowchart"]:r for r in manifest["files"] if "flowchart" in r}
    for p in sorted((root/"graphs").rglob("*.json")):
        g=load(p)
        name=g["flowchart_name"]
        if name in graphs or name not in rows:
            raise ValueError("duplicate or unknown graph")
        graphs[name]=g
    if len(graphs)!=manifest["flowcharts"]:
        raise ValueError("graph count")
    bind=load(root/"info/Info/BindInfo.json")["root"]
    prod=load(root/"info/Info/EventFlowInfoProduct.json")["root"]
    if out.exists():
        raise ValueError("refuse to overwrite database")
    out.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(out)
    db.executescript(SCHEMA)
    direct={}
    declared={}
    with db:
        for name,g in sorted(graphs.items()):
            r=rows[name]
            db.execute("INSERT INTO flow VALUES(?,?,?,?)",(name,r["source"],r["sha256"],r["size"]))
            for i,n in enumerate(g["events"]):
                if n["index"]!=i: raise ValueError("nonsequential node indices")
                kind=next((k for k in ("action","query") if k in n),None)
                db.execute("INSERT INTO node VALUES(?,?,?,?,?,?,?,?,?)",(name,i,n["type"],n["name"],n.get("actor"),kind,n.get(kind),enc(n.get("params",{})),enc(n)))
            for e in g["entrypoints"]:
                db.execute("INSERT INTO entry VALUES(?,?,?,?)",(name,e["name"],e["main_event"],enc(e)))
            for i,a in enumerate(g["actors"]):
                db.execute("INSERT INTO actor VALUES(?,?,?,?)",(name,i,a["identifier"],enc(a)))
                for k in ("action","query"):
                    for j,op in enumerate(a["actions" if k=="action" else "queries"]):
                        db.execute("INSERT INTO declaration VALUES(?,?,?,?,?)",(name,i,k,j,op))
        for name,g in sorted(graphs.items()):
            for n in g["events"]:
                i=n["index"]
                for j,(kind,label,t) in enumerate(targets(n)):
                    db.execute("INSERT INTO edge VALUES(?,?,?,?,?,?)",(name,i,j,kind,label,t))
                if n["type"]=="SubFlowEvent":
                    db.execute("INSERT INTO subflow VALUES(?,?,?,?)",(name,i,n["flowchart"] or name,n["entrypoint"]))
            for e in g["entrypoints"]:
                key=(name,e["name"])
                seen=local_reach(g["events"],e["main_event"])
                db.executemany("INSERT INTO reachable_node VALUES(?,?,?)",[(name,e["name"],i) for i in sorted(seen)])
                calls=set()
                for i in sorted(seen):
                    n=g["events"][i]
                    if n["type"]=="SubFlowEvent":
                        target=(n["flowchart"] or name,n["entrypoint"])
                        calls.add(target)
                        db.execute("INSERT INTO entry_call VALUES(?,?,?,?,?)",(*key,i,*target))
                direct[key]=calls
        for k,field in (("action","ActionBindData"),("query","QueryBindData")):
            for i,r in enumerate(bind[field]):
                db.execute("INSERT INTO binding VALUES(?,?,?,?)",(k,i,r["Key"],r["Value"]))
        for flow,entries in sorted(prod.items()):
            for name,v in sorted(entries.items()):
                key=(flow,name)
                if v==[]:
                    deps=[]
                elif isinstance(v,dict) and set(v)=={"subfile"} and isinstance(v["subfile"],list):
                    deps=v["subfile"]
                else: raise ValueError("unknown product entry shape")
                db.execute("INSERT INTO product_entry VALUES(?,?,?)",(*key,enc(v)))
                db.executemany("INSERT INTO product_dependency VALUES(?,?,?,?)",[(*key,i,t) for i,t in enumerate(deps)])
                declared[key]=set(deps)
        if set(direct)!=set(declared):
            raise ValueError("entry catalog mismatch")
        audit=Counter()
        for key,deps in sorted(declared.items()):
            immediate={f for f,e in direct[key] if f!=key[0]}
            seen=set()
            pending=list(direct[key])
            while pending:
                target=pending.pop()
                if target in seen: continue
                seen.add(target)
                pending.extend(direct[target]-seen)
            closure={f for f,e in seen if f!=key[0]}
            missing=closure-deps
            extra=deps-closure
            audit["exact" if not missing and not extra else "different"]+=1
            audit["entries_missing"]+=bool(missing)
            audit["entries_extra"]+=bool(extra)
            db.execute("INSERT INTO dependency_audit VALUES(?,?,?,?,?,?,?)",(*key,*[enc(sorted(s)) for s in (deps,immediate,closure,missing,extra)]))
    counts={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("flow","node","entry","actor","declaration","edge","subflow","binding","product_entry","product_dependency","reachable_node","entry_call","bound_usage","operation_usage")}
    if counts["node"]!=manifest["events"] or counts["entry"]!=manifest["entrypoints"] or counts["subflow"]!=manifest["subflow_resolution"]["resolved"]:
        raise ValueError("database count mismatch")
    duplicates=db.execute("SELECT kind,alias,target,count(*) FROM binding GROUP BY kind,alias,target HAVING count(*)>1 ORDER BY kind,alias,target").fetchall()
    integrity=db.execute("PRAGMA integrity_check").fetchone()[0]
    foreign=db.execute("PRAGMA foreign_key_check").fetchall()
    db.close()
    if integrity!="ok" or foreign: raise ValueError("database integrity failed")
    summary={"schema":"acnh303-eventflow-db-v1","counts":counts,"duplicate_bindings":duplicates,"dependency_audit":dict(audit),"integrity":integrity,"foreign_key_errors":len(foreign),"runtime_verified":False}
    out.with_suffix(".summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return summary

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--input",type=Path,default=Path("artifacts/eventflow-core"))
    p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-core/eventflow.sqlite3"))
    a=p.parse_args()
    build(a.input,a.out)
