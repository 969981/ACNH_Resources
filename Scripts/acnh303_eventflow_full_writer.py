#!/usr/bin/env python3
"""Independent ACNH v3 semantic IR -> BFEVFL writer (no source binary required)."""
from __future__ import annotations
import argparse,copy,json,struct
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_asset_batch import parse_evfl
from acnh303_eventflow_raw_types import Reader,ROM,require
from acnh303_eventflow_layout_ir import extract,digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_metadata_audit import metadata
from acnh303_eventflow_container_edit import pascal
from acnh303_eventflow_dic import build,serialize
from acnh303_eventflow_literal_edit import groups_for
from acnh303_eventflow_transactions import scalar_bytes,scalar_value,exact_json,write_new
from acnh303_eventflow_node_builder import index16

SCHEMA="acnh-eventflow-semantic-ir-v1"
KINDS={"ActionEvent":0,"SwitchEvent":1,"ForkEvent":2,"JoinEvent":3,"SubFlowEvent":4}

def read_ir(data,preserve_case_order=False):
    g=parse_evfl(data);r=Reader(data);rows=r.read(g);m=metadata(data,g)
    f=r.ptr(r.ptr(40));ap=r.ptr(f+40);params=defaultdict(list)
    for x in rows:
        t=x["tag"];require(t in (0,2,3,4,5,12),"unsupported tag")
        p={k:x[k] for k in ("key","tag","value")}
        if t in (2,3,4):p["bits"]=x["payload_hex"]
        params[x["owner"],x["index"]].append(p)
    actors=[]
    for i,a in enumerate(g["actors"]):
        p=ap+56*i
        actors.append({"name":r.text(r.ptr(p)),"secondary":r.text(r.ptr(p+8)),
                       "argument":a["argument_name"],"entry":m["actors"][i]["entry"],
                       "concurrent_clips":m["actors"][i]["concurrent_clips"],
                       "actions":a["actions"],"queries":a["queries"],"params":params["actor",i]})
    # Preserve numeric actor and operation indices, even if text aliases exist.
    ep=r.ptr(f+48);events=[]
    for e in g["events"]:
        i=e["index"];p=ep+40*i;x={k:v for k,v in e.items() if k not in ("index","params","actor","action","query")}
        if e["type"] in ("ActionEvent","SwitchEvent"):
            x["actor_index"]=r.num(p+12,2);x["operation_index"]=r.num(p+14,2)
        if preserve_case_order and e["type"]=="SwitchEvent":
            cp=r.ptr(p+24);x["cases"]=[{"value":r.num(cp+8*j,4),"target":r.num(cp+8*j+4,2)} for j in range(r.num(p+10,2))]
        if e["type"] in ("ActionEvent","SwitchEvent","SubFlowEvent"):x["params"]=params[e["type"],i]
        events.append(x)
    entries=[]
    for e in g["entrypoints"]:
        x=m["entries"][e["name"]]
        entries.append({"name":e["name"],"main_event":e["main_event"],"subflows":x["subflow_indices"],
                        "variables":[{"key":k,"tag":v["tag"],"record_hex":v["raw_hex"]} for k,v in x["variables"].items()],
                        "reserved":x["reserved"]})
    result={"schema":SCHEMA,"name":g["event_flow_name"],"flowchart":g["flowchart_name"],
            "actors":actors,"events":events,"entries":entries}
    if preserve_case_order:result["case_order"]="native"
    return result

