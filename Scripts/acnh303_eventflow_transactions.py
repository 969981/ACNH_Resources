#!/usr/bin/env python3
"""Validated literal parameter transactions; original resources are never overwritten."""
from __future__ import annotations
import argparse,copy,json,math,os,struct,tempfile
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,digest
from acnh303_eventflow_literal_edit import edit as edit_string
from acnh303_asset_batch import parse_evfl

TAGS={2:"Int",3:"Bool",4:"Float",5:"String"}

def scalar_bytes(tag,value):
    if tag==2:
        require(type(value)==int and -(2**31)<=value<2**31,"Int32 required")
        return struct.pack("<i",value)
    if tag==3:
        require(type(value)==bool,"Bool required")
        return struct.pack("<I",0x80000001 if value else 0)
    if tag==4:
        require(type(value) in (int,float) and math.isfinite(value),"finite Float32 required")
        b=struct.pack("<f",value)
        require(math.isfinite(struct.unpack("<f",b)[0]),"Float32 overflow")
        return b
    raise ValueError("unsupported scalar tag")

def scalar_value(tag,b):
    require(len(b)==4,"scalar width")
    if tag==2:return struct.unpack("<i",b)[0]
    if tag==3:return bool(struct.unpack("<I",b)[0])
    if tag==4:
        v=struct.unpack("<f",b)[0]
        return v if math.isfinite(v) else repr(v)
    raise ValueError("unsupported scalar tag")

def identity(r):return (r["owner"],r["index"],r["key"])
def semantic(rows):
    return {identity(r):(r["tag"],r["value"]) for r in rows}

def exact_json(a,b):
    return json.dumps(a,sort_keys=True,ensure_ascii=False)==json.dumps(b,sort_keys=True,ensure_ascii=False)

def inspect(data):
    g=parse_evfl(data);rows=Reader(data).read(g)
    return g,rows,{(r["index"],r["key"]):r for r in rows if r["owner"]!="actor"}

def scalar_edit(data,event,key,new_bits):
    g,rows,lookup=inspect(data);row=lookup.get((event,key))
    require(row is not None and row["tag"] in (2,3,4) and row["count"]==1,"scalar parameter required")
    require(len(new_bits)==4,"scalar width")
    off=row["offset"]+16;ir=extract(data)
    require(sum(r["offset"]==row["offset"] for r in rows)==1,"shared parameter record")
    require(all(p+8<=off or p>=off+4 for p,_ in ir["slots"]),"scalar overlaps pointer")
    b=bytearray(data);b[off:off+4]=new_bits;result=bytes(b)
    new,nrows,nlookup=inspect(result);expected=copy.deepcopy(g)
    value=scalar_value(row["tag"],new_bits);expected["events"][event]["params"][key]=value
    require(exact_json(new,expected),"unintended graph change")
    exp=semantic(rows);exp[identity(row)]=(row["tag"],value)
    require(exact_json([[*k,*v] for k,v in sorted(exp.items())],[[*k,*v] for k,v in sorted(semantic(nrows).items())]),"typed values changed")
    require(nlookup[event,key]["payload_hex"]==new_bits.hex(),"payload mismatch")
    require(extract(result)["slots"]==ir["slots"],"pointer map changed")
    return result

def apply(data,plan):
    require(plan.get("schema")=="acnh-eventflow-edit-plan-v1","plan schema")
    require(plan["source_sha256"]==digest(data),"stale source SHA256")
    g,rows,lookup=inspect(data);ops=plan["edits"]
    require(isinstance(ops,list) and 0<len(ops)<=10000,"edit count")
    seen=set();prepared=[]
    for op in ops:
        e,k=op["event"],op["key"]
        require(type(e)==int and type(k)==str and (e,k) not in seen,"invalid or duplicate target")
        seen.add((e,k));r=lookup.get((e,k))
        require(r is not None and r["tag"] in TAGS and type(op["tag"])==int and r["tag"]==op["tag"],"missing target or tag mismatch")
        require(exact_json(r["value"],op["expected"]),"stale expected value")
        if r["tag"]==5:
            value=op["value"]
            require(type(value)==str and "\0" not in value and len(value.encode("utf-8"))<=65535,"invalid string")
            # Multiples of eight guarantee that reversing the same edit
            # removes the entire inserted region instead of retaining padding.
            require((len(value.encode("utf-8"))-len(r["value"].encode("utf-8")))%8==0,"transaction string delta must be multiple of 8")
            prepared.append((r,value,None))
        else:
            b=scalar_bytes(r["tag"],op["value"])
            prepared.append((r,scalar_value(r["tag"],b),b))
    work=data;journal=[]
    for r,value,bits in prepared:
        _,_,current=inspect(work);cur=current[r["index"],r["key"]]
        require(cur["tag"]==r["tag"] and exact_json(cur["value"],r["value"]),"target changed during transaction")
        if bits is None:
            work,delta=edit_string(work,r["index"],r["key"],value)
        else:
            work=scalar_edit(work,r["index"],r["key"],bits);delta=0
        journal.append({"event":r["index"],"key":r["key"],"tag":r["tag"],"before":r["value"],"after":value,
                        "before_bits":None if bits is None else cur["payload_hex"],"after_bits":None if bits is None else bits.hex(),"layout_delta":delta})
    receipt={"schema":"acnh-eventflow-edit-receipt-v1","source_sha256":digest(data),"result_sha256":digest(work),"edits":journal}
    # Require exact reversible output before exposing a result.
    require(undo(work,receipt)==data,"transaction reverse failed")
    return work,receipt

