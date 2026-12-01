#!/usr/bin/env python3
"""Explicit edge/entry rewiring with conservative SubFlow index maintenance."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_metadata_audit import metadata
from acnh303_eventflow_tailcall_diagnostic import reach
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_node_builder import append_nodes,index16
from acnh303_eventflow_container_edit import undo
from acnh303_eventflow_transactions import exact_json,write_new

def dependency_union(old,reachable):
    require(len(set(old))==len(old),"duplicate original dependency")
    return list(old)+sorted(set(reachable)-set(old))

def subflows(g,start):
    return {i for i in reach(g,start) if g["events"][i]["type"]=="SubFlowEvent"}

def rewire(data,plan):
    require(plan.get("schema")=="acnh-eventflow-edge-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    r=Reader(data);g=parse_evfl(data);raw=r.read(g);m=metadata(data,g);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown pointer")
    f=r.ptr(r.ptr(40));ep=r.ptr(f+48);ip=r.ptr(f+64);n=len(g["events"])
    ps=sem["string_pool"]["offset"];pe=sem["string_pool"]["end"];rp=ir["relt_offset"]
    original=dict(ir["slots"]);slots=dict(original);new_slots={}
    require(all(p<ps for p in original),"pointer storage in STR")
    incoming=Counter(v for v in original.values() if v)
    body=bytearray(data[:ps]);patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8])}
    def patch(p,b):
        require(0<=p<=ps-len(b),"patch bounds")
        if p not in patches:patches[p]=encode(data[p:p+len(b)])
        body[p:p+len(b)]=b
    def set16(p,v):patch(p,struct.pack("<H",v))
    def alloc(b):
        body.extend(bytes((-len(body))%8));p=len(body);body.extend(b);return p
    expected=copy.deepcopy(g);seen=set();ops=plan["edits"]
    require(isinstance(ops,list) and 0<len(ops)<=10000,"edit count")
    entries={e["name"]:e for e in expected["entrypoints"]}
    for op in ops:
        k=op["op"]
        if k=="entry":
            name=op["entry"];target=entries.get(name)
            require(target is not None,"unknown entry");ident=("entry",name)
            require(ident not in seen and exact_json(target["main_event"],op["expected"]),"stale or duplicate root")
            p=ip+32*m["entries"][name]["index"]+28
            set16(p,index16(op["target"],n,True));target["main_event"]=op["target"]
        elif k in ("next","case"):
            i=op["event"];index16(i,n);e=expected["events"][i];p=ep+40*i
            if k=="next":
                ident=("next",i)
                require(e["type"] in ("ActionEvent","JoinEvent","SubFlowEvent"),"no next field")
                require(ident not in seen and exact_json(e["next"],op["expected"]),"stale or duplicate next")
                set16(p+10,index16(op["target"],n,True));e["next"]=op["target"]
            else:
                require(e["type"]=="SwitchEvent" and type(op["value"])==int,"not a switch case")
                ident=("case",i,op["value"]);matches=[c for c in e["cases"] if c["value"]==op["value"]]
                require(ident not in seen and len(matches)==1 and exact_json(matches[0]["target"],op["expected"]),"stale or duplicate case")
                a=r.ptr(p+24);require(incoming[a]==1,"shared case array")
                ix=[j for j in range(r.num(p+10,2)) if r.num(a+8*j,4)==op["value"]]
                require(len(ix)==1,"case layout mismatch")
                set16(a+8*ix[0]+4,index16(op["target"],n));matches[0]["target"]=op["target"]
        else:raise ValueError("unknown edit")
        seen.add(ident)
    updates=[]
    for e in expected["entrypoints"]:
        old=m["entries"][e["name"]];prior=old["subflow_indices"];required=subflows(expected,e["main_event"])
        new=dependency_union(prior,required)
        if new==prior:continue
        require(len(new)<=65535,"dependency count")
        p=ip+32*old["index"]
        a=alloc(b"".join(struct.pack("<H",i) for i in new))
        slots.pop(p,None);new_slots[p]=a
        set16(p+24,len(new))
        e["acnh_extended_raw"]["subflow_index_count"]=len(new)
        updates.append({"entry":e["name"],"before":prior,"after":new,"added":sorted(set(new)-set(prior))})
    body.extend(bytes((-len(body))%8));nps=len(body);delta=nps-ps
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"pointer beyond STR records");return v+delta
    combined={p:move(v) for p,v in slots.items()}
    combined.update(new_slots)
    for p,v in combined.items():
        if p<ps and body[p:p+8]!=struct.pack("<Q",v):patch(p,struct.pack("<Q",v))
        else:struct.pack_into("<Q",body,p,v)
    body.extend(data[ps:rp]);nrp=len(body)
    struct.pack_into("<I",body,f+4,nps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta,s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    ng=parse_evfl(result);require(exact_json(ng,expected),"unexpected graph change")
    nr=Reader(result).read(ng)
    require(exact_json(raw,nr),"parameter records changed")
    nm=metadata(result,ng);um={x["entry"]:x for x in updates}
    for e in ng["entrypoints"]:
        name=e["name"];a=m["entries"][name];b=nm["entries"][name]
        require(a["variables"]==b["variables"] and a["reserved"]==b["reserved"],"entry metadata changed")
        wanted=um[name]["after"] if name in um else a["subflow_indices"]
        require(b["subflow_indices"]==wanted,"dependency index mismatch")
        require(subflows(ng,e["main_event"])<=set(wanted),"missing reachable dependency")
    def actor_sem(m):return [{k:v for k,v in a.items() if k!="header_hex"} for a in m["actors"]]
    require(actor_sem(m)==actor_sem(nm),"actor bindings changed")
    require(dict(extract(result)["slots"])==combined,"relocation mismatch")
    ns=audit(result);require(not ns["unknown"] and not ns["unregistered_nonzero"],"unknown edited pointer")
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":nps,"extra_length":0,
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "dependency_updates":updates,"edits":ops}
    require(undo(result,receipt)==data,"rewire rollback")
    return result,receipt

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data);n=len(g["events"])
            root_entry=next((e for e in g["entrypoints"] if e["main_event"] is not None),None)
            template=next((e for e in g["events"] if e["type"]=="SubFlowEvent"),None) or next((e for e in g["events"] if e["type"]=="ActionEvent"),None)
            switch=next((e for e in g["events"] if e["type"]=="SwitchEvent" and e["cases"]),None)
            if not root_entry or not template:row["status"]="skipped";counts["skipped"]+=1;continue
            names={e["name"] for e in g["events"]}
            def unique(s):
                while s in names:s+="_"
                names.add(s);return s
            nodes=[{"template":template["index"],"name":unique("__EVFL_Inserted"),"next":None}]
            if switch:nodes.append({"template":switch["index"],"name":unique("__EVFL_Switch")})
            appended,ar=append_nodes(data,{"schema":"acnh-eventflow-node-plan-v1","source_sha256":digest(data),"nodes":nodes})
            ops=[{"op":"next","event":n,"expected":None,"target":root_entry["main_event"]},
                 {"op":"entry","entry":root_entry["name"],"expected":root_entry["main_event"],"target":n}]
            if switch:
                c=switch["cases"][0];ops.append({"op":"case","event":n+1,"value":c["value"],"expected":c["target"],"target":n})
            plan={"schema":"acnh-eventflow-edge-plan-v1","source_sha256":digest(appended),"edits":ops}
            changed,receipt=rewire(appended,plan)
            require(undo(undo(changed,receipt),ar)==data,"combined rollback")
            counts["ok"]+=1;counts["root_redirects"]+=1;counts["next_edits"]+=1;counts["case_edits"]+=bool(switch)
            counts["subflow_insertions"]+=template["type"]=="SubFlowEvent"
            counts["updated_entries"]+=len(receipt["dependency_updates"])
            counts["added_dependency_indices"]+=sum(len(x["added"]) for x in receipt["dependency_updates"])
            row.update(status="ok",edits=len(ops),dependency_updates=receipt["dependency_updates"],original_sha256=digest(data),changed_sha256=digest(changed))
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-edge-editor-v1","sources":len(files),"counts":dict(counts),"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and not counts["failed"],"edge corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-edge-editor"))
    q=sub.add_parser("edit");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="edit":
        require(len({a.input.resolve(),a.plan.resolve(),a.output.resolve(),a.receipt.resolve()})==4,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=rewire(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