class Writer:
    def __init__(self,compact_literals=False):
        self.b=bytearray(72);self.ptrs={};self.strings={};self.dics=[]
        self.compact_literals=compact_literals;self.pending_literals=[]
    def literal(self,p,s):
        raw=pascal(s)
        if self.compact_literals:self.pending_literals.append((p,raw))
        else:self.link(p,self.alloc(raw,2))
    def alloc(self,data,alignment=8):
        self.b.extend(bytes((-len(self.b))%alignment));p=len(self.b);self.b.extend(data);return p
    def link(self,p,v):
        require(p%8==0 and p not in self.ptrs and p not in self.strings,"pointer collision")
        self.ptrs[p]=v
    def string(self,p,s):
        pascal(s);require(p%8==0 and p not in self.ptrs and p not in self.strings,"string pointer collision");self.strings[p]=s
    def dic(self,names):
        tree=build(names);p=self.alloc(serialize(tree,{x["name"]:0 for x in tree}))
        for i,x in enumerate(tree):self.string(p+16+16*i,x["name"])
        return p
    def params(self,rows):
        require(isinstance(rows,list) and len(rows)<=65535,"parameter count")
        if not rows:return 0
        names=[x["key"] for x in rows];c=self.alloc(struct.pack("<BBHIQ",1,0,len(rows),0,0)+bytes(8*len(rows)))
        self.link(c+8,self.dic(names))
        for i,x in enumerate(rows):
            t=x["tag"];v=x["value"];require(type(t)==int and t in (0,2,3,4,5,12),"parameter tag")
            n=2 if t==12 else 1
            if t in (2,3,4):
                bits=bytes.fromhex(x["bits"]) if "bits" in x else scalar_bytes(t,v)
                require(exact_json(scalar_value(t,bits),v),"scalar bits mismatch")
                payload=bits
            else:payload=bytes(8*n)
            a=self.alloc(struct.pack("<BBHIQ",t,0,n,0,0)+payload);self.link(c+16+8*i,a)
            if t in (0,5):self.literal(a+16,v)
            if t==12:
                require(isinstance(v,dict) and set(v)=={"name","sub_name"},"actor identifier")
                self.literal(a+16,v["name"]);self.literal(a+24,v["sub_name"])
        return c
    def finish(self,f,name):
        for p,raw in self.pending_literals:self.link(p,self.alloc(raw,2))
        self.b.extend(bytes((-len(self.b))%8));ps=len(self.b)
        names=set(self.strings.values())|{name,""}
        # Original Nintendo ordering: reversed binary representation of UTF-8 integer.
        order=sorted(names,key=lambda s:bin(int.from_bytes(s.encode("utf-8"),"big"))[2:][::-1])
        require(order[0]=="","empty string first")
        self.b.extend(struct.pack("<4sIQI",b"STR ",0,0,len(names)-1))
        offsets={}
        for s in order:offsets[s]=self.alloc(pascal(s),2)
        self.b.extend(bytes((-len(self.b))%2))
        for p,s in self.strings.items():self.ptrs[p]=offsets[s]
        for p,v in self.ptrs.items():struct.pack_into("<Q",self.b,p,v)
        struct.pack_into("<I",self.b,16,offsets[name]+2)
        struct.pack_into("<I",self.b,f+4,ps-f)
        data_end=len(self.b);self.b.extend(bytes((-len(self.b))%8));rp=len(self.b)
        groups=groups_for(self.ptrs)
        self.b.extend(struct.pack("<4sIIIQIIII",b"RELT",rp,1,0,0,0,data_end,0,len(groups)))
        self.b.extend(b"".join(struct.pack("<II",*x) for x in groups))
        struct.pack_into("<II",self.b,24,rp,len(self.b))
        result=bytes(self.b)
        require(dict(extract(result)["slots"])==self.ptrs,"writer relocation mismatch")
        return result

