#!/usr/bin/env python3
"""Verify native network demo selector table and island identity predicate."""
import argparse,json
from collections import Counter,deque
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_native_focus import walk,successors
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir
from acnh303_eventflow_layout_ir import digest
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
SLIDE=0x100000
NAMES=("cSaveSuccess","cSaveFailed","cSaveDone","cStartArriveDemo","cArriveVisitor","cLeaveVisitor","cSeeOffVisitor")
STRINGS=(0x4851f28,0x4851f37,0x4851f45,0x4851f51,0x4851f64,0x4851f75,0x4851f85)
TABLE,BRANCH,BASE=0x4069c1c,0xc70220,0xc70224

def targets(data):
    require(len(data)==7,"seven table bytes required")
    return [BASE+4*b for b in data]

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-native-focus-cfg-v1" and prior["counts"]["instructions"]==1345,"V3.9 baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==prior["elf_sha256"] and digest(nso)==prior["nso_sha256"],"binary identity")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def readcode(a,n):
        return matched(a,n) if a%4==0 and start<=a and a+n<=end else None
    fs={f["entry_ghidra_va"]:f for f in prior["functions"]}
    demo,my=fs[0xd6fca0],fs[0x10417e8]
    for f in (demo,my):
        for i in f["instructions"]:
            b=readcode(i["rva"],4);require(b is not None and b.hex()==i["bytes"],"baseline instruction mismatch")
    ins={i["rva"]:i["op"].strip() for i in demo["instructions"]}
    checks={0xc70200:"cmp w8, #6",0xc70204:"b.hi #0xc704ec",0xc70208:"adrp x10, #0x4069000",
            0xc7020c:"add x10, x10, #0xc1c",0xc70210:"adr x11, #0xc70224",
            0xc70214:"ldrb w12, [x10, x8]",0xc70218:"add x11, x11, x12, lsl #2",BRANCH:"br x11"}
    require(all(ins.get(a)==v for a,v in checks.items()),"dispatch instruction drift")
    for n,a in zip(NAMES,STRINGS):
        require(matched(a,len(n)+1)==n.encode()+b"\0","Step string mismatch")
    data=matched(TABLE,7);require(data is not None,"table mismatch")
    ts=targets(data);require(all(readcode(t,4) is not None for t in ts),"invalid jump target")
    known={f["entry_rva"] for f in prior["functions"]}
    cases=[]
    for enum,t in enumerate(ts):
        f=walk(t,readcode,cs,known)
        cases.append({"enum":enum,"step":NAMES[enum],"table_byte":data[enum],"target_rva":t,"target_ghidra_va":t+SLIDE,"cfg":f})
    mi={i["rva"]:i["op"].strip() for i in my["instructions"]}
    require(mi[0xf418fc]=="bl #0x2569430" and mi[0xf41900]=="mov w8, #1" and mi[0xf41904]=="bic w0, w8, w0" and mi[0xf41914]=="mov w0, #1","query return drift")
    predicate=walk(0x2569430,readcode,cs,known)
    lookup=walk(0x24830c0,readcode,cs,known)
    rows=[];query=Counter();files=0
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        ir=read_ir(p.read_bytes(),preserve_case_order=True);files+=1
        for i,e in enumerate(ir["events"]):
            if e["type"] not in ("ActionEvent","SwitchEvent"):continue
            actor=ir["actors"][e["actor_index"]]
            name=actor["actions" if e["type"]=="ActionEvent" else "queries"][e["operation_index"]]
            if name=="EventFlowActionNetDemoNextStep":
                ps=e["params"];require(len(ps)==1 and ps[0]["key"]=="Step" and ps[0]["tag"]==5,"Step schema")
                v=ps[0]["value"];require(v in NAMES,"unknown Step")
                rows.append({"source":p.relative_to(root/ROM).as_posix(),"event":i,"step":v,"enum":NAMES.index(v)})
            elif name=="EventFlowQueryIsMyVillage":
                query[tuple(sorted(c["value"] for c in e["cases"]))]+=1
    require(files==875 and len(rows)==8 and sum(query.values())==303 and {x["step"] for x in rows}==set(NAMES),"corpus coverage")
    report={"schema":"acnh303-eventflow-native-step-v1","baseline_run":46562190190,"baseline_artifact":15445859838,
            "elf_sha256":digest(elf),"nso_sha256":digest(nso),"step_calls":rows,
            "query_case_domains":[{"cases":list(k),"calls":v} for k,v in sorted(query.items())],
            "table":{"rva":TABLE,"branch_rva":BRANCH,"base_rva":BASE,"raw_hex":data.hex(),"targets":ts},
            "cases":cases,"is_my_village":{"predicate_rva":0x2569430,"formula":"valid index: 1 & ~predicate(index); exhausted selector resolution: 1","predicate_cfg":predicate,"lookup_cfg":lookup},
            "runtime_verified":False,"native_abi_verified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("cases","is_my_village")},indent=2))
    print(json.dumps({"cases":[{"step":x["step"],"target_ghidra_va":hex(x["target_ghidra_va"]),"instructions":len(x["cfg"]["instructions"]),"gaps":x["cfg"]["gaps"]} for x in cases],"predicate_instructions":len(predicate["instructions"]),"predicate_calls":predicate["calls"],"predicate_gaps":predicate["gaps"],"lookup_instructions":len(lookup["instructions"]),"lookup_gaps":lookup["gaps"]},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-native-step"));a=p.parse_args();run(a.root,a.baseline,a.out)
