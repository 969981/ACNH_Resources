#!/usr/bin/env python3
"""Read original BFEVFL v3 container type tags, offsets and payload bits."""
from __future__ import annotations
import argparse, hashlib, json, math, struct
from collections import Counter, defaultdict
from pathlib import Path

ROM=Path("e10617820db06889e1638499478da0de_NCA/1/EventFlow")
OLD=Path("UnPack/1/EventFlow")
TYPES={0:"Argument",1:"Container",2:"Int",3:"Bool",4:"Float",5:"String",6:"WString",7:"IntArray",8:"BoolArray",9:"FloatArray",10:"StringArray",11:"WStringArray",12:"ActorIdentifier",13:"CustomKey"}

def require(condition,message):
    if not condition: raise ValueError(message)

class Reader:
    def __init__(self,data): self.data=data
    def raw(self,p,n):
        require(0<=p<=len(self.data)-n and n>=0,"binary bounds")
        return self.data[p:p+n]
    def num(self,p,n): return int.from_bytes(self.raw(p,n),"little")
    def ptr(self,p): return self.num(p,8)
    def text(self,p):
        return self.raw(p+2,self.num(p,2)).decode("utf-8") if p else ""
    def dictionary(self,p):
        require(self.raw(p,4)==b"DIC ","dictionary magic")
        n=self.num(p+4,4)
        require(n<=65535,"dictionary count")
        self.raw(p,24+16*n)
        names=[self.text(self.ptr(p+32+16*i)) for i in range(n)]
        require(len(set(names))==len(names),"duplicate keys")
        return names
    def container(self,p):
        if not p: return []
        require(self.num(p,1)==1,"container type")
        n=self.num(p+2,2)
        names=self.dictionary(self.ptr(p+8))
        require(n==len(names),"container count")
        result=[]
        for i,k in enumerate(names):
            a=self.ptr(p+16+8*i)
            t=self.num(a,1); count=self.num(a+2,2); q=a+16
            header=self.raw(a,16)
            require(t in (0,2,3,4,5,7,8,9,10,12),f"unsupported type tag {t}")
            if t in (0,2,3,4,5): require(count==1,"scalar count")
            if t==12: require(count==2,"actor identifier count")
            width=8 if t in (0,5,10,12) else 4
            payload=self.raw(q,width*count)
            def value(j):
                x=q+j*width
                if t in (0,5,10,12): return self.text(self.ptr(x))
                if t in (2,7): return int.from_bytes(self.raw(x,4),"little",signed=True)
                if t in (3,8): return bool(self.num(x,4))
                f=struct.unpack("<f",self.raw(x,4))[0]
                return f if math.isfinite(f) else repr(f)
            values=[value(j) for j in range(count)]
            v=values if t in (7,8,9,10) else {"name":values[0],"sub_name":values[1]} if t==12 else values[0]
            result.append({"key":k,"ordinal":i,"offset":a,"container_offset":p,"tag":t,"type":TYPES[t],"count":count,"header_hex":header.hex(),"payload_hex":payload.hex(),"value":v})
        return result
    def read(self,g):
        require(self.raw(0,8)==b"BFEVFL\0\0" and self.num(8,2)==0x300 and self.num(12,2)==0xfeff,"v3 LE required")
        require(self.num(28,4)==len(self.data) and self.num(32,2)==1 and self.num(34,2)==0,"file header")
        f=self.ptr(self.ptr(40)); require(self.raw(f,4)==b"EVFL","flowchart magic")
        ac=self.num(f+16,2); ec=self.num(f+22,2)
        ap=self.ptr(f+40); ep=self.ptr(f+48)
        require(self.text(self.ptr(f+32))==g["flowchart_name"],"flowchart name")
        require(ac==len(g["actors"]) and ec==len(g["events"]),"graph counts")
        result=[]
        def collect(owner,idx,name,operation,p,old):
            entries=self.container(p)
            require({r["key"] for r in entries}==set(old),"parameter key mismatch")
            for r in entries:
                v=old[r["key"]]
                # Match serialized values and distinguish bool/int strictly.
                require(json.dumps(v,sort_keys=True)==json.dumps(r["value"],sort_keys=True),f"value mismatch {owner} {idx} {r['key']}")
                result.append({"owner":owner,"index":idx,"name":name,"operation":operation,**r})
        for i,a in enumerate(g["actors"]):
            p=ap+56*i
            name=self.text(self.ptr(p)); sub=self.text(self.ptr(p+8))
            require(name+("["+sub+"]" if sub else "")==a["identifier"],"actor identity")
            collect("actor",i,a["identifier"],None,self.ptr(p+40),a.get("params",{}))
        for i,e in enumerate(g["events"]):
            p=ep+40*i; t=self.num(p+8,1)
            require(e["index"]==i and self.text(self.ptr(p))==e["name"],"event identity")
            require(0<=t<=4 and e["type"]==("ActionEvent","SwitchEvent","ForkEvent","JoinEvent","SubFlowEvent")[t],"event type")
            if t in (0,1,4):
                collect(e["type"],i,e["name"],e.get("action",e.get("query")),self.ptr(p+16),e.get("params",{}))
        return result

def run(root,out):
    if out.exists() and any(out.iterdir()): raise ValueError("output must be empty")
    out.mkdir(parents=True,exist_ok=True)
    tags=Counter(); owners=Counter(); operations=defaultdict(Counter); files=[]
    sources=sorted((root/ROM).rglob("*.bfevfl"))
    with (out/"parameters.jsonl").open("w",encoding="utf-8") as stream:
        for p in sources:
            rel=p.relative_to(root/ROM)
            row={"source":rel.as_posix(),"status":"failed"}
            files.append(row)
            try:
                raw=p.read_bytes()
                sha=hashlib.sha256(raw).hexdigest()
                old=json.loads((root/OLD/rel.with_suffix(".json")).read_text("utf-8"))
                require(sha==old["sha256"] and len(raw)==old["size"],"source hash/size")
                rows=Reader(raw).read(old["graph"])
                for r in rows:
                    stream.write(json.dumps({"source":rel.as_posix(),**r},ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n")
                    tags[r["type"]]+=1; owners[r["owner"]]+=1
                    if r["operation"] is not None:
                        operations[(r["owner"],r["operation"],r["key"])][r["type"]]+=1
                row.update(status="ok",sha256=sha,parameters=len(rows))
            except Exception as e: row["error"]=f"{type(e).__name__}: {e}"
            print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-raw-parameter-v1","sources":len(files),"ok":sum(r["status"]=="ok" for r in files),"type_counts":dict(tags),"owner_counts":dict(owners),"parameter_records":sum(tags.values()),"operation_parameter_keys":len(operations),"mixed_binary_type_keys":sum(len(c)>1 for c in operations.values()),"native_abi_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (out/"operation_types.json").write_text(json.dumps([{"owner":o,"operation":n,"parameter":k,"types":dict(c)} for (o,n,k),c in sorted(operations.items())],ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    return 0 if files and report["ok"]==len(files) else 1

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-raw-types"))
    a=p.parse_args()
    raise SystemExit(run(a.root,a.out))
