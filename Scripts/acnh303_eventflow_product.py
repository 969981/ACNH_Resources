#!/usr/bin/env python3
"""Independent EventFlow Info BYML v3 writer and dependency-generation audit."""
from __future__ import annotations
import argparse,json,struct
from collections import Counter,deque
from pathlib import Path
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir,compile_ir
from acnh303_eventflow_scope_order import traverse
from acnh303_eventflow_transactions import exact_json,write_new
from acnh303_eventflow_layout_ir import digest
from acnh_formats import parse_byml

def byml(root,version=3):
    """Restricted little-endian map/list/string writer, no arbitrary BYML types."""
    require(version==3 and isinstance(root,(dict,list)),"BYML v3 root required")
    keys=set();values=set()
    def collect(x,depth=0):
        require(depth<=64,"BYML depth")
        if type(x)==dict:
            for k,v in x.items():
                require(type(k)==str and "\0" not in k,"invalid key");keys.add(k);collect(v,depth+1)
        elif type(x)==list:
            for v in x:collect(v,depth+1)
        elif type(x)==str:
            require("\0" not in x,"invalid string");values.add(x)
        else:raise ValueError("unsupported BYML value")
    collect(root);ks=sorted(keys,key=lambda x:x.encode("utf-8"));vs=sorted(values,key=lambda x:x.encode("utf-8"))
    ki={k:i for i,k in enumerate(ks)};vi={v:i for i,v in enumerate(vs)};b=bytearray(16)
    def alloc(data):
        b.extend(bytes((-len(b))%4));p=len(b);b.extend(data);return p
    def u24(n):
        require(type(n)==int and 0<=n<2**24,"u24 bounds");return n.to_bytes(3,"little")
    def table(names):
        p=alloc(b"\xc2"+u24(len(names))+bytes(4*(len(names)+1)))
        for i,name in enumerate(names):
            struct.pack_into("<I",b,p+4+4*i,len(b)-p);b.extend(name.encode("utf-8")+b"\0")
        struct.pack_into("<I",b,p+4+4*len(names),len(b)-p)
        return p
    def value(x):
        if type(x)==str:return 0xa0,vi[x]
        if type(x)==dict:
            names=sorted(x,key=lambda k:ki[k]);p=alloc(b"\xc1"+u24(len(names))+bytes(8*len(names)))
            for i,k in enumerate(names):
                t,v=value(x[k]);q=p+4+8*i;b[q:q+4]=u24(ki[k])+bytes([t]);struct.pack_into("<I",b,q+4,v)
            return 0xc1,p
        if type(x)==list:
            base=(4+len(x)+3)&~3;p=alloc(b"\xc0"+u24(len(x))+bytes(base-4+4*len(x)))
            for i,item in enumerate(x):
                t,v=value(item);b[p+4+i]=t;struct.pack_into("<I",b,p+base+4*i,v)
            return 0xc0,p
        raise ValueError("unsupported value")
    kp=table(ks);vp=table(vs);_,rp=value(root)
    struct.pack_into("<2sHIII",b,0,b"YB",version,kp,vp,rp)
    result=bytes(b);parsed=parse_byml(result)
    require(parsed["version"]==version and exact_json(parsed["root"],root),"BYML roundtrip mismatch")
    return result

def dependencies(irs):
    direct={}
    for ir in irs:
        flow=ir["flowchart"];events=ir["events"]
        for e in ir["entries"]:
            key=(flow,e["name"]);require(key not in direct,"duplicate entry")
            ordered=traverse(events,e["main_event"])[1]
            require(ordered==e["subflows"],"IR dependency order mismatch")
            direct[key]=[(events[i]["flowchart"] or flow,events[i]["entrypoint"]) for i in ordered]
    require(all(x in direct for a in direct.values() for x in a),"unresolved SubFlow")
    return direct

def order(direct,key,mode):
    seen={key};files={key[0]};out=[]
    def add(f):
        if f not in files:files.add(f);out.append(f)
    if mode=="direct":
        for f,e in direct[key]:add(f)
        return out
    if mode=="dfs":
        pending=list(reversed(direct[key]))
        while pending:
            x=pending.pop();add(x[0])
            if x in seen:continue
            seen.add(x);pending.extend(reversed(direct[x]))
    elif mode=="bfs":
        q=deque(direct[key])
        while q:
            x=q.popleft();add(x[0])
            if x in seen:continue
            seen.add(x);q.extend(direct[x])
    elif mode=="direct_first":
        # Record every immediate file before recursively exploring its entries.
        stack=[key];seen=set()
        while stack:
            x=stack.pop()
            if x in seen:continue
            seen.add(x)
            for f,e in direct[x]:add(f)
            stack.extend(reversed(direct[x]))
    elif mode=="ascending":
        return sorted(order(direct,key,"dfs"))
    else:raise ValueError("unknown ordering mode")
    return out

