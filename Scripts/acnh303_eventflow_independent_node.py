#!/usr/bin/env python3
"""Build detached v3 events from explicit typed plans, without template node bytes."""
from __future__ import annotations
import argparse,copy,json,math,struct
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_metadata_audit import metadata
from acnh303_eventflow_container_edit import pascal,key,undo
from acnh303_eventflow_dic import build,serialize,lookup
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_node_builder import index16
from acnh303_eventflow_actor_builder import primary_names,make_catalog
from acnh303_eventflow_transactions import exact_json,scalar_bytes,scalar_value,write_new

KINDS={"ActionEvent":0,"SwitchEvent":1,"ForkEvent":2,"JoinEvent":3,"SubFlowEvent":4}

def declarations(actor,kind):
    require(kind in ("action","query"),"invalid declaration kind")
    return actor["actions" if kind=="action" else "queries"]

def parallel_indices(op,kinds,index):
    join=index16(op["join"],len(kinds))
    require(kinds[join]=="JoinEvent","fork join must reference JoinEvent")
    forks=op["forks"];require(isinstance(forks,list) and 0<len(forks)<=65535,"fork count")
    targets=[index16(x,len(kinds)) for x in forks]
    require(index not in targets,"direct self fork")
    return join,targets

def normalize_params(params):
    require(isinstance(params,list) and len(params)<=65535,"parameter count")
    seen=set();out=[]
    for p in params:
        k=key(p["key"]);t=p["tag"];v=p["value"]
        require(k not in seen and type(t)==int and t in (0,2,3,4,5,12),"duplicate key/unsupported tag")
        seen.add(k)
        if t in (2,3,4):
            bits=scalar_bytes(t,v);v=scalar_value(t,bits)
        elif t in (0,5):pascal(v);bits=None
        else:
            require(type(v)==dict and set(v)=={"name","sub_name"},"actor identifier")
            pascal(v["name"]);pascal(v["sub_name"]);bits=None
        out.append({"key":k,"tag":t,"value":v,"bits":bits})
    return out

def shape(params):return tuple(sorted((p["key"],p["tag"]) for p in params))

def evidence(data,g,raw,catalog):
    require(catalog.get("schema")=="acnh-eventflow-observed-declarations-v1","catalog schema")
    sig=defaultdict(set);cases=defaultdict(set);sub=defaultdict(set)
    for x in catalog["signatures"]:
        for s in x["shapes"]:sig[(x["actor"],x["kind"],x["operation"])].add(shape(s["parameters"]))
    prim=primary_names(data,g);ids={a["identifier"]:prim[i] for i,a in enumerate(g["actors"])}
    ps=defaultdict(list)
    for r in raw:
        if r["owner"]!="actor":ps[r["index"]].append(r)
    for e in g["events"]:
        if e["type"]=="SwitchEvent":cases[(ids[e["actor"]],"query",e["query"])].update(c["value"] for c in e["cases"])
        if e["type"]=="SubFlowEvent":sub[(e["flowchart"],e["entrypoint"])].add(shape(ps[e["index"]]))
    return sig,cases,sub,prim

