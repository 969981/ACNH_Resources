#!/usr/bin/env python3
"""Read-only arrival evidence: native instruction assertions and resource branch context."""
import argparse,json
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir
from acnh303_eventflow_layout_ir import digest
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_eventflow_native_focus import walk
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

SLIDE=0x100000
QUERY="EventFlowQueryIsMyVillage"
STEP="EventFlowActionNetDemoNextStep"
def operation(ir,e):
    if e["type"]=="SubFlowEvent":return (e["flowchart"] or ir["flowchart"])+"/"+e["entrypoint"]
    if e["type"] not in ("ActionEvent","SwitchEvent"):return e["type"]
    a=ir["actors"][e["actor_index"]]
    return a["actions" if e["type"]=="ActionEvent" else "queries"][e["operation_index"]]

def compare_record(a,b):
    """Reference for observed record comparison block only, not full query."""
    require(len(a)==len(b)==24,"record width")
    return a[:4]==b[:4] if a[4:6]==b"\0\0" or b[4:6]==b"\0\0" else a==b

def contexts(ir):
    result=[]
    for i,e in enumerate(ir["events"]):
        if e["type"]!="SwitchEvent" or operation(ir,e)!=QUERY:continue
        a=ir["actors"][e["actor_index"]]
        result.append({"flow":ir["flowchart"],"event":i,"actor":a["name"],"secondary":a["secondary"],
                       "cases":[{"value":c["value"],"target":c["target"],"operation":operation(ir,ir["events"][c["target"]])} for c in e["cases"]]})
    return result

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    report=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(report["schema"]=="acnh303-eventflow-native-step-v1" and report["table"]["raw_hex"]=="00244e556f7c97","V4.0 baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==report["elf_sha256"] and digest(nso)==report["nso_sha256"],"source identity")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def readcode(a,n):return matched(a,n) if a%4==0 and start<=a and a+n<=end else None
    def check(f,expected):
        ins={i["ghidra_va"]:i for i in f["instructions"]}
        for va,op in expected.items():
            i=ins.get(va);require(i is not None and i["op"].strip()==op,"instruction drift "+hex(va))
            b=readcode(va-SLIDE,4);require(b is not None and b.hex()==i["bytes"],"source drift "+hex(va))
        return [ins[a] for a in expected]
    cases={c["step"]:c["cfg"] for c in report["cases"]}
    start_evidence=check(cases["cStartArriveDemo"],{
        0xd70380:"ldr x8, [x8]",0xd70384:"ldr x9, [x8, #0x10]",0xd7038c:"ldr w9, [x9, #0x380]",
        0xd70390:"cmp w9, #0xf",0xd70394:"b.ne #0xc704ec",0xd703b8:"ldr w1, [x9, #8]",
        0xd703bc:"tbnz w1, #0x1f, #0xc704ec",0xd703d8:"bl #0x1cb1df0"})
    arrive_evidence=check(cases["cArriveVisitor"],{
        0xd703ec:"ldr x8, [x8, #0x10]",0xd703f4:"mov w9, #4",0xd70400:"ldr w10, [x8, #0x3d0]",
        0xd70404:"cmp w9, w10",0xd70408:"b.ne #0xc704e8",0xd7040c:"str wzr, [x8, #0x3d0]",
        0xd704f0:"strb w8, [x19, #0xf0]",0xd704f4:"str w8, [x19, #0xb0]"})
    save_evidence=check(cases["cSaveDone"],{0xd70370:"mov w9, #2",0xd7040c:"str wzr, [x8, #0x3d0]"})
    predicate=report["is_my_village"]["predicate_cfg"]
    identity_evidence=check(predicate,{
        0x266946c:"bl #0x24830c0",0x2669470:"cbz x0, #0x25694e8",
        0x2669478:"add x20, x8, #0xbc8",0x26694a4:"ldp x8, x9, [x20]",0x26694a8:"ldr w8, [x9, x8]",
        0x26694ac:"cbz w8, #0x25694f0",0x26694e8:"mov w19, wzr",0x26694f0:"mov w19, #1",
        0x2669518:"add x22, x8, #0x270",0x2669580:"ldp x9, x10, [x22]",0x2669588:"ldp x10, x11, [x20]",
        0x2669590:"ldrh w11, [x9, #4]",0x2669594:"cbz w11, #0x25695d8",
        0x2669598:"ldrh w11, [x10, #4]",0x266959c:"cbz w11, #0x25695d8",
        0x26695a0:"ldr w11, [x9]",0x26695a4:"ldr w12, [x10]",0x26695a8:"cmp w11, w12",
        0x26695b0:"ldur x11, [x10, #4]",0x26695b4:"ldur x12, [x9, #4]",
        0x26695bc:"ldur x13, [x10, #0xc]",0x26695c0:"ldur x14, [x9, #0xc]",
        0x26695c4:"ldr w10, [x10, #0x14]",0x26695cc:"ldr w9, [x9, #0x14]",
        0x26695d8:"ldr w9, [x9]",0x26695dc:"ldr w10, [x10]",0x26695e0:"cmp w9, w10",0x26695e4:"cset w19, eq"})
    # Revalidate previously documented native state-4 setter/predicate and
    # the arrival action's downstream queue helper without invoking anything.
    cfgs={}
    for name,va in (("queue_helper",0x1db1df0),("state4_setter_candidate",0x1d59a44),("state4_predicate",0x1d59a4c)):
        cfgs[name]=walk(va-SLIDE,readcode,cs,{})
    check(cfgs["state4_setter_candidate"],{0x1d59a44:"str w8, [x0, #0x3d0]"})
    rows=[];files=0
    for p in sorted((root/ROM).rglob("*.bfevfl")):
        rows.extend(contexts(read_ir(p.read_bytes(),preserve_case_order=True)));files+=1
    require(files==875 and len(rows)==303,"query corpus")
    actors=Counter((x["actor"],x["secondary"]) for x in rows)
    require(actors==Counter({("EventFlowSystemActor",""):302,("EventFlowSystemActor","NetActor"):1}),"actor coverage")
    airport=[x for x in rows if x["flow"] in ("Demo_MainFieldLandingNet","SNPC_dod_AirPort")]
    by_key={(x["flow"],x["event"]):x for x in airport}
    require(len(airport)==4,"airport contexts")
    root_cases=by_key["SNPC_dod_AirPort",0]["cases"]
    require(any(c["value"]==1 and c["operation"]=="SNPC_dod_AirPort/Visitor_Root" for c in root_cases),"visitor branch")
    result={"schema":"acnh303-eventflow-arrival-evidence-v1","baseline_run":46563674587,"baseline_artifact":15447625653,
            "counts":{"files":files,"query_calls":len(rows),"airport_contexts":len(airport),
                      "identity_instruction_anchors":len(identity_evidence)},
            "start_arrive_demo":start_evidence,"arrive_visitor":arrive_evidence,"save_done":save_evidence,
            "identity_record_compare":identity_evidence,"comparison_modes":{"short_bytes":4,"extended_bytes":24,"short_condition":"either record u16 at +4 equals zero"},
            "native_cfg":cfgs,"actors":[{"name":k[0],"secondary":k[1],"calls":v} for k,v in sorted(actors.items())],
            "airport_contexts":airport,"query_contexts":rows,"runtime_verified":False,"production_eligible":False}
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"counts":result["counts"],"actors":result["actors"],"airport_contexts":airport,
                      "native_cfg":{k:{"instructions":len(v["instructions"]),"gaps":v["gaps"]} for k,v in cfgs.items()}},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-arrival-evidence"));a=p.parse_args();run(a.root,a.baseline,a.out)