def unpack_product(root):
    result={}
    for f,entries in root.items():
        require(type(entries)==dict,"invalid product flow")
        for e,v in entries.items():
            require(v==[] or type(v)==dict and set(v)=={"subfile"} and type(v["subfile"])==list,"invalid product entry")
            a=[] if v==[] else v["subfile"]
            require(all(type(x)==str for x in a) and len(set(a))==len(a),"invalid dependency list")
            result[f,e]=a
    return result

def product_tree(rows):
    root={}
    for (f,e),v in sorted(rows.items()):
        root.setdefault(f,{})[e]={"subfile":v} if v else []
    return root

def compare(direct,original):
    require(set(direct)==set(original),"entry catalog mismatch")
    modes=("direct","dfs","bfs","direct_first","ascending")
    counts={m:Counter() for m in modes};rows=[];candidates={m:{} for m in modes}
    for key,actual in sorted(original.items()):
        variants={m:order(direct,key,m) for m in modes}
        for m,v in variants.items():
            candidates[m][key]=v;c=counts[m]
            c["exact_order"]+=actual==v;c["exact_set"]+=set(actual)==set(v)
            c["missing_indices"]+=len(set(actual)-set(v));c["extra_indices"]+=len(set(v)-set(actual))
            c["dependencies"]+=len(v)
        if any(v!=actual for v in variants.values()):
            rows.append({"flow":key[0],"entry":key[1],"original":actual,"candidates":variants})
    return counts,candidates,rows

def run(root,out):
    out.mkdir(parents=True,exist_ok=False);base=root/ROM;irs=[]
    for p in sorted(base.rglob("*.bfevfl")):irs.append(read_ir(p.read_bytes(),preserve_case_order=True))
    require(len(irs)==875,"corpus count")
    product=(base/"Info/EventFlowInfoProduct.byml").read_bytes();bind=(base/"Info/BindInfo.byml").read_bytes()
    pt=parse_byml(product);bt=parse_byml(bind)
    require(pt["version"]==bt["version"]==3 and pt["byteorder"]==bt["byteorder"]=="little","original BYML format")
    old=unpack_product(pt["root"]);direct=dependencies(irs);counts,candidates,rows=compare(direct,old)
    require(len(old)==5827 and sum(map(len,old.values()))==8000,"original product coverage")
    require(sum(len(a) for a in bt["root"].values())==127,"BindInfo coverage")
    # Always provide a semantic re-encode of original tables, separate from
    # algorithmic candidates. Never silently replace unmatched native data.
    preserved=byml(pt["root"]);bind_rebuilt=byml(bt["root"])
    (out/"EventFlowInfoProduct.preserved.byml").write_bytes(preserved);(out/"BindInfo.preserved.byml").write_bytes(bind_rebuilt)
    for m,v in candidates.items():
        (out/("EventFlowInfoProduct."+m+".byml")).write_bytes(byml(product_tree(v)))
    # A generated candidate is certified only if it reproduces the entire
    # original ordered list. Preserve evidence even when none matches.
    exact=[m for m,c in counts.items() if c["exact_order"]==len(old)]
    report={"schema":"acnh303-eventflow-product-audit-v1","flows":len(irs),"entries":len(old),"original_dependencies":sum(map(len,old.values())),
            "modes":{m:dict(c) for m,c in counts.items()},"exact_order_modes":exact,
            "product_original_sha256":digest(product),"product_preserved_sha256":digest(preserved),
            "bind_original_sha256":digest(bind),"bind_preserved_sha256":digest(bind_rebuilt),
            "product_preserved_bytes":len(preserved),"bind_preserved_bytes":len(bind_rebuilt),"runtime_verified":False,"differences":rows}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="differences"},indent=2))
    require(counts["dfs"]["exact_set"]==counts["bfs"]["exact_set"]==counts["direct_first"]["exact_set"],"closure disagreement")

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-product"))
    q=sub.add_parser("encode");q.add_argument("--input",type=Path,required=True);q.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    else:
        require(a.input.resolve()!=a.output.resolve(),"refusing overwrite")
        write_new(a.output,byml(json.loads(a.input.read_text("utf-8"))))
