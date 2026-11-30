#!/usr/bin/env python3
"""Audit V1.6 original/recompiled EntryPoint and Actor metadata, and graph differences."""
from __future__ import annotations
import argparse, json, struct, hashlib
from collections import Counter, defaultdict
from pathlib import Path
from acnh303_eventflow_raw_types import Reader, ROM, require
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_roundtrip import labels, outgoing, compare

def metadata(raw,g):
    r=Reader(raw)
    f=r.ptr(r.ptr(40)); ap=r.ptr(f+40); ip=r.ptr(f+64)
    names=r.dictionary(r.ptr(f+56))
    require(names==[e["name"] for e in g["entrypoints"]],"entry dictionary mismatch")
    entries={}
    for i,name in enumerate(names):
        p=ip+32*i
        sp,dp,vp=(r.ptr(p+x) for x in (0,8,16))
        sc,vc,start,pad=(r.num(p+x,2) for x in (24,26,28,30))
        require((None if start==65535 else start)==g["entrypoints"][i]["main_event"],"entry index mismatch")
        sub=[r.num(sp+2*j,2) for j in range(sc)]
        require(all(j<len(g["events"]) and g["events"][j]["type"]=="SubFlowEvent" for j in sub),"subflow index invalid")
        if vc:
            require(dp and vp,"missing vardef pointers")
            keys=r.dictionary(dp);require(len(keys)==vc,"vardef count")
        else: keys=[]
        variables={}
        for j,key in enumerate(keys):
            q=vp+16*j
            data=r.raw(q,16);n=r.num(q+8,2);t=r.num(q+10,2)
            require(n==1 and t in (2,3,4),"unsupported vardef")
            # Compare the actual stored value bits separately from padding.
            v=int.from_bytes(data[:4],"little")
            variables[key]={"tag":t,"value_bits":data[:4].hex(),"raw_hex":data.hex(),
                            "semantic":bool(v) if t==3 else int.from_bytes(data[:4],"little",signed=True) if t==2 else data[:4].hex()}
        # Event indices cannot be compared directly across renumbering.
        sub_targets=sorted((g["events"][j].get("flowchart") or "",g["events"][j]["entrypoint"]) for j in sub)
        entries[name]={"index":i,"offset":p,"subflow_indices":sub,"subflow_targets":sub_targets,"variables":variables,"reserved":pad,
                       "pointers":[sp,dp,vp],"header_hex":r.raw(p,32).hex()}
    actors=[]
    for i,a in enumerate(g["actors"]):
        p=ap+56*i
        arg=r.text(r.ptr(p+16));owner=r.num(p+52,2)
        require(owner==65535 or owner<len(names),"actor entry index invalid")
        actors.append({"identifier":a["identifier"],"index":i,"argument":arg,"entry":None if owner==65535 else names[owner],"concurrent_clips":r.num(p+54,2),"header_hex":r.raw(p,56).hex()})
    return {"entries":entries,"actors":actors}

def node_diffs(a,b):
    names=("event_type","actor","action","query","subflow_flow","subflow_entry","parameters")
    differences={}
    for k,x,y in zip(names,a,b):
        if x==y:continue
        if k!="parameters":
            differences[k]={"original":x,"compiled":y}
            continue
        keys={}
        for p in sorted(set(x)|set(y)):
            if p not in x or p not in y: keys[p]={"kind":"parameter_presence","original":x.get(p),"compiled":y.get(p)}
            elif x[p]!=y[p]:keys[p]={"kind":"parameter_tag" if x[p][0]!=y[p][0] else "parameter_value","original":x[p],"compiled":y[p]}
        differences[k]=keys
    return differences

def trace(a,ar,b,br):
    ae={e["name"]:e["main_event"] for e in a["entrypoints"]}
    be={e["name"]:e["main_event"] for e in b["entrypoints"]}
    al,bl=labels(a,ar),labels(b,br)
    rows=[]
    for name in sorted(set(ae)|set(be)):
        if name not in ae or name not in be:
            rows.append({"entry":name,"category":"entry_presence"});continue
        pending=[(ae[name],be[name],[])]
        seen=set()
        while pending:
            i,j,path=pending.pop()
            if (i,j) in seen:continue
            seen.add((i,j))
            if i is None or j is None:
                if i!=j:rows.append({"entry":name,"category":"terminal","original":i,"compiled":j,"path":path})
                continue
            changes=node_diffs(al[i],bl[j])
            if changes:
                rows.append({"entry":name,"category":"node","original":i,"compiled":j,"path":path,"changes":changes})
                continue
            ax=outgoing(a["events"][i]);bx=outgoing(b["events"][j])
            if [x[:2] for x in ax]!=[x[:2] for x in bx]:
                rows.append({"entry":name,"category":"edge","original":i,"compiled":j,"path":path,"original_edges":ax,"compiled_edges":bx})
                continue
            pending.extend((x[2],y[2],path+[list(x[:2])]) for x,y in zip(ax,bx))
    return rows

