#!/usr/bin/env python3
"""Focused native vtable and reachable instruction audit, no live process access."""
from __future__ import annotations
import argparse,json
from collections import Counter,deque
from pathlib import Path
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_eventflow_layout_ir import digest
from acnh303_eventflow_raw_types import require
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM

SLIDE=0x100000
FOCUS={"EventFlowQueryIsMyVillage","EventFlowActionNetDemoNextStep","EventFlowActionNetDemoLock","EventFlowActionNetJoinSessionVillage","EventFlowQueryNetLockFailReason"}
def successors(i):
    m=i.mnemonic
    if m in ("ret","retaa","retab","br","braa","brab","eret","brk","udf"):return [],m
    if m=="b":return [i.operands[0].imm],"direct_branch"
    if m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
        return [i.address+4,i.operands[-1].imm],"conditional"
    if m=="bl":return [i.address+4],"direct_call"
    if m in ("blr","blraa","blrab"):return [i.address+4],"indirect_call"
    return [i.address+4],"fallthrough"

def walk(entry,read,cs,known,limit=1500,span=0x6000):
    """Do not traverse callees or other known entry points. Bounded static CFG."""
    pending=deque([entry]);seen={};gaps=[];calls=[];returns=[];edges=[]
    while pending and len(seen)<limit:
        p=pending.popleft()
        if p in seen:continue
        if p!=entry and p in known:
            gaps.append({"rva":p,"reason":"other_known_entry"});continue
        if abs(p-entry)>=span:
            gaps.append({"rva":p,"reason":"window_bound"});continue
        b=read(p,4);i=next(cs.disasm(b or b"",p),None)
        if i is None or i.size!=4:
            gaps.append({"rva":p,"reason":"unmapped_or_invalid"});continue
        targets,kind=successors(i)
        seen[p]={"rva":p,"ghidra_va":p+SLIDE,"bytes":b.hex(),"op":i.mnemonic+" "+i.op_str,"kind":kind}
        if kind=="direct_call":calls.append({"site":p,"target":i.operands[0].imm})
        elif kind=="indirect_call":calls.append({"site":p,"target":None})
        if kind.startswith("ret"):returns.append(p)
        if kind in ("br","braa","brab"):gaps.append({"rva":p,"reason":"unresolved_indirect_branch"})
        for q in targets:edges.append([p,q]);pending.append(q)
    if pending:gaps.append({"reason":"instruction_budget","pending":len(pending)})
    return {"entry_rva":entry,"entry_ghidra_va":entry+SLIDE,"instructions":[seen[p] for p in sorted(seen)],"edges":edges,"calls":calls,"returns":returns,"gaps":gaps,
            "single_ret":len(seen)==1 and seen[entry]["kind"]=="ret","bounded_static_cfg":True}

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((baseline/"eventflow-native-registry/summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-native-registry-join-v1" and prior["named_registered_records"]==2010,"baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==prior["elf_sha256"] and digest(nso)==prior["nso_sha256"],"binary identity")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def executable(a):return type(a)==int and start<=a<end and a%4==0
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def ptr(a):
        x=rel.get(a,{})
        return x.get("addend") if x.get("type") in ("RELR",1027) and x.get("symbol")==0 else None
    def readcode(a,n):return matched(a,n) if executable(a) and a+n<=end else None
    ops={x["name"]:x for x in prior["focus"] if x["name"] in FOCUS};require(set(ops)==FOCUS,"focus coverage")
    known=set();rows=[]
    # A contiguous executable pointer run is only a candidate extent.
    # Cap at +0x100; stop at a non-executable/non-matching slot or another known vtable.
    all_vts={v["vtable_rva"] for op in prior["operations"] for rec in op["registered_records"] for v in rec["vtable_candidates"]}
    for op in prior["operations"]:
        for rec in op["registered_records"]:
            known.add(rec["constructor_rva"])
            for v in rec["vtable_candidates"]:
                known.update(s["rva"] for s in v["dispatch_slots"].values())
    for name,x in sorted(ops.items()):
        require(len(x["evidence"])==1,"focus record ambiguity");rec=x["evidence"][0]["record"]
        vts={v["vtable_rva"] for v in rec["vtable_candidates"]};require(len(vts)==1,"focus vtable ambiguity")
        vt=next(iter(vts));slots=[];stop="cap"
        for off in range(0,0x100,8):
            if off and vt+off in all_vts:stop="other_known_vtable";break
            a=ptr(vt+off);b=matched(vt+off,8)
            if not executable(a) or b is None or matched(a,4) is None:stop="non_executable_or_unmatched_slot";break
            slots.append({"offset":off,"slot_rva":vt+off,"target_rva":a,"target_ghidra_va":a+SLIDE,"pointer_hex":b.hex()});known.add(a)
        require(slots,"empty vtable")
        rows.append({"name":name,"record_rva":rec["record_rva"],"constructor_rva":rec["constructor_rva"],"vtable_rva":vt,"candidate_slots":slots,"stop":stop})
    # Each unique entry is analyzed once; never decode following functions
    # just because their bytes are adjacent to a return instruction.
    functions={}
    for x in rows:
        for s in x["candidate_slots"]:
            a=s["target_rva"]
            if a not in functions:functions[a]=walk(a,readcode,cs,known)
            f=functions[a];s["single_ret"]=f["single_ret"];s["reachable_instructions"]=len(f["instructions"]);s["gap_count"]=len(f["gaps"])
    index={x["name"]:{s["offset"]:s for s in x["candidate_slots"]} for x in rows}
    demo=index["EventFlowActionNetDemoNextStep"]
    require(demo[0x40]["target_ghidra_va"]==0xd6fc9c and demo[0x40]["single_ret"],"NextStep +40 drift")
    require(demo[0x58]["target_ghidra_va"]==0xad94ac and demo[0x58]["single_ret"],"NextStep +58 drift")
    my=index["EventFlowQueryIsMyVillage"][0x30];require(my["target_ghidra_va"]==0x10417e8 and not my["single_ret"],"IsMyVillage drift")
    report={"schema":"acnh303-eventflow-native-focus-cfg-v1","baseline_run":46561659704,"baseline_artifact":15446505386,
            "elf_sha256":digest(elf),"nso_sha256":digest(nso),"focus":rows,"functions":list(functions.values()),
            "counts":{"focus":len(rows),"candidate_slots":sum(len(x["candidate_slots"]) for x in rows),"distinct_targets":len(functions),
            "single_ret_targets":sum(x["single_ret"] for x in functions.values()),"instructions":sum(len(x["instructions"]) for x in functions.values())},
            "runtime_verified":False,"native_abi_verified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="functions"},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-native-focus"));a=p.parse_args();run(a.root,a.baseline,a.out)
