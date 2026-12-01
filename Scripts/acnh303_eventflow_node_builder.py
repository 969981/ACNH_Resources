#!/usr/bin/env python3
"""Append detached Action/Switch/SubFlow nodes using observed native declarations."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_container_edit import pascal,undo as undo_layout
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_transactions import exact_json,write_new
from acnh303_eventflow_metadata_audit import metadata

KINDS=("ActionEvent","SwitchEvent","SubFlowEvent")

def index16(value,count,optional=False):
    if value is None and optional:return 65535
    require(type(value)==int and 0<=value<count,"invalid event index")
    return value

def append_nodes(data,plan):
    require(plan.get("schema")=="acnh-eventflow-node-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    r=Reader(data);g=parse_evfl(data);rows=r.read(g);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown relocation")
    f=r.ptr(r.ptr(40));ap=r.ptr(f+40);ep=r.ptr(f+48);n=len(g["events"])
    ops=plan["nodes"];require(isinstance(ops,list) and 0<len(ops)<=1000 and n+len(ops)<=65535,"node count")
    total=n+len(ops);ps=sem["string_pool"]["offset"];pe=sem["string_pool"]["end"];rp=ir["relt_offset"]
    original=dict(ir["slots"]);slots=dict(original);new_slots={};original_refs=set()
    require(all(p<ps for p in original),"pointer slot in STR")
    require(original.get(f+48)==ep and sum(v==ep for v in original.values())==1,"shared event array")
    prefix=bytearray(data[:ps])
    def alloc(raw,align=8):
        prefix.extend(bytes((-len(prefix))%align));p=len(prefix);prefix.extend(raw);return p
    def ptr(p,v,original_ref=False):
        new_slots[p]=v
        if original_ref:original_refs.add(p)
        else:original_refs.discard(p)
    def clone_block(p,size,align=8):
        require(0<p<=ps-size,"block bounds")
        q=alloc(r.raw(p,size),align)
        for off in range(p,p+size-7,8):
            if off in original:ptr(q+off-p,original[off],True)
        return q
    def clone_text(p):
        if not p:return 0
        s=r.text(p);return alloc(pascal(s),2)
    def clone_container(p):
        if not p:return 0
        c=r.container(p);d=r.ptr(p+8)
        q=clone_block(p,16+8*len(c))
        nd=clone_block(d,8+16*(len(c)+1));ptr(q+8,nd)
        for i,x in enumerate(c):
            a=x["offset"];t=x["tag"];count=x["count"]
            width=8 if t in (0,5,10,12) else 4
            na=clone_block(a,16+width*count);ptr(q+16+8*i,na)
            if width==8:
                for j in range(count):
                    p0=a+16+8*j
                    require(p0 in original,"literal pointer not registered")
                    ptr(na+16+8*j,clone_text(r.ptr(p0)))
        return q
    # Retain all original node indices. Only array address changes.
    ne=alloc(r.raw(ep,40*n)+bytes(40*len(ops)))
    for off,val in original.items():
        if ep<=off<ep+40*n:
            require(off+8<=ep+40*n,"event slot bounds")
            slots.pop(off);ptr(ne+off-ep,val,True)
    slots.pop(f+48);ptr(f+48,ne)
    names={e["name"] for e in g["events"]};new_names=[]
    expected=copy.deepcopy(g);new_evidence=[]
    for j,op in enumerate(ops):
        i=op["template"];require(type(i)==int and 0<=i<n,"template index")
        e=g["events"][i];require(e["type"] in KINDS,"unsupported template kind")
        name=op["name"];require(type(name)==str and name and name not in names,"duplicate or empty node name");pascal(name)
        names.add(name);new_names.append(name);p=ep+40*i;q=ne+40*(n+j)
        prefix[q:q+40]=r.raw(p,40)
        for off in range(0,40,8):
            if p+off in original:ptr(q+off,original[p+off],True)
        require(p in original,"event name not registered")
        # Name pointer is resolved after the new pool offsets are known.
        new_slots.pop(q,None);original_refs.discard(q)
        params=r.ptr(p+16)
        if params:ptr(q+16,clone_container(params))
        obj=copy.deepcopy(e);obj.update(index=n+j,name=name)
        if e["type"]=="SwitchEvent":
            count=r.num(p+10,2);caseptr=r.ptr(p+24)
            if count:
                nc=clone_block(caseptr,8*count);ptr(q+24,nc)
            if "cases" in op:
                cases=op["cases"]
                require(isinstance(cases,list) and len(cases)==len(e["cases"]),"case count must match observed template")
                mapping={}
                for case in cases:
                    val=case["value"];require(type(val)==int and val not in mapping,"duplicate case")
                    mapping[val]=index16(case["target"],total)
                require(set(mapping)=={x["value"] for x in e["cases"]},"case values must match observed template")
                for k in range(count):struct.pack_into("<H",prefix,nc+8*k+4,mapping[r.num(caseptr+8*k,4)])
                obj["cases"]=[{"value":v,"target":mapping[v]} for v in sorted(mapping)]
            require("next" not in op,"switch has no next field")
        else:
            require("cases" not in op,"non-switch cases")
            if "next" in op:
                struct.pack_into("<H",prefix,q+10,index16(op["next"],total,True));obj["next"]=op["next"]
        expected["events"].append(obj)
        for x in rows:
            if x["owner"]!="actor" and x["index"]==i:new_evidence.append((x["owner"],n+j,x["key"],x["tag"],x["value"]))
    expected["event_count"]=total
    prefix.extend(bytes((-len(prefix))%8));nps=len(prefix);delta=nps-ps
    pool=sem["string_pool"];existing={s:p for p,s in pool["records"]}
    require(len(existing)==len(pool["records"]),"duplicate pooled strings")
    extra=bytearray();offsets={}
    for name in new_names:
        if name in existing:offsets[name]=existing[name]+delta
        else:
            offsets[name]=pe+delta+len(extra);extra.extend(pascal(name));extra.extend(bytes((-len(extra))%2))
    extra_count=sum(name not in existing for name in new_names)
    extra.extend(bytes((-len(extra))%8))
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"pointer outside pool records");return v+delta
    # Original references and new allocations have explicit provenance;
    # their numeric address ranges may overlap before pool relocation.
    combined={p:move(v) for p,v in slots.items()}
    for p,v in new_slots.items():
        combined[p]=move(v) if p in original_refs else v
    for j,name in enumerate(new_names):combined[ne+40*(n+j)]=offsets[name]
    for p,v in combined.items():struct.pack_into("<Q",prefix,p,v)
    pb=bytearray(data[ps:pe]);struct.pack_into("<I",pb,16,len(existing)+extra_count-1)
    body=prefix+pb+extra+data[pe:rp];nrp=len(body)
    struct.pack_into("<H",body,f+22,total);struct.pack_into("<I",body,f+4,nps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta+len(extra),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    ng=parse_evfl(result);require(exact_json(ng,expected),"unexpected graph change")
    nr=Reader(result).read(ng)
    def typed(rs):return sorted((x["owner"],x["index"],x["key"],x["tag"],x["value"]) for x in rs)
    require(exact_json(typed(nr),sorted(typed(rows)+new_evidence)),"typed parameter mismatch")
    require(dict(extract(result)["slots"])==combined,"relocation mismatch")
    ns=audit(result);require(not ns["unknown"] and not ns["unregistered_nonzero"],"pointer classification mismatch")
    before=metadata(data,g);after=metadata(result,ng)
    require(before["entries"]==after["entries"],"entry metadata changed")
    def bindings(m):return [{k:v for k,v in x.items() if k!="header_hex"} for x in m["actors"]]
    require(bindings(before)==bindings(after),"actor metadata changed")
    patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8]),f+22:encode(data[f+22:f+24])}
    for p in original:
        if result[p:p+8]!=data[p:p+8]:patches[p]=encode(data[p:p+8])
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":nps,"extra_length":len(extra),
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "old_event_count":n,"new_event_count":total,"created":[{"index":n+j,"name":name,"type":expected["events"][n+j]["type"]} for j,name in enumerate(new_names)]}
    require(undo_layout(result,receipt)==data,"rollback mismatch")
    return result,receipt

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data);sel={}
            for e in g["events"]:
                if e["type"] in KINDS:sel.setdefault(e["type"],e)
            if not sel:row["status"]="skipped";counts["skipped"]+=1;continue
            names={e["name"] for e in g["events"]};ops=[]
            for kind,e in sel.items():
                name="__EVFL_New_"+kind
                while name in names:name+="_"
                names.add(name);op={"template":e["index"],"name":name}
                if kind!="SwitchEvent":op["next"]=None
                ops.append(op)
            plan={"schema":"acnh-eventflow-node-plan-v1","source_sha256":digest(data),"nodes":ops}
            result,receipt=append_nodes(data,plan)
            require(undo_layout(result,receipt)==data,"reverse")
            row.update(status="ok",created=receipt["created"],original_sha256=digest(data),modified_sha256=digest(result),bytes_added=len(result)-len(data))
            counts["ok"]+=1;counts["nodes"]+=len(ops)
            for kind in sel:counts[kind]+=1
        except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-node-builder-v1","sources":len(files),"counts":dict(counts),"native_signature_verified":False,"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and not counts["failed"],"node corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-node-builder"))
    q=sub.add_parser("append");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="append":
        require(len({a.input.resolve(),a.plan.resolve(),a.output.resolve(),a.receipt.resolve()})==4,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=append_nodes(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo_layout(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
