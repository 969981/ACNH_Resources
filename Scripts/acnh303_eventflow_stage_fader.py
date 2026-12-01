#!/usr/bin/env python3
"""Read-only stage dispatch and fader/controller evidence audit."""
import argparse,json,struct
from pathlib import Path
from collections import Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_raw_types import require
from acnh303_eventflow_native_focus import walk
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va

SLIDE=0x100000
NAMES="""cTalkingNpcHouse cTalkingPlayerHouse cTalkingPlayerEntranceRoom cOtherPlayerHouse cField cAnyNpcHouse cIdrTanukichi cVisitPHouse cVisitNPCHouse cMuseumFish cMuseumInsect cMuseumFossil cTailor cMametubu cMysteryTourIsland cIdrOffice cTitle cPhotoStudioIsland cCheckStageSymbol00 cCheckStageSymbol01 cMuseumArt cPhotoStudio cWherearenOffice cWherearenNpcGarden cIdrDream cWherearenNpcRoom0 cWherearenNpcRoom1 cWherearenOffice1 cWherearenMainIsland cWherearenEditFacility cWherearenFacilityEntrance cMuseumCafe cKappeiIsland cCloudIsland cCloudIslandIndoor cCloudIslandAll cHotelRoom cEditHotelRoom cHotelEntrance cCloudIslandTalkingPlayerHouse""".split()
TABLE=0x406a474
BASE=0xefd104
BR=0xefd100
STR_TABLE=0x48708c8

def stage_targets(data):
    require(len(data)==80,"stage table width")
    return [BASE+4*x for x in struct.unpack("<40H",data)]

def fader_completes(manager,child,state):
    return not manager or not child or state<=1

def controller_case(manager,mask):
    return int(not manager or mask==0)

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-control-context-v1" and prior["counts"]=={"interfaces":9,"calls":364,"candidate_slots":88,"unique_targets":70},"V4.2 baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def readcode(a,n):return matched(a,n) if a%4==0 and start<=a and a+n<=end else None
    def ptr(a):
        x=rel.get(a,{})
        return x.get("addend") if x.get("type") in ("RELR",1027) and x.get("symbol")==0 else None
    fs={f["entry_ghidra_va"]:f for f in prior["functions"]}
    known={f["entry_rva"] for f in prior["functions"]}
    def check(va,expected):
        ins={i["ghidra_va"]:i for i in fs[va]["instructions"]}
        for a,op in expected.items():
            i=ins.get(a);require(i is not None and i["op"].strip()==op,"instruction drift "+hex(a))
            b=readcode(a-SLIDE,4);require(b is not None and b.hex()==i["bytes"],"source drift "+hex(a))
        return [ins[a] for a in expected]
    stage=check(0xffcfe0,{0xffd018:"mov w23, #0x28",0xffd040:"cmp w21, #0x27",0xffd050:"ldr x25, [x8, #0x2d0]",0xffd0e4:"cmp w8, #0x27",0xffd0ec:"adrp x9, #0x406a000",0xffd0f0:"add x9, x9, #0x474",0xffd0f4:"adr x10, #0xefd104",0xffd0f8:"ldrh w11, [x9, x8, lsl #1]",0xffd0fc:"add x10, x10, x11, lsl #2",0xffd100:"br x10",0xffe3a8:"mov w0, #1"})
    release=check(0xcf1d44,{0xcf1d44:"adrp x8, #0x5594000",0xcf1d48:"add x8, x8, #0xdf8",0xcf1d4c:"ldr x8, [x8]",0xcf1d54:"str wzr, [x8, #0x10]"})
    waits=[]
    for va in (0xcffa5c,0xcffa8c):
        waits.append(check(va,{va:"adrp x8, #0x5594000",va+4:"add x8, x8, #0xdf8",va+0x10:"ldr x8, [x8, #8]",va+0x18:"ldr w8, [x8, #0x1b0]",va+0x1c:"cmp w8, #1",va+0x28:"str w8, [x0, #0xb0]"}))
    controller=check(0xfcc060,{0xfcc060:"adrp x8, #0x4c02000",0xfcc064:"add x8, x8, #0xf58",0xfcc070:"mov w9, #0x5b50",0xfcc074:"movk w9, #0xf, lsl #16",0xfcc078:"ldrh w8, [x8, x9]",0xfcc080:"cset w0, eq",0xfcc088:"mov w0, #1"})
    data=matched(TABLE,80);require(data is not None,"stage jump table dual-source mismatch")
    targets=stage_targets(data);require(all(readcode(t,4) is not None for t in targets),"stage jump target")
    observed=Counter()
    for k,n in prior["parameter_frequencies"]["EventFlowQuerySystemCheckNowStage"].items():
        key,tag,val=json.loads(k);require(key=="CheckStage" and tag==5 and val in NAMES,"stage parameter");observed[val]+=n
    require(len(observed)==40 and sum(observed.values())==287,"stage use coverage")
    rows=[]
    for i,(name,t) in enumerate(zip(NAMES,targets)):
        slot=STR_TABLE+8*i;p=ptr(slot)
        require(p is not None and matched(slot,8) is not None and matched(p,len(name)+1)==name.encode()+b"\0","stage descriptor "+name)
        # Bounded direct CFG; shared tails allowed, no path feasibility or
        # callee semantics inferred. Other known entries remain gaps.
        f=walk(t,readcode,cs,known,limit=1500,span=0x6000)
        rows.append({"index":i,"name":name,"calls":observed[name],"descriptor_slot_rva":slot,"string_rva":p,"target_rva":t,"target_ghidra_va":t+SLIDE,"cfg":f})
    report={"schema":"acnh303-eventflow-stage-fader-v1","baseline_run":46565889956,"baseline_artifact":15447912302,
        "stage_table":{"rva":TABLE,"base_rva":BASE,"branch_rva":BR,"raw_hex":data.hex(),"descriptor_table_rva":STR_TABLE},
        "stage_dispatch":stage,"stages":rows,"fader_release":release,"fader_wait":waits,"controller":controller,
        "counts":{"stage_names":len(rows),"stage_calls":sum(observed.values()),"distinct_branch_targets":len(set(targets)),
                  "branches_without_local_gaps":sum(not x["cfg"]["gaps"] for x in rows)},
        "runtime_verified":False,"production_eligible":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"counts":report["counts"],"stage_table":report["stage_table"],"stages":[{"index":x["index"],"name":x["name"],"calls":x["calls"],"target":hex(x["target_ghidra_va"]),"instructions":len(x["cfg"]["instructions"]),"gaps":x["cfg"]["gaps"]} for x in rows]},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-stage-fader"));a=p.parse_args();run(a.root,a.baseline,a.out)
