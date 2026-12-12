#!/usr/bin/env python3
"""Read-only evidence audit of candidate scene, demo and player permission interfaces."""
import argparse,json
from collections import Counter,defaultdict
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir
from acnh303_eventflow_arrival_evidence import operation
from acnh303_eventflow_native_focus import walk
from acnh303_eventflow_parallel_audit import walk as graph_walk
from acnh303_eventflow_layout_ir import digest
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va

SLIDE=0x100000
TARGETS={
"EventFlowQuerySystemCheckNowStage":287,
"EventFlowActionSystemFaderRelease":23,
"EventFlowActionPlayerDemoMove":21,
"EventFlowQueryPlayerCheckAI":15,
"EventFlowActionWaitFaderSleep":11,
"EventFlowQueryPlayerMoveValidateDestinationIsland":3,
"EventFlowQueryControllerIsConnected":2,
"EventFlowActionSpecialDemoEnd":1,
"EventFlowActionWaitSpecialDemoEnter":1,
}
KEY_FLOWS={"Demo_MainFieldLandingNet","System_Network","SNPC_rco_96_PlayerMoving"}
def describe(ir,i):
    e=ir["events"][i]
    return {"index":i,"operation":operation(ir,e),"type":e["type"],**{k:e[k] for k in ("next","cases","forks","join","params") if k in e}}

def entry_context(ir,i):
    return [e["name"] for e in ir["entries"] if i in graph_walk(ir["events"],e["main_event"])[0]]