def append(data,plan,catalog):
    require(plan.get("schema")=="acnh-eventflow-independent-node-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    r=Reader(data);g=parse_evfl(data);raw=r.read(g);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown pointers")
    sig,domains,sub,prim=evidence(data,g,raw,catalog)
    f=r.ptr(r.ptr(40));ep=r.ptr(f+48);n=len(g["events"])
    ops=plan["nodes"];require(isinstance(ops,list) and 0<len(ops)<=1000 and n+len(ops)<=65535,"node count")
    total=n+len(ops);ps=sem["string_pool"]["offset"];pe=sem["string_pool"]["end"];rp=ir["relt_offset"]
    original=dict(ir["slots"]);slots=dict(original);fresh={};oldrefs=set();strings={}
    require(all(p<ps for p in original),"pointer storage in STR")
    require(original.get(f+48)==ep and (not ep or sum(v==ep for v in original.values())==1),"shared event array")
    body=bytearray(data[:ps])
    def alloc(b,align=8):
        body.extend(bytes((-len(body))%align));p=len(body);body.extend(b);return p
    def ptr(p,v,old=False):
        fresh[p]=v
        if old:oldrefs.add(p)
    def strptr(p,s):
        pascal(s);strings[p]=s
    def container(params):
        if not params:return 0
        c=alloc(struct.pack("<BBHIQ",1,0,len(params),0,0)+bytes(8*len(params)))
        tree=build([p["key"] for p in params])
        d=alloc(serialize(tree,{x["name"]:0 for x in tree}));ptr(c+8,d)
        for i,x in enumerate(tree):
            require(lookup(tree,x["name"])==i,"DIC lookup")
            strptr(d+16+16*i,x["name"])
        for i,x in enumerate(params):
            t=x["tag"];v=x["value"];count=2 if t==12 else 1
            a=alloc(struct.pack("<BBHIQ",t,0,count,0,0)+(x["bits"] if t in (2,3,4) else bytes(8*count)))
            ptr(c+16+8*i,a)
            if t in (0,5):ptr(a+16,alloc(pascal(v),2))
            if t==12:
                ptr(a+16,alloc(pascal(v["name"]),2));ptr(a+24,alloc(pascal(v["sub_name"]),2))
        return c
    ne=alloc(r.raw(ep,40*n)+bytes(40*len(ops)))
    for p,v in original.items():
        if ep and ep<=p<ep+40*n:
            require(p+8<=ep+40*n,"event pointer bounds")
            slots.pop(p);ptr(ne+p-ep,v,True)
    slots.pop(f+48);ptr(f+48,ne)
    expected=copy.deepcopy(g);names={e["name"] for e in g["events"]};added=[]
    kinds=[e["type"] for e in g["events"]]+[op["type"] for op in ops]
    for j,op in enumerate(ops):
        t=op["type"];require(t in KINDS,"unsupported event kind")
        name=op["name"];require(type(name)==str and name and name not in names,"duplicate/empty event name")
        names.add(name);q=ne+40*(n+j);strptr(q,name)
        body[q+8]=KINDS[t]
        params=normalize_params(op.get("params",[]));sh=shape(params)
        obj={"index":n+j,"name":name,"type":t,"params":{p["key"]:p["value"] for p in params}}
        if t in ("ActionEvent","SwitchEvent"):
            i=op["actor"];index16(i,len(g["actors"]));a=g["actors"][i]
            k="action" if t=="ActionEvent" else "query";decl=declarations(a,k);operation=op["operation"]
            require(operation in decl and decl.count(operation)==1,"unknown/ambiguous declared operation")
            require(sh in sig[(prim[i],k,operation)],"parameter shape not observed")
            struct.pack_into("<HH",body,q+12,i,decl.index(operation))
            obj.update(actor=a["identifier"]);obj[k]=operation
            if t=="SwitchEvent":
                require("next" not in op,"switch has no next")
                cs=op["cases"];require(isinstance(cs,list) and len(cs)<=65535,"case count")
                mapping={}
                for x in cs:
                    v=x["value"];require(type(v)==int and 0<=v<=0xffffffff and v not in mapping,"invalid case")
                    require(v in domains[(prim[i],k,operation)],"case not observed in source")
                    mapping[v]=index16(x["target"],total)
                struct.pack_into("<H",body,q+10,len(mapping))
                cp=alloc(b"".join(struct.pack("<IHH",v,d,0) for v,d in sorted(mapping.items()))) if mapping else 0
                ptr(q+24,cp)
                obj["cases"]=[{"value":v,"target":d} for v,d in sorted(mapping.items())]
            else:
                require("cases" not in op,"action has no cases")
                target=op.get("next");struct.pack_into("<H",body,q+10,index16(target,total,True));obj["next"]=target
        elif t=="ForkEvent":
            require(not params and "next" not in op and "cases" not in op,"invalid fork fields")
            join,targets=parallel_indices(op,kinds,n+j)
            struct.pack_into("<HHH",body,q+10,len(targets),join,0)
            ptr(q+16,alloc(b"".join(struct.pack("<H",v) for v in targets)))
            obj.pop("params");obj.update(join=join,forks=targets)
        elif t=="JoinEvent":
            require(not params and "cases" not in op,"invalid join fields")
            target=op.get("next");struct.pack_into("<H",body,q+10,index16(target,total,True))
            obj.pop("params");obj["next"]=target
        else:
            require("cases" not in op,"subflow has no cases")
            flow=op["flowchart"];entry=op["entrypoint"]
            require(type(flow)==str and type(entry)==str and bool(entry),"invalid subflow target")
            require(sh in sub[(flow,entry)],"subflow target/shape not observed in source")
            if not flow or flow==g["flowchart_name"]:require(entry in {e["name"] for e in g["entrypoints"]},"missing local entry")
            strptr(q+24,flow);strptr(q+32,entry)
            target=op.get("next");struct.pack_into("<H",body,q+10,index16(target,total,True))
            obj.update(flowchart=flow,entrypoint=entry,next=target)
        c=container(params)
        if c:ptr(q+16,c)
        expected["events"].append(obj)
        added.extend((t,n+j,p["key"],p["tag"],p["value"]) for p in params)
    expected["event_count"]=total
    body.extend(bytes((-len(body))%8));nps=len(body);delta=nps-ps
    existing={s:p for p,s in sem["string_pool"]["records"]}
    require(len(existing)==len(sem["string_pool"]["records"]) and "" in existing,"invalid STR")
    offsets={s:p+delta for s,p in existing.items()};extra=bytearray();new_count=0
    for s in sorted(set(strings.values())-set(offsets)):
        offsets[s]=pe+delta+len(extra);extra.extend(pascal(s));extra.extend(bytes((-len(extra))%2));new_count+=1
    extra.extend(bytes((-len(extra))%8))
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"pointer outside STR");return v+delta
    combined={p:move(v) for p,v in slots.items()}
    require(not set(combined)&(set(fresh)|set(strings)) and not set(fresh)&set(strings),"pointer collision")
    combined.update({p:move(v) if p in oldrefs else v for p,v in fresh.items()})
    combined.update({p:offsets[s] for p,s in strings.items()})
    for p,v in combined.items():struct.pack_into("<Q",body,p,v)
    pb=bytearray(data[ps:pe]);struct.pack_into("<I",pb,16,len(existing)+new_count-1)
    body.extend(pb+extra+data[pe:rp]);nrp=len(body);require(nrp%8==0,"RELT alignment")
    struct.pack_into("<H",body,f+22,total);struct.pack_into("<I",body,f+4,nps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta+len(extra),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    ng=parse_evfl(result);require(exact_json(ng,expected),"unexpected graph change")
    nr=Reader(result).read(ng)
    def typed(rs):return sorted((x["owner"],x["index"],x["key"],x["tag"],x["value"]) for x in rs)
    require(exact_json(typed(nr),sorted(typed(raw)+added)),"typed parameter mismatch")
    m=metadata(data,g);nm=metadata(result,ng)
    require(m["entries"]==nm["entries"],"entry metadata changed")
    def bind(a):return {k:v for k,v in a.items() if k!="header_hex"}
    require([bind(a) for a in m["actors"]]==[bind(a) for a in nm["actors"]],"actor binding changed")
    require(dict(extract(result)["slots"])==combined,"relocation mismatch")
    ns=audit(result);require(not ns["unknown"] and not ns["unregistered_nonzero"],"unknown pointer")
    patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8]),f+22:encode(data[f+22:f+24])}
    for p in original:
        if result[p:p+8]!=data[p:p+8]:patches[p]=encode(data[p:p+8])
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":nps,"extra_length":len(extra),
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "created":[{"index":n+j,"type":op["type"],"name":op["name"]} for j,op in enumerate(ops)]}
    require(undo(result,receipt)==data,"rollback mismatch")
    return result,receipt

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);paths=sorted((root/ROM).rglob("*.bfevfl"));catalog=make_catalog(paths)
    counts=Counter();files=[]
    for p in paths:
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data);raw=Reader(data).read(g);by=defaultdict(list)
            for x in raw:
                if x["owner"]!="actor":by[x["index"]].append({k:x[k] for k in ("key","tag","value")})
            names={e["name"] for e in g["events"]};actors={a["identifier"]:i for i,a in enumerate(g["actors"])}
            ops=[];selected=set()
            for e in g["events"]:
                t=e["type"]
                if t not in KINDS or t in selected:continue
                pars=by[e["index"]]
                try:normalize_params(pars)
                except (ValueError,OverflowError,struct.error):continue
                name="__EVFL_Independent_"+t
                while name in names:name+="_"
                names.add(name);op={"type":t,"name":name,"params":pars}
                if t=="ActionEvent":op.update(actor=actors[e["actor"]],operation=e["action"],next=None)
                elif t=="SwitchEvent":op.update(actor=actors[e["actor"]],operation=e["query"],cases=e["cases"])
                elif t=="SubFlowEvent":op.update(flowchart=e["flowchart"],entrypoint=e["entrypoint"],next=None)
                elif t=="ForkEvent":op.update(join=e["join"],forks=e["forks"])
                elif t=="JoinEvent":op.update(next=None)
                ops.append(op);selected.add(t)
            if not ops:row["status"]="skipped";counts["skipped"]+=1;continue
            # Exercise the new-index forward reference in a detached Fork/Join pair.
            # Use original observed branch targets; no claim about execution semantics.
            fork=next((e for e in g["events"] if e["type"]=="ForkEvent"),None)
            if fork:
                j=len(g["events"])+len(ops)
                def unique(name):
                    while name in names:name+="_"
                    names.add(name);return name
                ops.extend([{"type":"ForkEvent","name":unique("__EVFL_ParallelFork"),"join":j+1,"forks":fork["forks"]},{"type":"JoinEvent","name":unique("__EVFL_ParallelJoin"),"next":None}])
            result,receipt=append(data,{"schema":"acnh-eventflow-independent-node-plan-v1","source_sha256":digest(data),"nodes":ops},catalog)
            require(undo(result,receipt)==data,"reverse")
            counts["ok"]+=1;counts["nodes"]+=len(ops);counts["parameters"]+=sum(len(o.get("params",[])) for o in ops)
            for o in ops:
                counts[o["type"]]+=1
                for x in o.get("params",[]):counts["tag_"+str(x["tag"])]+=1
            counts["new_fork_join_pairs"]+=bool(fork)
            row.update(status="ok",created=receipt["created"],original_sha256=digest(data),modified_sha256=digest(result))
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-independent-node-v2","sources":len(files),"counts":dict(counts),"native_abi_verified":False,"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and not counts["failed"],"independent node corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-independent-node"))
    q=sub.add_parser("append");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--catalog",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="append":
        require(len({a.input.resolve(),a.plan.resolve(),a.catalog.resolve(),a.output.resolve(),a.receipt.resolve()})==5,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=append(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")),json.loads(a.catalog.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
