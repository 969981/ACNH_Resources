#!/usr/bin/env python3
"""Join resource names to the native-published R101 registry, with evidence grading."""
from __future__ import annotations
import argparse,json,struct
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_eventflow_raw_types import require
from acnh303_eventflow_layout_ir import digest
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_MEM

SLIDE=0x100000
FOCUS={
"EventFlowQueryIsMyVillage","EventFlowActionNetDemoNextStep",
"EventFlowActionNetJoinSessionVillage","EventFlowActionNetDemoLock",
"EventFlowQueryNetLockFailReason","EventFlowQueryGeneralChoice",
"EventFlowQueryCheckSubflowResult","EventFlowActionOpenMessageWindow",
}
DISPATCH={"action":(0x40,0x58),"query":(0x30,)}

def num(v):return int(v,16) if isinstance(v,str) else v

def join_record(kind,record,by_record):
    native=by_record.get(record["record_rva"])
    if native is None:return None
    require(native["kind"]==kind,"registry kind mismatch")
    require(native["hash"].upper()==record["hash"].upper(),"registry hash mismatch")
    require(native["constructor_rva"]==record["constructor_rva"],"registry constructor mismatch")
    return native

def run(root,pinned,r101,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((pinned/"summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-native-factory-index-v1" and prior["counts"]["candidate_records"]==2010,"V3.7 baseline")
    require(prior["counts"]["calls_unique_candidate"]==54729,"V3.7 call baseline")
    registry=json.loads((r101/"factory_registry_2214.json").read_text("utf-8"))
    categories=json.loads((r101/"factory_categories.json").read_text("utf-8"))
    review=json.loads((r101/"writer_review.json").read_text("utf-8"))
    rreport=json.loads((r101/"report.json").read_text("utf-8"))
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==prior["elf_sha256"] and digest(nso)==prior["nso_sha256"],"binary identity")
    require(rreport["source_sha"]==prior["nso_sha256"] and len(rel)==380793,"R101 source")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def executable(a):return type(a)==int and start<=a<end and a%4==0
    def matched(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def ptr(a):
        x=rel.get(a,{})
        if x.get("type") in ("RELR",1027) and x.get("symbol")==0:return x.get("addend")
        return None
    def code_window(a,n):
        if not executable(a):return []
        data=matched(a,min(n,end-a))
        if data is None:return []
        return [{"rva":i.address,"ghidra_va":i.address+SLIDE,"bytes":bytes(i.bytes).hex(),"op":i.mnemonic+" "+i.op_str} for i in cs.disasm(data,a)]
    # Verify the R101 publisher store addresses and resolved values again, with
    # raw bytes from both binaries. The trace is static, not live registration.
    publisher=[]
    for kind,site_count,site_ptr,dest_count,dest_ptr,want in (
        ("action",0x6bb6c4,0x6bb6e8,0x4b8ded8,0x4b8dee0,1255),
        ("query",0x6bb798,0x6bb7a4,0x4b8dee8,0x4b8def0,959)):
        c=categories[kind];first=num(c["start_rva"])
        require(c["count"]==want==len(registry[kind]),"registry count")
        for site,dest,value in ((site_count,dest_count,want),(site_ptr,dest_ptr,first)):
            hits=[s for s in review["trace"]["stores"] if num(s.get("va"))==site and num(s.get("dest"))==dest and num(s.get("value"))==value]
            require(len(hits)==1,"publisher trace mismatch")
            b=matched(site,4);require(b is not None and b.hex()==hits[0]["bytes"],"publisher instruction mismatch")
            publisher.append({"kind":kind,"site_rva":site,"destination_rva":dest,"value":value,"instruction":hits[0],"evidence":"R101_static_publisher_trace_dual_source"})
    by_record={};counts=Counter();factory_tables={};vtables={}
    for kind,entries in registry.items():
        first=num(categories[kind]["start_rva"]);category_sets={c["category"]:set(c["indices"]) for c in categories[kind]["categories"]}
        factory_tables[kind]={"start_rva":first,"end_rva_exclusive":first+len(entries)*16,"count":len(entries),
                              "category_counts":{str(k):len(v) for k,v in category_sets.items()}}
        for idx,e in enumerate(entries):
            a=num(e["record_rva"]);ctor=num(e["constructor_ghidra"])-SLIDE
            require(e["index"]==idx and a==first+idx*16 and a not in by_record,"registry position")
            b=matched(a,16);require(b is not None and ptr(a+8)==ctor and executable(ctor),"registry relocation/bytes")
            require(struct.unpack_from("<I",b)[0]==int(e["hash"],16),"registry hash")
            require(set(e["categories"])=={k for k,v in category_sets.items() if idx in v},"registry category")
            candidates=[];rejected=[];seen=set()
            for c in e["vtable_candidates"]:
                vt=num(c["vtable_ghidra"])-SLIDE;site=num(c["store"])-SLIDE
                key=(vt,site)
                if key in seen:continue
                seen.add(key);ins=code_window(site,4)
                # Confirm the exact instruction is a non-writeback store into
                # [x0,#0]. R101's straight-line trace supplies the pointer value.
                ib=matched(site,4);i=next(cs.disasm(ib or b"",site),None)
                valid=i is not None and i.mnemonic in ("str","stur","stp") and not i.writeback and i.operands and i.operands[0].type==ARM64_OP_REG and i.reg_name(i.operands[0].reg).startswith("x") and any(o.type==ARM64_OP_MEM and i.reg_name(o.mem.base)=="x0" and o.mem.disp==0 and not o.mem.index for o in i.operands)
                slots={}
                for d in DISPATCH[kind]:
                    target=ptr(vt+d);claimed=num(c["dispatch_slots"].get(hex(d)))
                    if not executable(target) or claimed is None or claimed-SLIDE!=target or matched(vt+d,8) is None or matched(target,4) is None:
                        valid=False;break
                    slots[hex(d)]={"rva":target,"ghidra_va":target+SLIDE,"slot_rva":vt+d,"raw_pointer_hex":matched(vt+d,8).hex(),"first4_hex":matched(target,4).hex()}
                if not valid or not executable(ptr(vt)) or matched(vt,8) is None:
                    rejected.append({"vtable_rva":vt,"store_rva":site,"reason":"dual-source store or slot check failed"});continue
                candidates.append({"vtable_rva":vt,"vtable_ghidra_va":vt+SLIDE,"store":ins[0],"dispatch_slots":slots,"evidence":"R101_straight_line_vtable_store_candidate"})
            unique=sorted({x["vtable_rva"] for x in candidates})
            state="unique_vtable_candidate" if len(unique)==1 else "multiple_vtable_candidates" if unique else "no_vtable_candidate"
            row={"kind":kind,"index":idx,"hash":e["hash"],"record_rva":a,"record_hex":b.hex(),"constructor_rva":ctor,
                 "constructor_ghidra_va":ctor+SLIDE,"categories":e["categories"],"status":state,
                 "vtable_candidates":candidates,"rejected_vtable_candidates":rejected,"runtime_verified":False}
            by_record[a]=row;counts[kind+"_records"]+=1;counts[kind+"_"+state]+=1
    require(len(by_record)==2214,"published registry coverage")
    operations=[];mapped_records=set();focus=[];coverage=Counter()
    for op in prior["operations"]:
        matches=[]
        for name in op["resolved_names"]:
            for record in name["candidate_records"]:
                native=join_record(op["kind"],record,by_record)
                if native is not None:mapped_records.add(native["record_rva"]);matches.append(native)
        state="no_registered_candidate" if not matches else "registered_"+matches[0]["status"] if len(matches)==1 else "multiple_registered_candidates"
        coverage[state]+=1;coverage["calls_"+state]+=op["calls"]
        row={"kind":op["kind"],"name":op["name"],"calls":op["calls"],"alias_rows":op["alias_rows"],"status":state,
             "registered_records":[{"record_rva":x["record_rva"],"index":x["index"],"categories":x["categories"],
             "constructor_rva":x["constructor_rva"],"constructor_ghidra_va":x["constructor_ghidra_va"],"status":x["status"],
             "vtable_candidates":x["vtable_candidates"]} for x in matches]}
        operations.append(row)
        if op["name"] in FOCUS:
            evidence=[]
            for x in matches:
                targets=sorted({s["rva"] for c in x["vtable_candidates"] for s in c["dispatch_slots"].values()})
                evidence.append({"record":x,"constructor_window":code_window(x["constructor_rva"],0x100),
                                 "callback_windows":[{"rva":t,"ghidra_va":t+SLIDE,"instructions":code_window(t,0x100)} for t in targets]})
            focus.append({"name":op["name"],"status":state,"evidence":evidence})
    require(len(operations)==2137 and sum(v for k,v in coverage.items() if k.startswith("calls_"))==55535,"operation coverage")
    report={"schema":"acnh303-eventflow-native-registry-join-v1","baseline_run":46558079215,"baseline_artifact":15444341659,
            "elf_sha256":digest(elf),"nso_sha256":digest(nso),"elf_base":base,"ghidra_slide":SLIDE,
            "factory_tables":factory_tables,"publisher":publisher,"registry_counts":dict(counts),"coverage":dict(coverage),
            "named_registered_records":len(mapped_records),"unmatched_registry_records":len(by_record)-len(mapped_records),
            "native_abi_verified":False,"runtime_verified":False,"focus":focus,"operations":operations}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (out/"registry.jsonl").write_text("".join(json.dumps(v,separators=(",",":"))+"\n" for _,v in sorted(by_record.items())),encoding="utf-8")
    (out/"focus.json").write_text(json.dumps(focus,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("operations","focus","publisher")},indent=2))
    print(json.dumps([{"name":x["name"],"status":x["status"],"records":[{"record_rva":e["record"]["record_rva"],"constructor_ghidra_va":e["record"]["constructor_ghidra_va"],"vtables":e["record"]["vtable_candidates"]} for e in x["evidence"]]} for x in focus],indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--r101",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-native-registry"));a=p.parse_args();run(a.root,a.baseline,a.r101,a.out)
