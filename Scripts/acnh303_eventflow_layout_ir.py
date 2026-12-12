#!/usr/bin/env python3
"""BFEVFL v3 fixed-layout reversible IR and relocation-table audit.
No input file is modified; no runtime relocation or game execution.
"""
from __future__ import annotations
import argparse,base64,hashlib,json,struct
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_asset_batch import parse_evfl

def digest(b):return hashlib.sha256(b).hexdigest()
def encode(b):return base64.b64encode(b).decode("ascii")
def decode(s):return base64.b64decode(s,validate=True)

def extract(data):
    r=Reader(data)
    require(r.raw(0,8)==b"BFEVFL\0\0" and r.num(8,2)==0x300 and r.num(12,2)==0xfeff,"v3 LE required")
    require(r.num(20,2)==0 and r.num(28,4)==len(data),"unrelocated complete file required")
    p=r.num(24,4)
    require(72<=p<=len(data)-40 and p%8==0,"RELT offset")
    require(r.raw(p,4)==b"RELT" and r.num(p+4,4)==p,"RELT header")
    require(r.num(p+8,4)==1,"only one relocation section supported")
    alt=r.num(p+16,8);base=r.num(p+24,4);end=r.num(p+28,4)
    skip=r.num(p+32,4);n=r.num(p+36,4)
    require(alt==base==skip==0 and 72<=end<=p,"unsupported relocation section")
    require(p+40+8*n<=len(data),"RELT entries bounds")
    groups=[];slots={}
    for i in range(n):
        q=p+40+i*8;s=r.num(q,4);mask=r.num(q+4,4)
        require(mask!=0 and s%8==0,"invalid relocation group")
        groups.append([s,mask])
        for bit in range(32):
            if not mask>>bit&1:continue
            off=s+8*bit
            require(off+8<=end and off not in slots,"relocation slot bounds/duplicate")
            target=r.ptr(off)
            require(target==0 or target<end,"relocation target bounds")
            slots[off]=target
    # Split data into non-pointer spans and independently stored slot values.
    # No opaque copy of the complete BFEVFL is embedded in the IR.
    spans=[];cursor=0
    for off in sorted(slots):
        if off>cursor:spans.append([cursor,encode(data[cursor:off])])
        cursor=off+8
    if cursor<p:spans.append([cursor,encode(data[cursor:p])])
    return {"schema":"acnh-bfevfl-layout-ir-v1","sha256":digest(data),"size":len(data),"relt_offset":p,
            "relt_header_reserved":r.num(p+12,4),"section":{"alternate":alt,"base":base,"end":end,"skip":skip},
            "groups":groups,"slots":[[k,v] for k,v in sorted(slots.items())],"spans":spans,
            "relt_trailer":encode(data[p+40+8*n:])}

def rebuild(ir):
    require(ir["schema"]=="acnh-bfevfl-layout-ir-v1","schema")
    p=ir["relt_offset"];size=ir["size"]
    require(72<=p<=size-40,"layout bounds")
    b=bytearray(p);intervals=[]
    for off,s in ir["spans"]:
        v=decode(s);require(0<=off<=p-len(v) and v,"span bounds")
        intervals.append((off,off+len(v)));b[off:off+len(v)]=v
    expected=set()
    for start,mask in ir["groups"]:
        require(0<mask<2**32 and start>=0 and start%8==0,"group")
        for bit in range(32):
            if mask>>bit&1:
                off=start+8*bit;require(off not in expected,"group overlap");expected.add(off)
    actual=set()
    end=ir["section"]["end"]
    for off,target in ir["slots"]:
        require(off not in actual and off+8<=end and off>=0 and 0<=target<end,"slot bounds")
        actual.add(off);intervals.append((off,off+8));struct.pack_into("<Q",b,off,target)
    require(actual==expected,"slot/group disagreement")
    cursor=0
    for start,stop in sorted(intervals):
        require(start==cursor,"span gap or overlap");cursor=stop
    require(cursor==p,"incomplete data")
    s=ir["section"];groups=ir["groups"]
    table=struct.pack("<4sIIIQIIII",b"RELT",p,1,ir["relt_header_reserved"],s["alternate"],s["base"],s["end"],s["skip"],len(groups))
    table+=b"".join(struct.pack("<II",x,y) for x,y in groups)
    result=bytes(b)+table+decode(ir["relt_trailer"])
    require(len(result)==size,"file size changed")
    require(struct.unpack_from("<II",result,24)==(p,size),"header mismatch")
    return result

def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    files=[];counts=Counter()
    with (out/"layout_ir.jsonl").open("w",encoding="utf-8") as stream:
        for p in sorted((root/ROM).rglob("*.bfevfl")):
            rel=p.relative_to(root/ROM);row={"source":rel.as_posix(),"status":"failed"}
            files.append(row)
            try:
                data=p.read_bytes();ir=extract(data)
                # Exercise serialized IR, not a retained byte buffer.
                encoded=json.dumps(ir,separators=(",",":"),sort_keys=True)
                result=rebuild(json.loads(encoded))
                require(digest(result)==ir["sha256"] and data==result,"byte identity")
                graph=parse_evfl(result);Reader(result).read(graph)
                row.update(status="ok",size=len(result),sha256=ir["sha256"],slots=len(ir["slots"]),groups=len(ir["groups"]))
                counts["pointer_slots"]+=len(ir["slots"]);counts["null_slots"]+=sum(v==0 for _,v in ir["slots"])
                counts["relocation_groups"]+=len(ir["groups"]);counts["source_bytes"]+=len(data)
                stream.write(json.dumps({"source":rel.as_posix(),"ir":ir},separators=(",",":"))+"\n")
            except Exception as e:row["error"]=f"{type(e).__name__}: {e}"
            counts[row["status"]]+=1
            print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-layout-roundtrip-v1","sources":len(files),"counts":dict(counts),"layout_preserving":True,"arbitrary_relayout_supported":False,"runtime_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]==875,"full roundtrip failed")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-layout-ir"));a=p.parse_args();run(a.root,a.out)
