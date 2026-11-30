#!/usr/bin/env python3
"""Independent Nintendo DIC radix lookup and insertion-order tree reconstruction."""
from __future__ import annotations
import argparse,json,struct
from collections import Counter
from pathlib import Path

ROOT_BIT=0xffffffff

def bit(node):
    return -1 if node["bit"]==ROOT_BIT else node["bit"]

def key_number(name):
    return int.from_bytes(name.encode("utf-8"),"big")

def candidate(nodes,data):
    cur=nodes[0]["children"][0];prev=-1
    for _ in range(len(nodes)+1):
        if not 0<=cur<len(nodes):raise ValueError("child bounds")
        b=bit(nodes[cur])
        if b<=prev:return cur
        if b>len(nodes[cur]["name"].encode("utf-8"))*8+4096:raise ValueError("invalid bit index")
        prev=b;cur=nodes[cur]["children"][(data>>b)&1]
    raise ValueError("DIC traversal did not terminate")

def lookup(nodes,name):
    i=candidate(nodes,key_number(name))
    return i if nodes[i]["name"]==name else None

def build(names):
    nodes=[{"bit":ROOT_BIT,"children":[0,0],"name":""}]
    values=[0]
    for name in names:
        if not name or "\0" in name:raise ValueError("empty/NUL key")
        if len(nodes)>=65536:raise ValueError("u16 node index overflow")
        x=key_number(name);y=values[candidate(nodes,x)];d=x^y
        if not d:raise ValueError("duplicate key")
        b=(d&-d).bit_length()-1
        parent=0;branch=0;cur=nodes[0]["children"][0]
        while bit(nodes[cur])>bit(nodes[parent]) and bit(nodes[cur])<b:
            parent=cur;branch=(x>>bit(nodes[cur]))&1;cur=nodes[cur]["children"][branch]
        i=len(nodes);kids=[cur,cur];kids[(x>>b)&1]=i
        nodes.append({"bit":b,"children":kids,"name":name})
        values.append(x);nodes[parent]["children"][branch]=i
    return nodes

def serialize(nodes,string_offsets):
    """Serialize DIC at caller-assigned absolute string offsets; no allocator."""
    result=bytearray(struct.pack("<4sI",b"DIC ",len(nodes)-1))
    for n in nodes:
        result.extend(struct.pack("<IHHQ",n["bit"],*n["children"],string_offsets[n["name"]]))
    return bytes(result)

def audit(source,out):
    out.mkdir(parents=True,exist_ok=False)
    counts=Counter();roles=Counter();errors=[]
    with source.open(encoding="utf-8") as stream:
        for line in stream:
            f=json.loads(line);counts["files"]+=1
            for d in f["dictionaries"]:
                ns=d["nodes"];names=[n["name"] for n in ns[1:]]
                counts["dictionaries"]+=1;counts["nodes"]+=len(ns)
                counts["keys"]+=len(names);roles.update(d["roles"])
                try:
                    rebuilt=build(names)
                    for i,n in enumerate(ns):
                        if n["index"]!=i or lookup(ns,n["name"])!=i or lookup(rebuilt,n["name"])!=i:
                            raise ValueError("lookup mismatch "+n["name"])
                    counts["original_lookup_keys"]+=len(names)
                    counts["rebuilt_lookup_keys"]+=len(names)
                    counts["empty_root_lookups"]+=1
                    absent="__ACNH_DIC_MISSING__"
                    while absent in names:absent+="_"
                    if lookup(ns,absent) is not None or lookup(rebuilt,absent) is not None:
                        raise ValueError("unexpected missing-key match")
                    counts["negative_lookups"]+=1
                    offsets={n["name"]:n["string_offset"] for n in ns}
                    if serialize(ns,offsets)!=serialize(rebuilt,offsets):
                        raise ValueError("serialized node mismatch")
                    counts["exact_dictionary_records"]+=1
                except Exception as e:
                    errors.append({"source":f["source"],"offset":d["offset"],"error":str(e)})
    report={"schema":"acnh303-eventflow-dic-v1","counts":dict(counts),"roles":dict(roles),"errors":errors,"runtime_verified":False,"arbitrary_layout_supported":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if errors or counts["files"]!=875 or counts["keys"]!=104704 or counts["exact_dictionary_records"]!=51114:
        raise ValueError("corpus mismatch")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-dic"));a=p.parse_args();audit(a.input,a.out)
