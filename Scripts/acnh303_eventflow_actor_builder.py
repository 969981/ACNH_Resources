#!/usr/bin/env python3
"""Append static actors and observed declarations without renumbering existing indices."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_metadata_audit import metadata
from acnh303_eventflow_container_edit import pascal,undo
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_transactions import exact_json,write_new

def primary_names(data,g):
    r=Reader(data);f=r.ptr(r.ptr(40));ap=r.ptr(f+40)
    return [r.text(r.ptr(ap+56*i)) for i in range(len(g["actors"]))]

def make_catalog(paths):
    declarations=defaultdict(lambda:{"actions":set(),"queries":set()});shapes=defaultdict(Counter)
    for p in paths:
        data=p.read_bytes();g=parse_evfl(data);r=Reader(data);rows=r.read(g)
        names=primary_names(data,g);ids={a["identifier"]:names[i] for i,a in enumerate(g["actors"])}
        for name,a in zip(names,g["actors"]):
            for k in ("actions","queries"):declarations[name][k].update(a[k])
        tags=defaultdict(list)
        for x in rows:
            if x["owner"]!="actor":tags[x["index"]].append((x["key"],x["tag"]))
        for e in g["events"]:
            k="action" if e["type"]=="ActionEvent" else "query" if e["type"]=="SwitchEvent" else None
            if k:
                shapes[(ids[e["actor"]],k,e[k])][tuple(sorted(tags[e["index"]]))]+=1
    return {"schema":"acnh-eventflow-observed-declarations-v1","native_abi_verified":False,
            "actors":{n:{k:sorted(v) for k,v in x.items()} for n,x in sorted(declarations.items())},
            "signatures":[{"actor":a,"kind":k,"operation":o,"shapes":[{"parameters":[{"key":p,"tag":t} for p,t in shape],"calls":c} for shape,c in sorted(s.items())]} for (a,k,o),s in sorted(shapes.items())]}

def checked_names(catalog,name,kind,values,existing):
    require(isinstance(values,list) and all(type(v)==str and v for v in values),"declaration names")
    require(len(values)==len(set(values)) and not set(values)&set(existing),"duplicate declaration")
    allowed=set(catalog["actors"].get(name,{}).get(kind,[]))
    require(set(values)<=allowed,"declaration not observed for actor primary name")
    require(len(existing)+len(values)<=65535,"declaration count")
    for v in values:pascal(v)
    return values

def edit(data,plan,catalog):
    require(catalog.get("schema")=="acnh-eventflow-observed-declarations-v1","catalog schema")
    require(plan.get("schema")=="acnh-eventflow-actor-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    r=Reader(data);g=parse_evfl(data);raw=r.read(g);m=metadata(data,g);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown pointer")
    f=r.ptr(r.ptr(40));ap=r.ptr(f+40);n=len(g["actors"]);prim=primary_names(data,g)
    new=plan.get("actors",[]);expand=plan.get("expand",[])
    require(isinstance(new,list) and isinstance(expand,list) and 0<len(new)+len(expand)<=1000 and n+len(new)<=65535,"edit count")
    ps=sem["string_pool"]["offset"];pe=sem["string_pool"]["end"];rp=ir["relt_offset"]
    original=dict(ir["slots"]);slots=dict(original);fresh={};refs=set();string_refs={}
    incoming=Counter(v for v in original.values() if v)
    require(all(p<ps for p in original),"pointer storage in STR")
    require(original.get(f+40)==ap and (not ap or incoming[ap]==1),"shared actor array")
    body=bytearray(data[:ps]);expected=copy.deepcopy(g)
    def alloc(b):
        body.extend(bytes((-len(body))%8));p=len(body);body.extend(b);return p
    def ptr(p,v,old=False):
        fresh[p]=v
        if old:refs.add(p)
        else:refs.discard(p)
    def strptr(p,s):
        fresh.pop(p,None);refs.discard(p);string_refs[p]=s
    na=alloc(r.raw(ap,56*n)+bytes(56*len(new)))
    for p,v in original.items():
        if ap and ap<=p<ap+56*n:
            require(p+8<=ap+56*n,"actor slot bounds")
            slots.pop(p);ptr(na+p-ap,v,True)
    slots.pop(f+40);ptr(f+40,na)
    def replace_declarations(i,kind,values):
        off,count=(24,48) if kind=="actions" else (32,50)
        a=expected["actors"][i];before=a[kind];p=na+56*i
        if not values and i<n:return
        allnames=before+values
        if i<n:
            oldp=r.ptr(ap+56*i+off)
            if oldp:
                require(incoming[oldp]==1,"shared declaration array")
                for j in range(len(before)):
                    require(oldp+8*j in slots,"missing declaration pointer")
                    slots.pop(oldp+8*j)
        q=alloc(bytes(8*len(allnames))) if allnames else 0
        ptr(p+off,q);struct.pack_into("<H",body,p+count,len(allnames))
        for j,s in enumerate(allnames):strptr(q+8*j,s)
        a[kind]=allnames
    edited=set();add_counts=Counter()
    for x in expand:
        i=x["actor"];require(type(i)==int and 0<=i<n and i not in edited,"actor index/duplicate expansion");edited.add(i)
        for k in ("actions","queries"):
            v=checked_names(catalog,prim[i],k,x.get(k,[]),expected["actors"][i][k])
            replace_declarations(i,k,v);add_counts[k]+=len(v)
    identifiers={a["identifier"] for a in g["actors"]}
    for j,x in enumerate(new):
        name=x["name"];sub=x.get("secondary","")
        require(type(name)==str and name in catalog["actors"] and type(sub)==str,"unknown actor primary")
        pascal(name);pascal(sub)
        ident=name+("["+sub+"]" if sub else "")
        require(ident not in identifiers,"duplicate actor identifier");identifiers.add(ident)
        i=n+j;p=na+56*i
        expected["actors"].append({"identifier":ident,"argument_name":"","actions":[],"queries":[],"params":{}})
        strptr(p,name);strptr(p+8,sub);strptr(p+16,"")
        struct.pack_into("<HH",body,p+52,65535,1)
        for k in ("actions","queries"):
            v=checked_names(catalog,name,k,x.get(k,[]),[])
            replace_declarations(i,k,v);add_counts[k]+=len(v)
    require(new or sum(add_counts.values()),"no declaration changes")
    counts=[sum(len(a[k]) for a in expected["actors"]) for k in ("actions","queries")]
    require(all(v<=65535 for v in counts),"global declaration count")
    body.extend(bytes((-len(body))%8));nps=len(body);delta=nps-ps
    pool=sem["string_pool"];existing={s:p for p,s in pool["records"]}
    require(len(existing)==len(pool["records"]) and "" in existing,"invalid pool")
    offsets={s:p+delta for s,p in existing.items()};extra=bytearray();added=0
    for name in sorted(set(string_refs.values())-set(offsets)):
        offsets[name]=pe+delta+len(extra);extra.extend(pascal(name));extra.extend(bytes((-len(extra))%2));added+=1
    extra.extend(bytes((-len(extra))%8))
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"pointer outside pool records");return v+delta
    combined={p:move(v) for p,v in slots.items()}
    require(not set(combined)&(set(fresh)|set(string_refs)),"pointer collision")
    combined.update({p:move(v) if p in refs else v for p,v in fresh.items()})
    combined.update({p:offsets[s] for p,s in string_refs.items()})
    for p,v in combined.items():struct.pack_into("<Q",body,p,v)
    pb=bytearray(data[ps:pe]);struct.pack_into("<I",pb,16,len(existing)+added-1)
    body.extend(pb+extra+data[pe:rp]);nrp=len(body);require(nrp%8==0,"RELT alignment")
    struct.pack_into("<HHH",body,f+16,n+len(new),*counts);struct.pack_into("<I",body,f+4,nps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta+len(extra),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    ng=parse_evfl(result);require(exact_json(ng,expected),"unexpected graph change")
    require(exact_json(Reader(result).read(ng),raw),"original parameter records changed")
    nm=metadata(result,ng);require(nm["entries"]==m["entries"],"entry metadata changed")
    def bind(a):return {k:v for k,v in a.items() if k!="header_hex"}
    require([bind(a) for a in nm["actors"][:n]]==[bind(a) for a in m["actors"]],"original actor bindings changed")
    require(all(a["entry"] is None and a["argument"]=="" and a["concurrent_clips"]==1 for a in nm["actors"][n:]),"new static actor metadata")
    require(dict(extract(result)["slots"])==combined,"relocation mismatch")
    ns=audit(result);require(not ns["unknown"] and not ns["unregistered_nonzero"],"unknown edited pointer")
    patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8]),f+16:encode(data[f+16:f+22])}
    for p in original:
        if result[p:p+8]!=data[p:p+8]:patches[p]=encode(data[p:p+8])
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":nps,"extra_length":len(extra),
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "old_actor_count":n,"new_actor_count":n+len(new),"added_declarations":dict(add_counts)}
    require(undo(result,receipt)==data,"actor rollback mismatch")
    return result,receipt

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);paths=sorted((root/ROM).rglob("*.bfevfl"));catalog=make_catalog(paths)
    (out/"observed_declarations.json").write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    counts=Counter();files=[]
    for p in paths:
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data);names=primary_names(data,g)
            if not names:row["status"]="skipped";counts["skipped"]+=1;continue
            i=next((i for i,a in enumerate(g["actors"]) if a["actions"] or a["queries"]),0)
            a=g["actors"][i];name=names[i];sub="__EVFL_NewActor";ids={a["identifier"] for a in g["actors"]}
            while name+"["+sub+"]" in ids:sub+="_"
            new={"name":name,"secondary":sub,"actions":a["actions"][:1],"queries":a["queries"][:1]}
            expand=[]
            for k in ("actions","queries"):
                for j,primary in enumerate(names):
                    missing=sorted(set(catalog["actors"][primary][k])-set(g["actors"][j][k]))
                    if missing:
                        op=next((o for o in expand if o["actor"]==j),None)
                        if op is None:op={"actor":j};expand.append(op)
                        op[k]=missing[:1];break
            plan={"schema":"acnh-eventflow-actor-plan-v1","source_sha256":digest(data),"actors":[new],"expand":expand}
            result,receipt=edit(data,plan,catalog);require(undo(result,receipt)==data,"reverse")
            counts["ok"]+=1;counts["actors_created"]+=1;counts["existing_actors_expanded"]+=len(expand)
            for k,v in receipt["added_declarations"].items():counts[k]+=v
            counts["existing_action_additions"]+=sum(len(o.get("actions",[])) for o in expand)
            counts["existing_query_additions"]+=sum(len(o.get("queries",[])) for o in expand)
            row.update(status="ok",added_declarations=receipt["added_declarations"],expanded=expand,original_sha256=digest(data),modified_sha256=digest(result))
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-actor-builder-v1","sources":len(files),"counts":dict(counts),"catalog_actor_names":len(catalog["actors"]),"observed_actor_operation_pairs":len(catalog["signatures"]),"native_abi_verified":False,"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and not counts["failed"],"actor corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-actor-builder"))
    q=sub.add_parser("edit");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--catalog",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="edit":
        require(len({a.input.resolve(),a.plan.resolve(),a.catalog.resolve(),a.output.resolve(),a.receipt.resolve()})==5,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=edit(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")),json.loads(a.catalog.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