def meta_compare(a,b):
    out=[]
    for name in sorted(set(a["entries"])|set(b["entries"])):
        x=a["entries"].get(name);y=b["entries"].get(name)
        if x is None or y is None:
            out.append({"category":"entry_presence","entry":name});continue
        for key in sorted(set(x["variables"])|set(y["variables"])):
            u=x["variables"].get(key);v=y["variables"].get(key)
            if u is None or v is None or (u["tag"],u["semantic"])!=(v["tag"],v["semantic"]):
                out.append({"category":"vardef_semantic","entry":name,"key":key,"original":u,"compiled":v})
            elif u["raw_hex"]!=v["raw_hex"]:
                out.append({"category":"vardef_encoding","entry":name,"key":key,"original":u,"compiled":v})
        if x["subflow_targets"]!=y["subflow_targets"]:
            out.append({"category":"entry_subflow_targets","entry":name,"original":x["subflow_targets"],"compiled":y["subflow_targets"]})
        if x["reserved"]!=y["reserved"]:out.append({"category":"entry_reserved","entry":name})
    # Only binding-related actors; preserve multiplicity and compare resolved entry names.
    def bindings(m):
        return sorted((x["identifier"],x["argument"],x["entry"] or "",x["concurrent_clips"]) for x in m["actors"] if x["argument"] or x["entry"] is not None)
    if bindings(a)!=bindings(b):
        out.append({"category":"dynamic_actor_binding","original":bindings(a),"compiled":bindings(b)})
    return out

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    report=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(report["sources"]==875 and report["counts"]["compile_ok"]==875,"expected V1.6 full corpus")
    counts=Counter();graph_categories=Counter();meta_categories=Counter();types=Counter();files=[]
    with (out/"original_metadata.jsonl").open("w",encoding="utf-8") as rawout, (out/"differences.jsonl").open("w",encoding="utf-8") as difout:
        for row in report["files"]:
            rel=Path(row["source"])
            require(not rel.is_absolute() and ".." not in rel.parts,"unsafe path")
            p=root/ROM/rel; q=baseline/"files"/rel.with_suffix("")/rel.name
            a=p.read_bytes();b=q.read_bytes();ag=parse_evfl(a);bg=parse_evfl(b)
            ar=Reader(a).read(ag);br=Reader(b).read(bg)
            am=metadata(a,ag);bm=metadata(b,bg)
            strict=compare(ag,ar,bg,br)
            require(strict["equal"]==row["strict_graph"]["equal"],"baseline comparison changed")
            gd=trace(ag,ar,bg,br);md=meta_compare(am,bm)
            require(bool(gd)==(not strict["equal"]),"trace disagreement")
            counts["files"]+=1;counts["strict_equal"]+=strict["equal"];counts["metadata_equal"]+=not md
            counts["strict_and_metadata_equal"]+=strict["equal"] and not md
            counts["original_entries"]+=len(am["entries"])
            counts["original_entries_with_vardefs"]+=sum(bool(e["variables"]) for e in am["entries"].values())
            counts["original_dynamic_actors"]+=sum(bool(x["argument"]) for x in am["actors"])
            for e in am["entries"].values():
                for v in e["variables"].values():types[str(v["tag"])]+=1
            cat=set()
            for d in gd:
                if d["category"]!="node":cat.add(d["category"]);continue
                for k,v in d["changes"].items():
                    if k=="parameters":cat.update(x["kind"] for x in v.values())
                    else:cat.add(k)
            graph_categories.update(cat)
            meta_categories.update(set(d["category"] for d in md))
            f={"source":row["source"],"original_sha256":hashlib.sha256(a).hexdigest(),"compiled_sha256":hashlib.sha256(b).hexdigest(),"strict_equal":strict["equal"],"graph_categories":sorted(cat),"metadata_categories":sorted(set(d["category"] for d in md))}
            files.append(f)
            rawout.write(json.dumps({"source":row["source"],**am},ensure_ascii=False)+"\n")
            if gd or md:difout.write(json.dumps({"source":row["source"],"graph":gd,"metadata":md},ensure_ascii=False)+"\n")
    require(counts["files"]==875 and counts["strict_equal"]==595,"V1.6 reproduction mismatch")
    result={"schema":"acnh303-eventflow-metadata-audit-v1","counts":dict(counts),"original_vardef_tags":dict(types),"graph_categories_files_nonexclusive":dict(graph_categories),"metadata_categories_files_nonexclusive":dict(meta_categories),"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="files"},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-metadata-audit"));a=p.parse_args();run(a.root,a.baseline,a.out)