def undo(data,receipt):
    require(receipt.get("schema")=="acnh-eventflow-edit-receipt-v1" and digest(data)==receipt["result_sha256"],"receipt hash mismatch")
    work=data
    for op in reversed(receipt["edits"]):
        _,_,lookup=inspect(work);r=lookup.get((op["event"],op["key"]))
        require(r is not None and r["tag"]==op["tag"] and exact_json(r["value"],op["after"]),"receipt target mismatch")
        if op["tag"]==5:
            work,delta=edit_string(work,op["event"],op["key"],op["before"])
            require(delta==-op["layout_delta"],"reverse layout delta mismatch")
        else:
            require(r["payload_hex"]==op["after_bits"],"receipt bits mismatch")
            work=scalar_edit(work,op["event"],op["key"],bytes.fromhex(op["before_bits"]))
    require(digest(work)==receipt["source_sha256"],"undo source hash mismatch")
    return work

def sample_value(r):
    tag=r["tag"];v=r["value"]
    if tag==2:return v+1 if v<2**31-1 else v-1
    if tag==3:return not v
    if tag==4:return 1.25 if v!=1.25 else -2.5
    return v+"_TXTEST_"

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"skipped"};files.append(row)
        try:
            data=p.read_bytes();g,rs,_=inspect(data);targets=Counter(v for _,v in extract(data)["slots"] if v)
            selected={}
            for r in rs:
                tag=r["tag"]
                if r["owner"]=="actor" or tag not in TAGS or tag in selected:continue
                if tag==5 and (len(r["value"].encode("utf-8"))>65527 or targets[Reader(data).ptr(r["offset"]+16)]!=1):continue
                selected[tag]=r
            if not selected:counts["skipped"]+=1;continue
            # Reverse numerical types and a layout-changing string in a single transaction.
            plan={"schema":"acnh-eventflow-edit-plan-v1","source_sha256":digest(data),"edits":[
                {"event":r["index"],"key":r["key"],"tag":tag,"expected":r["value"],"value":sample_value(r)}
                for tag,r in sorted(selected.items())]}
            result,receipt=apply(data,plan);require(undo(result,receipt)==data,"reverse mismatch")
            require(result!=data,"test made no change")
            # Deliberate stale precondition must reject the entire plan.
            stale=copy.deepcopy(plan);stale["source_sha256"]="0"*64
            try:apply(data,stale)
            except ValueError:pass
            else:raise ValueError("stale plan accepted")
            row.update(status="ok",tags=sorted(selected),edits=len(selected),sha256=digest(data),modified_sha256=digest(result),receipt=receipt)
            counts["ok"]+=1;counts["edits"]+=len(selected);counts["multi_parameter_files"]+=len(selected)>1
            counts["mixed_scalar_string_files"]+=5 in selected and len(selected)>1
            for tag in selected:counts["tag_"+str(tag)]+=1
        except Exception as e:row.update(status="failed",error=f"{type(e).__name__}: {e}");counts["failed"]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-transaction-audit-v1","sources":len(files),"counts":dict(counts),"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]>0 and counts["failed"]==0,"corpus transaction failed")

def write_new(path,data):
    # No replacement of an existing path. Temporary file is in same directory.
    fd,tmp=tempfile.mkstemp(prefix=".eventflow-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)
    finally:os.unlink(tmp)

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-transactions"))
    q=sub.add_parser("apply");q.add_argument("--input",type=Path,required=True);q.add_argument("--plan",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True)
    q=sub.add_parser("undo");q.add_argument("--input",type=Path,required=True);q.add_argument("--receipt",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    elif a.mode=="apply":
        require(len({a.input.resolve(),a.output.resolve(),a.receipt.resolve(),a.plan.resolve()})==4,"paths must differ")
        require(not a.output.exists() and not a.receipt.exists(),"destination exists")
        result,receipt=apply(a.input.read_bytes(),json.loads(a.plan.read_text("utf-8")))
        # Publish receipt first. If binary publication fails, remove our receipt.
        write_new(a.receipt,(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n").encode())
        try:write_new(a.output,result)
        except Exception:a.receipt.unlink();raise
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing in-place undo")
        write_new(a.output,undo(a.input.read_bytes(),json.loads(a.receipt.read_text("utf-8"))))
