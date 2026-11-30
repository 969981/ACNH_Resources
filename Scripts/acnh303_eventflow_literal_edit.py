#!/usr/bin/env python3
"""Experimental variable-length literal string editor with relocation rebuilding."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,decode,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_asset_batch import parse_evfl

def groups_for(slots):
    groups=[]
    for off in sorted(slots):
        require(off>=0 and off%8==0,"unaligned slot")
        if not groups or off-groups[-1][0]>=256:groups.append([off,1])
        else:groups[-1][1]|=1<<((off-groups[-1][0])//8)
    return groups

def shifted(pos,start,stop,delta):
    if pos==0:return 0
    require(not start<pos<stop,"pointer into replaced string interior")
    return pos+delta if pos>=stop else pos

def move_string(data,row,value):
    r=Reader(data);ir=extract(data);sem=audit(data)
    require(not sem["unknown"] and not sem["unregistered_nonzero"],"unclassified pointers")
    require(row["tag"]==5 and row["count"]==1,"only literal string supported")
    slot=row["offset"]+16;slots=dict(ir["slots"])
    require(slot in slots and slots[slot]!=0,"string pointer not registered")
    start=slots[slot];pool=sem["string_pool"]["offset"]
    require(start<pool and start in dict(sem["external_string_targets"]),"not an external literal")
    require([k for k,v in slots.items() if v==start]==[slot],"shared string target")
    old=r.text(start);require(old==row["value"],"stale parameter evidence")
    old_n=r.num(start,2);stop=start+old_n+3
    require(stop<=pool and r.raw(stop-1,1)==b"\0","invalid literal bounds")
    enc=value.encode("utf-8")
    require(len(enc)<=65535 and "\0" not in value,"unsupported literal")
    record=struct.pack("<H",len(enc))+enc+b"\0"
    # Delta is rounded up to an 8-byte multiple; existing suffix alignment
    # remains unchanged, even for odd UTF-8 lengths.
    old_len=stop-start;delta=((len(record)-old_len+7)//8)*8
    record+=bytes(old_len+delta-len(record))
    require(all(off+8<=start or off>=stop for off in slots),"pointer storage overlaps literal")
    require(all(not start<v<stop for v in slots.values()),"interior target")
    old_relt=ir["relt_offset"];old_end=ir["section"]["end"]
    require(stop<=old_end,"literal outside data section")
    b=bytearray(data[:start]+record+data[stop:old_relt])
    def move(p):return shifted(p,start,stop,delta)
    new_slots={move(k):move(v) for k,v in slots.items()}
    for off,v in new_slots.items():struct.pack_into("<Q",b,off,v)
    # Known non-RELT offsets: filename u32 (C string), first block u16,
    # RELT u32, file size u32, EVFL relative STR u32.
    f=r.ptr(r.ptr(40));new_f=move(f)
    struct.pack_into("<I",b,16,move(r.num(16,4)))
    struct.pack_into("<H",b,22,move(r.num(22,2)))
    struct.pack_into("<I",b,new_f+4,move(pool)-new_f)
    new_relt=move(old_relt);require(len(b)==new_relt and new_relt%8==0,"RELT alignment")
    gs=groups_for(new_slots);s=ir["section"]
    table=struct.pack("<4sIIIQIIII",b"RELT",new_relt,1,ir["relt_header_reserved"],s["alternate"],s["base"],move(old_end),s["skip"],len(gs))
    table+=b"".join(struct.pack("<II",*g) for g in gs)+decode(ir["relt_trailer"])
    struct.pack_into("<II",b,24,new_relt,len(b)+len(table))
    result=bytes(b)+table
    check=extract(result)
    require(dict(check["slots"])==new_slots,"rebased slots disagree")
    new_sem=audit(result)
    require(new_sem["roles"]==sem["roles"] and not new_sem["unknown"] and not new_sem["unregistered_nonzero"],"pointer roles changed")
    return result,delta

def graph_expected(g,row,value,old_data,new_data,delta):
    out=copy.deepcopy(g)
    if row["owner"]=="actor":obj=out["actors"][row["index"]]
    else:obj=out["events"][row["index"]]
    obj["params"][row["key"]]=value
    r=Reader(old_data);start=r.ptr(row["offset"]+16);stop=start+r.num(start,2)+3
    for e in out["entrypoints"]:
        for k in ("offset_08","offset_10"):
            e["acnh_extended_raw"][k]=shifted(e["acnh_extended_raw"][k],start,stop,delta)
    return out

def edit(data,event,key,value):
    g=parse_evfl(data);rows=Reader(data).read(g)
    candidates=[r for r in rows if r["owner"]!="actor" and r["index"]==event and r["key"]==key]
    require(len(candidates)==1,"event parameter not found")
    row=candidates[0];result,delta=move_string(data,row,value)
    new=parse_evfl(result)
    require(new==graph_expected(g,row,value,data,result,delta),"unexpected graph change")
    new_rows=Reader(result).read(new)
    def semantic(rs):
        return {(r["owner"],r["index"],r["key"]):(r["tag"],r["value"]) for r in rs}
    expected=semantic(rows);expected[row["owner"],event,key]=(5,value)
    require(semantic(new_rows)==expected,"typed parameter mismatch")
    return result,delta

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();rows=[]
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        data=p.read_bytes();g=parse_evfl(data);raw=Reader(data).read(g);ir=extract(data)
        targets=Counter(v for _,v in ir["slots"] if v)
        eligible=[r for r in raw if r["tag"]==5 and r["owner"]!="actor" and len(r["value"].encode("utf-8"))<=65519 and targets[Reader(data).ptr(r["offset"]+16)]==1]
        row={"source":p.relative_to(root/ROM).as_posix(),"status":"skipped_no_eligible_literal"};rows.append(row)
        if eligible:
            r=eligible[0];row.update(event=r["index"],key=r["key"])
            try:
                changed,delta=edit(data,r["index"],r["key"],r["value"]+"_EVFL_TEST_00001")
                require(delta==16,"expected growth")
                restored,back=edit(changed,r["index"],r["key"],r["value"])
                require(back==-16,"expected shrink")
                original_ir=extract(data);restored_ir=extract(restored)
                # RELT grouping may be canonicalized; require exact original
                # pointer map and all bytes before RELT (including padding).
                require(original_ir["slots"]==restored_ir["slots"],"reverse pointer mismatch")
                # File size is derived from regenerated RELT group count.
                a=bytearray(data[:original_ir["relt_offset"]]);b=bytearray(restored[:restored_ir["relt_offset"]])
                a[28:32]=b[28:32]
                require(a==b,"reverse data bytes differ")
                row.update(status="ok",growth_delta=delta,shrink_delta=back,original_sha256=digest(data),restored_sha256=digest(restored),byte_identical=data==restored)
                counts["byte_identical_after_reverse"]+=data==restored
            except Exception as e:row.update(status="failed",error=f"{type(e).__name__}: {e}")
        counts[row["status"]]+=1
        print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-literal-edit-v1","sources":len(rows),"counts":dict(counts),"runtime_verified":False,"arbitrary_relayout_supported":False,"files":rows}
    (out/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(rows)==875 and counts["ok"]>0 and counts["failed"]==0,"literal edit corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-literal-edit"))
    q=sub.add_parser("edit");q.add_argument("--input",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--event",type=int,required=True);q.add_argument("--key",required=True);q.add_argument("--value",required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing in-place edit")
        result,delta=edit(a.input.read_bytes(),a.event,a.key,a.value)
        with a.output.open("xb") as f:f.write(result)
        print(json.dumps({"output":str(a.output),"layout_delta":delta,"sha256":digest(result)}))