def resource_audit(root):
    rows=defaultdict(list);counts=Counter();params=defaultdict(Counter);contexts={}
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        ir=read_ir(p.read_bytes(),preserve_case_order=True);counts["files"]+=1
        es=ir["events"]
        for i,e in enumerate(es):
            op=operation(ir,e)
            if op not in TARGETS:continue
            row={"flow":ir["flowchart"],**describe(ir,i),"reachable_from":entry_context(ir,i)}
            if e["type"]=="SwitchEvent":
                row["branch_targets"]=[{"value":c["value"],**describe(ir,c["target"])} for c in e["cases"]]
            elif e.get("next") is not None:row["next_node"]=describe(ir,e["next"])
            rows[op].append(row)
            for x in e.get("params",[]):params[op][json.dumps([x["key"],x["tag"],x["value"]],ensure_ascii=False,sort_keys=True)]+=1
        if ir["flowchart"] in KEY_FLOWS:
            contexts[ir["flowchart"]]={"entries":ir["entries"],"events":[describe(ir,i) for i in range(len(es))]}
    require(counts["files"]==875 and {k:len(v) for k,v in rows.items()}==TARGETS,"resource coverage")
    moves=rows["EventFlowQueryPlayerMoveValidateDestinationIsland"]
    require({x["flow"] for x in moves}=={"SNPC_rco_96_PlayerMoving"} and {x["index"] for x in moves}=={51,76,85},"moving context")
    ai=rows["EventFlowQueryPlayerCheckAI"]
    require(all(x["flow"].startswith("Player_GetDemo") and x["params"][0]["key"]=="PlayerEventFlowAI" for x in ai),"AI context")
    end=rows["EventFlowActionSpecialDemoEnd"][0]
    require(end["flow"]=="System_Network" and end["index"]==22 and "VisitEndMileGet" in end["reachable_from"] and end["params"][0]["value"]=="cReturnMulti","return context")
    # Independently retain the normal landing graph; do not infer that
    # a static route or a finished event proves free control at runtime.
    land=contexts["Demo_MainFieldLandingNet"]["events"]
    require(land[30]["forks"]==[22,2] and land[30]["join"]==31 and land[31]["next"]==7,"landing fork")
    require(land[33]["params"][0]["value"]=="cStartArriveDemo" and land[38]["params"][0]["value"]=="cArriveVisitor","arrival steps")
    require(land[7]["cases"]==[{"value":0,"target":8},{"value":1,"target":35}],"landing identity branches")
    return rows,params,contexts

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((baseline/"eventflow-native-registry/summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-native-registry-join-v1" and prior["named_registered_records"]==2010,"registry baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==prior["elf_sha256"] and digest(nso)==prior["nso_sha256"],"binary identity")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def executable(a):return type(a)==int and start<=a<end and a%4==0
    def readcode(a,n):return matched(a,n) if executable(a) and a+n<=end else None
    def ptr(a):
        x=rel.get(a,{})
        return x.get("addend") if x.get("type") in ("RELR",1027) and x.get("symbol")==0 else None
    selected={o["name"]:o for o in prior["operations"] if o["name"] in TARGETS}
    require(set(selected)==set(TARGETS),"native focus coverage")
    known=set();all_vts=set()
    for o in prior["operations"]:
        for rec in o["registered_records"]:
            known.add(rec["constructor_rva"])
            for v in rec["vtable_candidates"]:
                all_vts.add(v["vtable_rva"]);known.update(s["rva"] for s in v["dispatch_slots"].values())
    native=[]
    for name,o in sorted(selected.items()):
        require(o["calls"]==TARGETS[name] and o["status"]=="registered_unique_vtable_candidate","registry coverage "+name)
        recs=o["registered_records"];require(len(recs)==1,"ambiguous registry")
        rec=recs[0];vts={v["vtable_rva"] for v in rec["vtable_candidates"]};require(len(vts)==1,"ambiguous vtable")
        vt=next(iter(vts));slots=[];stop="cap"
        for off in range(0,0x100,8):
            if off and vt+off in all_vts:stop="other_known_vtable";break
            a=ptr(vt+off);b=matched(vt+off,8)
            if not executable(a) or b is None or readcode(a,4) is None:stop="non_executable_or_unmatched_slot";break
            slots.append({"offset":off,"rva":a,"ghidra_va":a+SLIDE,"pointer_hex":b.hex()});known.add(a)
        required=(0x30,) if o["kind"]=="query" else (0x40,0x48,0x58)
        require(set(required)<= {x["offset"] for x in slots},"candidate slot missing "+name)
        native.append({"name":name,"calls":o["calls"],"vtable_rva":vt,"slots":slots,"extent_stop":stop})
    cfgs={}
    for n in native:
        for s in n["slots"]:
            a=s["rva"]
            if a not in cfgs:cfgs[a]=walk(a,readcode,cs,known)
            f=cfgs[a];s.update(single_ret=f["single_ret"],instructions=len(f["instructions"]),gaps=f["gaps"])
    rows,params,contexts=resource_audit(root)
    report={"schema":"acnh303-eventflow-control-context-v1","baseline_run":46561659704,"baseline_artifact":15446505386,
            "counts":{"interfaces":len(native),"calls":sum(TARGETS.values()),"candidate_slots":sum(len(x["slots"]) for x in native),"unique_targets":len(cfgs)},
            "native":native,"functions":list(cfgs.values()),"resource_calls":dict(rows),
            "parameter_frequencies":{k:dict(v) for k,v in params.items()},"flow_contexts":contexts,
            "exclusions":{"PlayerMoveValidateDestinationIsland":"player relocation procedure, not ordinary visit","PlayerCheckAI":"item acquisition demo classification, not free input","SpecialDemoEnd":"return-multiplayer special demo, not outbound arrival"},
            "runtime_verified":False,"production_eligible":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"counts":report["counts"],"native":[{"name":x["name"],"vtable_rva":hex(x["vtable_rva"]),"slots":[{"offset":hex(s["offset"]),"target":hex(s["ghidra_va"]),"instructions":s["instructions"],"single_ret":s["single_ret"],"gaps":len(s["gaps"])} for s in x["slots"]]} for x in native],
                      "exclusions":report["exclusions"]},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-control-context"));a=p.parse_args();run(a.root,a.baseline,a.out)
