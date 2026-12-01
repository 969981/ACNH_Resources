#!/usr/bin/env python3
"""Classify known BFEVFL pointer slots and inspect original STR/DIC records."""
from __future__ import annotations
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract
from acnh303_asset_batch import parse_evfl

def audit(data):
    r=Reader(data);ir=extract(data);end=ir["relt_offset"]
    slots=dict(ir["slots"]);known=defaultdict(set);strings={};dictionaries={};pool={}
    def ptr(p,role,string=False):
        v=r.ptr(p);known[p].add(role)
        if string and v:
            require(v+2<=end,"string header")
            n=r.num(v,2);require(v+2+n<end,"string bounds")
            require(r.raw(v+2+n,1)==b"\0","string terminator")
            strings[v]=r.text(v)
        return v
    def dic(p,role):
        if not p:return
        if p in dictionaries:
            dictionaries[p]["roles"].append(role);return
        names=r.dictionary(p);n=len(names);rows=[]
        for i in range(n+1):
            q=p+8+16*i
            bit=r.num(q,4);a=r.num(q+4,2);b=r.num(q+6,2)
            require(a<=n and b<=n,"DIC child bounds")
            v=ptr(q+8,"dic.key",True)
            rows.append({"index":i,"bit":bit,"children":[a,b],"name":r.text(v),"string_offset":v})
        require([x["name"] for x in rows[1:]]==names,"DIC order")
        dictionaries[p]={"roles":[role],"nodes":rows}
    def container(p):
        if not p:return
        require(r.num(p,1)==1,"container tag")
        d=ptr(p+8,"container.dictionary");dic(d,"parameter")
        names=r.dictionary(d)
        require(len(names)==r.num(p+2,2),"container count")
        for i,k in enumerate(names):
            a=ptr(p+16+8*i,"container.item")
            t=r.num(a,1);n=r.num(a+2,2)
            # Header's optional dictionary field is normally zero for leaves.
            ptr(a+8,"item.dictionary")
            if t in (0,5,10,12):
                for j in range(n):ptr(a+16+8*j,"item.string",True)
    flow_array=ptr(40,"header.flowcharts")
    dic(ptr(48,"header.flowchart_dictionary"),"flowchart")
    ptr(56,"header.timelines")
    dic(ptr(64,"header.timeline_dictionary"),"timeline")
    f=ptr(flow_array,"flowchart.array_item")
    require(r.raw(f,4)==b"EVFL","flowchart magic")
    pool_start=f+r.num(f+4,4)
    require(r.raw(pool_start,4)==b"STR ","STR magic")
    n=r.num(pool_start+16,4);require(n<=end//3,"STR count")
    q=pool_start+20
    for i in range(n+1):
        length=r.num(q,2)
        require(q+length+3<=end,"STR bounds")
        require(r.raw(q+2+length,1)==b"\0","STR terminator")
        pool[q]=r.text(q);q=(q+2+length+1+1)&~1
    require(pool[pool_start+20]=="","STR empty entry")
    require(q<=end,"STR end")
    ptr(f+32,"flowchart.name",True)
    ap=ptr(f+40,"flowchart.actors");ep=ptr(f+48,"flowchart.events")
    dic(ptr(f+56,"flowchart.entry_dictionary"),"entry")
    ip=ptr(f+64,"flowchart.entries")
    for i in range(r.num(f+16,2)):
        p=ap+56*i
        for off,role in ((0,"actor.name"),(8,"actor.secondary"),(16,"actor.argument")):ptr(p+off,role,True)
        for off,count,role in ((24,48,"actor.action"),(32,50,"actor.query")):
            a=ptr(p+off,role+"_array")
            for j in range(r.num(p+count,2)):ptr(a+8*j,role,True)
        container(ptr(p+40,"actor.params"))
    for i in range(r.num(f+22,2)):
        p=ep+40*i;t=r.num(p+8,1)
        ptr(p,"event.name",True)
        if t in (0,1,4):container(ptr(p+16,"event.params"))
        elif t==2:ptr(p+16,"event.forks")
        if t==1:ptr(p+24,"event.cases")
        if t==4:
            ptr(p+24,"event.subflow_name",True);ptr(p+32,"event.subflow_entry",True)
    for i in range(r.num(f+24,2)):
        p=ip+32*i
        ptr(p,"entry.subflow_indices");dic(ptr(p+8,"entry.variable_dictionary"),"variable")
        ptr(p+16,"entry.variable_data")
    # Header filename is a u32 pointing past the length prefix, not a RELT slot.
    filename_offset=r.num(16,4)-2
    require(filename_offset in pool,"header filename not in pool")
    unknown=sorted(set(slots)-set(known))
    unregistered=sorted(p for p in known if p not in slots and r.ptr(p)!=0)
    roles=Counter("+".join(sorted(known[p])) if p in known else "unclassified" for p in slots)
    return {"roles":dict(roles),"slots":len(slots),"classified":len(slots)-len(unknown),"unknown":[{"offset":p,"target":slots[p]} for p in unknown],
            "unregistered_nonzero":[{"offset":p,"target":r.ptr(p),"roles":sorted(known[p])} for p in unregistered],
            "string_pool":{"offset":pool_start,"end":q,"records":[[p,v] for p,v in pool.items()],"trailing_hex":r.raw(q,end-q).hex()},
            "external_string_targets":[[p,v] for p,v in sorted(strings.items()) if p not in pool],
            "dictionaries":[{"offset":p,**v} for p,v in sorted(dictionaries.items())]}

def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    counts=Counter();roles=Counter();files=[]
    with (out/"pointer_semantics.jsonl").open("w",encoding="utf-8") as stream:
        for p in sorted((root/ROM).rglob("*.bfevfl")):
            row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
            try:
                data=p.read_bytes();parse_evfl(data);a=audit(data)
                counts["pointer_slots"]+=a["slots"];counts["classified_slots"]+=a["classified"]
                counts["unclassified_slots"]+=len(a["unknown"]);counts["unregistered_nonzero"]+=len(a["unregistered_nonzero"])
                counts["files_with_unclassified"]+=bool(a["unknown"]);counts["files_with_unregistered"]+=bool(a["unregistered_nonzero"])
                counts["pool_strings"]+=len(a["string_pool"]["records"]);counts["external_string_targets"]+=len(a["external_string_targets"])
                counts["dictionaries"]+=len(a["dictionaries"]);counts["dictionary_nodes_including_roots"]+=sum(len(d["nodes"]) for d in a["dictionaries"])
                roles.update(a["roles"])
                stream.write(json.dumps({"source":row["source"],**a},ensure_ascii=False,separators=(",",":"))+"\n")
                row.update(status="ok",slots=a["slots"],classified=a["classified"],unknown=len(a["unknown"]),unregistered=len(a["unregistered_nonzero"]))
            except Exception as e:row["error"]=f"{type(e).__name__}: {e}"
            counts[row["status"]]+=1;print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-pointer-semantics-v1","sources":len(files),"counts":dict(counts),"roles":dict(roles),"runtime_verified":False,"arbitrary_relayout_supported":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]==875 and counts["pointer_slots"]==541568,"corpus coverage mismatch")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-pointer-semantics"));a=p.parse_args();run(a.root,a.out)
