#!/usr/bin/env python3
"""Copy-on-write BFEVFL v3 event parameter container editor."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,encode,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_dic import build,serialize
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_transactions import scalar_bytes,scalar_value,exact_json,write_new

def pascal(s):
    require(type(s)==str and "\0" not in s,"invalid string")
    b=s.encode("utf-8");require(len(b)<=65535,"string too long")
    return struct.pack("<H",len(b))+b+b"\0"

def key(s):
    require(type(s)==str and bool(s),"empty key");pascal(s);return s

def event_slot(data,event):
    r=Reader(data);f=r.ptr(r.ptr(40))
    require(type(event)==int and 0<=event<r.num(f+22,2),"event index")
    p=r.ptr(f+48)+40*event
    require(r.num(p+8,1) in (0,1,4),"event has no parameter container")
    return p+16

def edit(data,plan):
    require(plan.get("schema")=="acnh-eventflow-container-plan-v1" and plan["source_sha256"]==digest(data),"stale plan")
    event=plan["event"];slot=event_slot(data,event);r=Reader(data)
    g=parse_evfl(data);rows=Reader(data).read(g);old=r.ptr(slot)
    evidence=[x for x in rows if x["owner"]!="actor" and x["index"]==event]
    entries=[{"key":x["key"],"tag":x["tag"],"value":x["value"],"offset":x["offset"],"count":x["count"]} for x in evidence]
    require(list(g["events"][event]["params"])==[e["key"] for e in entries],"container order mismatch")
    ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unknown relocation")
    original_slots=dict(ir["slots"]);slots=dict(original_slots)
    incoming=Counter(v for v in slots.values() if v)
    retire=set()
    if old:
        require(incoming[old]==1 and slots.get(slot)==old,"shared container")
        d=r.ptr(old+8);require(incoming[d]==1,"shared dictionary")
        n=len(entries);retire.update([old+8,*[old+16+8*i for i in range(n)]])
        retire.update(d+16+16*i for i in range(n+1))
        for e in entries:require(incoming[e["offset"]]==1,"shared item")
    else:require(not entries,"null container")
    ops=plan["edits"];require(isinstance(ops,list) and 0<len(ops)<=10000,"edit count")
    original_keys={e["key"] for e in entries}
    for op in ops:
        kind=op["op"];k=key(op["key"]);matches=[i for i,e in enumerate(entries) if e["key"]==k]
        if kind=="rename":
            nk=key(op["new_key"]);require(len(matches)==1 and nk not in {e["key"] for e in entries},"rename target collision/missing")
            entries[matches[0]]["key"]=nk
        elif kind=="delete":
            require(len(matches)==1,"delete missing key");entries.pop(matches[0])
        elif kind=="add":
            require(not matches,"duplicate key")
            tag=op["tag"];v=op["value"];require(type(tag)==int and tag in (2,3,4,5),"unsupported new tag")
            if tag==5:pascal(v);bits=None
            else:bits=scalar_bytes(tag,v);v=scalar_value(tag,bits)
            entries.append({"key":k,"tag":tag,"value":v,"bits":bits,"count":1,"offset":None})
        else:raise ValueError("unknown edit operation")
    require(len(entries)<=65534,"container count overflow")
    retained={e["offset"] for e in entries if e["offset"] is not None}
    for e in evidence:
        a=e["offset"]
        if a in retained:continue
        retire.add(a+8)
        if e["tag"] in (0,5,10,12):retire.update(a+16+8*i for i in range(e["count"]))
    for off in retire:slots.pop(off,None)
    slots.pop(slot,None)
    # New objects are appended before STR. Old, unreachable container/DIC/item
    # bytes are retained intentionally; their retired pointer slots are removed.
    pool=sem["string_pool"];ps=pool["offset"];pe=pool["end"];rp=ir["relt_offset"]
    require(ps%8==0 and ps<=pe<=rp,"pool bounds")
    prefix=bytearray(data[:ps]);new_slots={}
    def alloc(size,align=8):
        prefix.extend(bytes((-len(prefix))%align));p=len(prefix);prefix.extend(bytes(size));return p
    def put(p,b):prefix[p:p+len(b)]=b
    def link(p,v):new_slots[p]=v
    existing={s:p for p,s in pool["records"]}
    require(len(existing)==len(pool["records"]),"duplicate pooled string")
    require("" in existing,"missing empty pool string")
    extra_keys=sorted({e["key"] for e in entries}-set(existing))
    key_rel={};extra=bytearray()
    for s in extra_keys:
        key_rel[s]=len(extra);extra.extend(pascal(s));extra.extend(bytes((-len(extra))%2))
    # Pool records end at a two-byte boundary. Pad extension to eight so
    # original trailer alignment is preserved. Existing order is retained.
    extra.extend(bytes((-len(extra))%8))
    if entries:
        c=alloc(16+8*len(entries));put(c,struct.pack("<BBHIQ",1,0,len(entries),0,0))
        d=alloc(8+16*(len(entries)+1));link(c+8,d)
        nodes=build([e["key"] for e in entries])
        for i,e in enumerate(entries):
            a=e["offset"]
            if a is None:
                a=alloc(24 if e["tag"]==5 else 20)
                put(a,struct.pack("<BBHIQ",e["tag"],0,1,0,0))
                if e["tag"]==5:
                    raw=pascal(e["value"]);sp=alloc(len(raw),2);put(sp,raw);link(a+16,sp)
                else:put(a+16,e["bits"])
            link(c+16+8*i,a)
        link(slot,c)
    else:
        c=None;put(slot,bytes(8))
    prefix.extend(bytes((-len(prefix))%8));new_ps=len(prefix);delta=new_ps-ps
    if c is not None:
        offsets={name:p+delta for name,p in existing.items()}
        offsets.update({name:pe+delta+o for name,o in key_rel.items()})
        put(d,serialize(nodes,offsets))
        for i,node in enumerate(nodes):link(d+16+16*i,offsets[node["name"]])
    def move(v):
        if not v or v<ps:return v
        require(v<pe,"unexpected target beyond string records")
        return v+delta
    # Original registered slots must be before STR, which contains no pointers.
    require(all(p<ps for p in original_slots),"pointer slot in STR")
    combined={p:move(v) for p,v in slots.items()}
    require(not set(combined)&set(new_slots),"new slot collision")
    combined.update(new_slots)
    for p,v in combined.items():struct.pack_into("<Q",prefix,p,v)
    pbytes=bytearray(data[ps:pe]);struct.pack_into("<I",pbytes,16,len(existing)+len(extra_keys)-1)
    body=prefix+pbytes+extra+data[pe:rp]
    nrp=len(body);require(nrp%8==0,"RELT alignment")
    f=r.ptr(r.ptr(40));struct.pack_into("<I",body,f+4,new_ps-f)
    struct.pack_into("<I",body,16,move(r.num(16,4)-2)+2)
    gs=groups_for(combined);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",nrp,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"]+delta+len(extra),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*x) for x in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",body,24,nrp,len(body)+len(table));result=bytes(body)+table
    # Validate all graph fields, typed values, original metadata and relocated slots.
    ng=parse_evfl(result);expected=copy.deepcopy(g)
    expected["events"][event]["params"]={e["key"]:e["value"] for e in entries}
    require(exact_json(ng,expected),"unexpected graph change")
    nr=Reader(result).read(ng)
    def typed(rs):return {(x["owner"],x["index"],x["key"]):(x["tag"],x["value"]) for x in rs}
    wanted=typed([x for x in rows if x not in evidence])
    wanted.update({(g["events"][event]["type"],event,e["key"]):(e["tag"],e["value"]) for e in entries})
    def ordered(v):return [[*k,*x] for k,x in sorted(v.items())]
    require(exact_json(ordered(typed(nr)),ordered(wanted)),"typed parameters changed")
    for e in entries:
        if e["offset"] is not None:
            actual=next(x for x in nr if x["owner"]!="actor" and x["index"]==event and x["key"]==e["key"])
            require(actual["offset"]==e["offset"],"retained item moved")
    require(dict(extract(result)["slots"])==combined,"RELT slot map mismatch")
    nsem=audit(result);require(not nsem["unknown"] and not nsem["unregistered_nonzero"],"unclassified edited pointer")
    # Receipt stores only original metadata/overwritten pointer slots, not a
    # full original resource. Reverse removes appended object and pool regions.
    patches={0:encode(data[:72]),f+4:encode(data[f+4:f+8]),slot:encode(data[slot:slot+8])}
    for p in original_slots:
        if result[p:p+8]!=data[p:p+8]:patches[p]=encode(data[p:p+8])
    receipt={"schema":"acnh-eventflow-container-receipt-v1","source_sha256":digest(data),"result_sha256":digest(result),
             "old_pool":ps,"old_pool_end":pe,"old_relt":rp,"new_pool":new_ps,"extra_length":len(extra),
             "old_pool_count":r.num(ps+16,4),"old_relt_bytes":encode(data[rp:]),"patches":[[p,v] for p,v in sorted(patches.items())],
             "event":event,"old_count":len(evidence),"new_count":len(entries),"retired_slots":len(retire&set(original_slots))}
    require(undo(result,receipt)==data,"reverse byte mismatch")
    return result,receipt

def undo(data,receipt):
    require(receipt.get("schema")=="acnh-eventflow-container-receipt-v1" and digest(data)==receipt["result_sha256"],"receipt hash mismatch")
    ps=receipt["old_pool"];pe=receipt["old_pool_end"];rp=receipt["old_relt"];ns=receipt["new_pool"];extra=receipt["extra_length"]
    pool_len=pe-ps;tail_len=rp-pe
    require(72<=ps<=pe<=rp and ps<=ns and ns+pool_len+extra+tail_len<=len(data),"receipt bounds")
    b=bytearray(data[:ps]+data[ns:ns+pool_len]+data[ns+pool_len+extra:ns+pool_len+extra+tail_len])
    struct.pack_into("<I",b,ps+16,receipt["old_pool_count"])
    for p,v in receipt["patches"]:
        raw=decode(v);require(0<=p<=ps-len(raw),"patch bounds");b[p:p+len(raw)]=raw
    result=bytes(b)+decode(receipt["old_relt_bytes"])
    require(digest(result)==receipt["source_sha256"],"undo hash mismatch")
    return result

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
        try:
            data=p.read_bytes();g=parse_evfl(data)
            events=[e for e in g["events"] if e["type"] in ("ActionEvent","SwitchEvent","SubFlowEvent")]
            if not events:row["status"]="skipped";counts["skipped"]+=1;continue
            # Exercise rename/delete existing parameters and append four types.
            e=next((e for e in events if e["params"]),events[0]);names=list(e["params"]);reserved=set(names)
            def unique(k):
                while k in reserved:k+="_"
                reserved.add(k);return k
            ops=[]
            if names:ops.append({"op":"rename","key":names[0],"new_key":unique("__EVFL_Renamed")})
            if len(names)>1:ops.append({"op":"delete","key":names[1]})
            ops.extend({"op":"add","key":unique("__EVFL_"+str(t)),"tag":t,"value":v} for t,v in ((2,42),(3,True),(4,1.25),(5,"Test文字")))
            plan={"schema":"acnh-eventflow-container-plan-v1","source_sha256":digest(data),"event":e["index"],"edits":ops}
            result,receipt=edit(data,plan);require(undo(result,receipt)==data,"rollback")
            # Separately exercise removal of every parameter and null-container creation.
            empty_ops=[{"op":"delete","key":k} for k in names]
            if empty_ops:
                empty,er=edit(data,{**plan,"edits":empty_ops});require(not parse_evfl(empty)["events"][e["index"]]["params"],"delete all")
                require(undo(empty,er)==data,"delete all rollback");counts["delete_all_files"]+=1
            null=next((x for x in events if not x["params"]),None)
            if null is not None:
                nn,nr=edit(data,{**plan,"event":null["index"],"edits":[{"op":"add","key":"__EVFL_New","tag":2,"value":7}]})
                require(undo(nn,nr)==data,"null creation rollback");counts["null_container_creation_files"]+=1
            row.update(status="ok",event=e["index"],old_count=receipt["old_count"],new_count=receipt["new_count"],original_sha256=digest(data),modified_sha256=digest(result),bytes_added=len(result)-len(data))
            counts["ok"]+=1;counts["renames"]+=bool(names);counts["deletes"]+=len(names)>1;counts["adds"]+=4
        except Exception as ex:row["error"]=f"{type(ex).__name__}: {ex}";counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-container-edit-v1","sources":len(files),"counts":dict(counts),"runtime_verified":False,"compaction_supported":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and not counts["failed"],"container edit corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-container-edit"))
    q=sub.add_parser("edit");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="edit":
        require(len({a.input.resolve(),a.plan.resolve(),a.output.resolve(),a.receipt.resolve()})==4,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=edit(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")))
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
