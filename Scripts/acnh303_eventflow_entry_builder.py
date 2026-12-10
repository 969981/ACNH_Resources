#!/usr/bin/env python3
"""Append BFEVFL EntryPoints while retaining original entry and actor indices."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_metadata_audit import metadata
from acnh303_eventflow_edge_editor import subflows,dependency_union
from acnh303_eventflow_node_builder import index16
from acnh303_eventflow_container_edit import pascal,undo
from acnh303_eventflow_dic import build,serialize,lookup
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_transactions import exact_json,write_new

def append_entries(data,plan):
    require(plan.get("schema")=="acnh-eventflow-entry-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    r=Reader(data);g=parse_evfl(data);raw=r.read(g);m=metadata(data,g);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown pointer")
    f=r.ptr(r.ptr(40));ip=r.ptr(f+64);dp=r.ptr(f+56);n=len(g["entrypoints"])
    names=[e["name"] for e in g["entrypoints"]];old_names=list(names)
    ops=plan["entries"];require(isinstance(ops,list) and 0<len(ops)<=1000 and n+len(ops)<=65535,"entry count")
    ps=sem["string_pool"]["offset"];pe=sem["string_pool"]["end"];rp=ir["relt_offset"]
    original=dict(ir["slots"]);slots=dict(original);fresh={};original_refs=set()
    incoming=Counter(v for v in original.values() if v)
    require(all(p<ps for p in original),"pointer storage in STR")
    require(original.get(f+56)==dp and incoming[dp]==1,"shared entry dictionary")
    require(original.get(f+64)==ip and (not ip or incoming[ip]==1),"shared entry array")
    body=bytearray(data[:ps])
    def alloc(raw,align=8):
        body.extend(bytes((-len(body))%align));p=len(body);body.extend(raw);return p
    def ptr(p,v,old=False):
        fresh[p]=v
        if old:original_refs.add(p)
        else:original_refs.discard(p)
    ni=alloc(r.raw(ip,32*n)+bytes(32*len(ops)))
    for p,v in original.items():
        if ip and ip<=p<ip+32*n:
            require(p+8<=ip+32*n,"entry array slot bounds")
            slots.pop(p);ptr(ni+p-ip,v,True)
    slots.pop(f+64);ptr(f+64,ni)
    slots.pop(f+56)
    for i in range(n+1):
        require(dp+16+16*i in slots,"missing original entry key slot")
        slots.pop(dp+16+16*i)
    old_entries={e["name"]:e for e in g["entrypoints"]}
    dynamic={a["entry"] for a in m["actors"] if a["entry"] is not None}
    expected=copy.deepcopy(g);new_meta={};new_names=[]
    for j,op in enumerate(ops):
        name=op["name"];require(type(name)==str and name and name not in names,"duplicate/empty entry name");pascal(name)
        names.append(name);new_names.append(name);p=ni+32*(n+j)
        if "template" in op:
            require("main_event" not in op,"template and explicit root are mutually exclusive")
            t=op["template"];require(t in old_entries and t not in dynamic,"unknown or dynamically bound template")
            src=m["entries"][t];main=old_entries[t]["main_event"]
            deps=dependency_union(src["subflow_indices"],subflows(g,main))
            variables=copy.deepcopy(src["variables"]);reserved=src["reserved"]
        else:
            main=op["main_event"];index16(main,len(g["events"]),True)
            deps=sorted(subflows(g,main));variables={};reserved=0
        require(len(deps)<=65535 and len(variables)<=65535,"entry metadata count")
        sp=alloc(b"".join(struct.pack("<H",i) for i in deps)) if deps else 0
        vd=vp=0
        if variables:
            old_d=src["pointers"][1];old_v=src["pointers"][2]
            size=8+16*(len(variables)+1)
            vd=alloc(r.raw(old_d,size))
            for i in range(len(variables)+1):
                off=old_d+16+16*i
                require(off in original,"variable dictionary key slot")
                ptr(vd+16+16*i,original[off],True)
            require(not any(old_v<=off<old_v+16*len(variables) for off in original),"unsupported variable relocation")
            vp=alloc(r.raw(old_v,16*len(variables)))
            ptr(p+8,vd)
        ptr(p,sp);ptr(p+16,vp)
        struct.pack_into("<HHHH",body,p+24,len(deps),len(variables),index16(main,len(g["events"]),True),reserved)
        expected["entrypoints"].append({"name":name,"main_event":main,"acnh_extended_raw":{"offset_08":vd,"offset_10":vp,"flags_1a":len(variables),"subflow_index_count":len(deps)}})
        new_meta[name]={"index":n+j,"dependencies":deps,"variables":variables,"reserved":reserved}
    nd=alloc(bytes(8+16*(len(names)+1)));ptr(f+56,nd)
    tree=build(names)
    body.extend(bytes((-len(body))%8));nps=len(body);delta=nps-ps
    pool=sem["string_pool"];existing={s:p for p,s in pool["records"]}
    require(len(existing)==len(pool["records"]) and "" in existing,"invalid pool")
    extra=bytearray();offsets={s:p+delta for s,p in existing.items()};new_count=0
    for name in new_names:
        if name not in offsets:
            offsets[name]=pe+delta+len(extra);extra.extend(pascal(name));extra.extend(bytes((-len(extra))%2));new_count+=1
    extra.extend(bytes((-len(extra))%8))
    require(all(name in offsets for name in old_names),"original entry key not in STR")
    db=serialize(tree,offsets);body[nd:nd+len(db)]=db
    for i,t in enumerate(tree):
        require(lookup(tree,t["name"])==i,"new DIC lookup")
        ptr(nd+16+16*i,offsets[t["name"]])
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"pointer outside STR records");return v+delta
    combined={p:move(v) for p,v in slots.items()}
    require(not set(combined)&set(fresh),"pointer collision")
    combined.update({p:move(v) if p in original_refs else v for p,v in fresh.items()})
    for p,v in combined.items():struct.pack_into("<Q",body,p,v)
    pb=bytearray(data[ps:pe]);struct.pack_into("<I",pb,16,len(existing)+new_count-1)
    body.extend(pb+extra+data[pe:rp]);nrp=len(body);require(nrp%8==0,"RELT alignment")
    struct.pack_into("<H",body,f+24,len(names));struct.pack_into("<I",body,f+4,nps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta+len(extra),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    ng=parse_evfl(result);require(exact_json(ng,expected),"unexpected graph change")
    require(exact_json(Reader(result).read(ng),raw),"parameter records changed")
    nm=metadata(result,ng)
    for name in old_names:
        a=m["entries"][name];b=nm["entries"][name]
        require({k:v for k,v in a.items() if k!="offset"}=={k:v for k,v in b.items() if k!="offset"},"original entry metadata changed")
    for name,w in new_meta.items():
        b=nm["entries"][name]
        require(b["index"]==w["index"] and b["subflow_indices"]==w["dependencies"] and b["variables"]==w["variables"] and b["reserved"]==w["reserved"],"new entry metadata mismatch")
    def actors(m):return [{k:v for k,v in a.items() if k!="header_hex"} for a in m["actors"]]
    require(actors(m)==actors(nm),"actor binding changed")
    require(dict(extract(result)["slots"])==combined,"relocation mismatch")
    ns=audit(result);require(not ns["unknown"] and not ns["unregistered_nonzero"],"unknown edited pointer")
    patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8]),f+24:encode(data[f+24:f+26])}
    for p in original:
        if result[p:p+8]!=data[p:p+8]:patches[p]=encode(data[p:p+8])
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":nps,"extra_length":len(extra),
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "old_entry_count":n,"new_entry_count":len(names),"created":new_meta}
    require(undo(result,receipt)==data,"entry rollback mismatch")
    return result,receipt

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data);m=metadata(data,g)
            names={e["name"] for e in g["entrypoints"]};bound={a["entry"] for a in m["actors"] if a["entry"] is not None}
            def unique(s):
                while s in names:s+="_"
                names.add(s);return s
            ops=[{"name":unique("__EVFL_EmptyEntry"),"main_event":None}]
            candidates=[e for e in g["entrypoints"] if e["name"] not in bound and e["main_event"] is not None]
            t=next((e for e in candidates if m["entries"][e["name"]]["variables"]),None) or next(iter(candidates),None)
            if t:
                ops.append({"name":unique("__EVFL_ClonedEntry"),"template":t["name"]})
                ops.append({"name":unique("__EVFL_ExplicitRoot"),"main_event":t["main_event"]})
            plan={"schema":"acnh-eventflow-entry-plan-v1","source_sha256":digest(data),"entries":ops}
            result,receipt=append_entries(data,plan);require(undo(result,receipt)==data,"reverse")
            created=receipt["created"];counts["ok"]+=1;counts["entries_created"]+=len(created)
            counts["empty_entries"]+=1;counts["template_entries"]+=bool(t);counts["explicit_root_entries"]+=bool(t)
            counts["entries_with_defaults"]+=sum(bool(x["variables"]) for x in created.values())
            counts["default_records_copied"]+=sum(len(x["variables"]) for x in created.values())
            counts["entries_with_dependencies"]+=sum(bool(x["dependencies"]) for x in created.values())
            counts["dependency_indices"]+=sum(len(x["dependencies"]) for x in created.values())
            row.update(status="ok",created=created,original_sha256=digest(data),modified_sha256=digest(result),bytes_added=len(result)-len(data))
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-entry-builder-v1","sources":len(files),"counts":dict(counts),"runtime_verified":False,"product_byml_updated":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]==875 and not counts["failed"],"entry corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-entry-builder"))
    q=sub.add_parser("append");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="append":
        require(len({a.input.resolve(),a.plan.resolve(),a.output.resolve(),a.receipt.resolve()})==4,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=append_entries(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