def compile_ir(ir,compact_literals=False):
    require(ir.get("schema")==SCHEMA,"IR schema")
    name=ir["name"];flow=ir["flowchart"];pascal(name);require(bool(flow),"empty flowchart name");pascal(flow)
    actors=ir["actors"];events=ir["events"];entries=ir["entries"]
    require(all(isinstance(x,list) and len(x)<=65535 for x in (actors,events,entries)),"array size")
    counts=[len(actors),sum(len(a["actions"]) for a in actors),sum(len(a["queries"]) for a in actors),len(events),len(entries)]
    require(all(v<=65535 for v in counts),"flowchart count overflow")
    enames=[e["name"] for e in entries]
    require(len(enames)==len(set(enames)),"duplicate entry")
    w=Writer(compact_literals=compact_literals);b=w.b
    struct.pack_into("<8sHBBHBB",b,0,b"BFEVFL\0\0",0x300,0,0,0xfeff,3,0)
    struct.pack_into("<HHI",b,32,1,0,0)
    fa=w.alloc(bytes(8));w.link(40,fa);w.link(48,w.dic([flow]));w.link(56,0);w.link(64,w.dic([]))
    f=w.alloc(bytes(72));require(f<=65535,"first block offset")
    w.link(fa,f);struct.pack_into("<H",b,22,f);b[f:f+4]=b"EVFL"
    struct.pack_into("<5H",b,f+16,*counts);w.string(f+32,flow)
    ap=w.alloc(bytes(56*len(actors))) if actors else 0
    ep=w.alloc(bytes(40*len(events))) if events else 0
    ed=w.dic(enames);ip=w.alloc(bytes(32*len(entries))) if entries else 0
    for off,v in ((40,ap),(48,ep),(56,ed),(64,ip)):w.link(f+off,v)
    for i,a in enumerate(actors):
        p=ap+56*i
        for off,k in ((0,"name"),(8,"secondary"),(16,"argument")):w.string(p+off,a[k])
        for off,cnt,k in ((24,48,"actions"),(32,50,"queries")):
            names=a[k];require(len(names)<=65535,"declaration count")
            q=w.alloc(bytes(8*len(names))) if names else 0;w.link(p+off,q)
            for j,s in enumerate(names):w.string(q+8*j,s)
            struct.pack_into("<H",b,p+cnt,len(names))
        c=w.params(a["params"])
        if c:w.link(p+40,c)
        owner=a["entry"];require(owner is None or owner in enames,"actor entry binding")
        struct.pack_into("<HH",b,p+52,65535 if owner is None else enames.index(owner),a["concurrent_clips"])
    for i,e in enumerate(events):
        p=ep+40*i;t=e["type"];require(t in KINDS,"event kind")
        w.string(p,e["name"]);b[p+8]=KINDS[t]
        if t in ("ActionEvent","SwitchEvent"):
            a=index16(e["actor_index"],len(actors));decl=actors[a]["actions" if t=="ActionEvent" else "queries"]
            op=index16(e["operation_index"],len(decl));struct.pack_into("<HH",b,p+12,a,op)
        if t in ("ActionEvent","JoinEvent","SubFlowEvent"):
            struct.pack_into("<H",b,p+10,index16(e["next"],len(events),True))
        if t=="SwitchEvent":
            cs=e["cases"];require(len(cs)<=65535 and len({x["value"] for x in cs})==len(cs),"switch cases")
            q=w.alloc(b"".join(struct.pack("<IHH",x["value"],index16(x["target"],len(events)),0) for x in cs)) if cs else 0
            w.link(p+24,q);struct.pack_into("<H",b,p+10,len(cs))
        if t=="ForkEvent":
            fs=e["forks"];join=index16(e["join"],len(events));require(0<len(fs)<=65535 and events[join]["type"]=="JoinEvent","fork structure")
            q=w.alloc(b"".join(struct.pack("<H",index16(x,len(events))) for x in fs));w.link(p+16,q)
            struct.pack_into("<HH",b,p+10,len(fs),join)
        if t=="SubFlowEvent":
            require(bool(e["entrypoint"]),"empty subflow entry");w.string(p+24,e["flowchart"]);w.string(p+32,e["entrypoint"])
        if t in ("ActionEvent","SwitchEvent","SubFlowEvent"):
            c=w.params(e["params"])
            if c:w.link(p+16,c)
    for i,e in enumerate(entries):
        p=ip+32*i;deps=e["subflows"];vs=e["variables"]
        require(len(deps)<=65535 and len(vs)<=65535,"entry metadata count")
        require(all(type(x)==int and 0<=x<len(events) and events[x]["type"]=="SubFlowEvent" for x in deps),"subflow index")
        q=w.alloc(b"".join(struct.pack("<H",x) for x in deps)) if deps else 0;w.link(p,q)
        if vs:
            d=w.dic([x["key"] for x in vs]);records=[]
            for x in vs:
                raw=bytes.fromhex(x["record_hex"]);require(len(raw)==16,"variable record width")
                count,tag=struct.unpack_from("<HH",raw,8)
                require(count==1 and tag==x["tag"] and tag in (2,3,4),"variable type")
                records.append(raw)
            w.link(p+8,d);w.link(p+16,w.alloc(b"".join(records)))
        else:w.link(p+16,0)
        require(e["reserved"]==0,"entry reserved")
        struct.pack_into("<HHHH",b,p+24,len(deps),len(vs),index16(e["main_event"],len(events),True),0)
    result=w.finish(f,name)
    return result

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);counts=Counter();files=[]
    with (out/"semantic_ir.jsonl").open("w",encoding="utf-8") as stream:
        for p in sorted((root/ROM).rglob("*.bfevfl")):
            row={"source":p.relative_to(root/ROM).as_posix(),"status":"failed"};files.append(row)
            try:
                data=p.read_bytes();ir=read_ir(data)
                line=json.dumps(ir,ensure_ascii=False,sort_keys=False,allow_nan=False)
                ir=json.loads(line);result=compile_ir(ir)
                require(exact_json(read_ir(result),ir),"semantic IR mismatch")
                sem=audit(result);require(not sem["unknown"] and not sem["unregistered_nonzero"],"pointer classification")
                require(compile_ir(ir)==result,"nondeterministic writer")
                stream.write(json.dumps({"source":row["source"],"ir":ir},ensure_ascii=False,separators=(",",":"))+"\n")
                dst=out/"rebuilt"/row["source"];dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(result)
                counts["ok"]+=1;counts["actors"]+=len(ir["actors"]);counts["events"]+=len(ir["events"]);counts["entries"]+=len(ir["entries"])
                counts["parameters"]+=sum(len(x.get("params",[])) for x in ir["actors"]+ir["events"])
                counts["variables"]+=sum(len(x["variables"]) for x in ir["entries"])
                counts["subflow_indices"]+=sum(len(x["subflows"]) for x in ir["entries"])
                counts["original_bytes"]+=len(data);counts["rebuilt_bytes"]+=len(result);counts["byte_identical"]+=data==result
                row.update(status="ok",original_sha256=digest(data),rebuilt_sha256=digest(result),original_bytes=len(data),rebuilt_bytes=len(result))
            except Exception as e:row["error"]=f"{type(e).__name__}: {e}";counts["failed"]+=1
            print(row["source"],row["status"],row.get("error",""),flush=True)
    report={"schema":"acnh303-eventflow-full-writer-v1","sources":len(files),"counts":dict(counts),"runtime_verified":False,"native_abi_verified":False,"files":files}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
    require(len(files)==875 and counts["ok"]==875 and counts["events"]==66521 and counts["entries"]==5827 and counts["parameters"]==97863,"full writer corpus failure")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-full-writer"))
    q=sub.add_parser("export");q.add_argument("--input",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--preserve-case-order",action="store_true")
    q=sub.add_parser("compile");q.add_argument("--input",type=Path,required=True);q.add_argument("--output",type=Path,required=True);q.add_argument("--compact-literals",action="store_true")
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        if a.mode=="export":write_new(a.output,(json.dumps(read_ir(a.input.read_bytes(),preserve_case_order=a.preserve_case_order),ensure_ascii=False,indent=2)+"\n").encode())
        else:
            ir=json.loads(a.input.read_text("utf-8"));result=compile_ir(ir,compact_literals=a.compact_literals);require(exact_json(read_ir(result,preserve_case_order=ir.get("case_order")=="native"),ir),"semantic IR mismatch")
            s=audit(result);require(not s["unknown"] and not s["unregistered_nonzero"],"pointer classification")
            write_new(a.output,result)
