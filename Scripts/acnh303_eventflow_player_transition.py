#!/usr/bin/env python3
"""Offline native player demo transition and selector publication candidate audit."""
import argparse,json,struct
from collections import Counter
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_native_focus import walk
from acnh303_eventflow_raw_types import require
from acnh303_eventflow_layout_ir import digest
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
SLIDE=0x100000
ENTRIES={"record_builder":0x023ba8fc,"state_transition":0x03ebb160,
         "actor_resolver":0x0071c8d0,"owner_create":0x02514944,
         "demo_move_enter":0x02391998,"demo_move_update":0x023919cc,"demo_move_leave":0x02391a68}
# The initializer is very large; use a fixed prefix and report truncation.
# A slot access is not a receiver-proven write.
SELECTORS=set(range(0xd68,0xd88,4))
def unsigned_store(word):
    opcode=word&0xffc00000
    if opcode not in (0xb9000000,0xf9000000,0x79000000,0x39000000):return None
    scale={0xb9000000:4,0xf9000000:8,0x79000000:2,0x39000000:1}[opcode]
    return {"offset":((word>>10)&0xfff)*scale,"width":scale,"base_register":(word>>5)&31,"value_register":word&31}

def add_immediate(word):
    if word&0xff000000!=0x91000000:return None
    return ((word>>10)&0xfff)<<(12 if word&(1<<22) else 0)

def argument_evidence(cfg,site,cs,reg=1):
    """Backward reaching definitions, conservative on calls/unsupported writes.
    Return every discovered value and provenance, never treat unknown as 22.
    """
    from collections import defaultdict,deque
    from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM
    instructions={i["rva"]:i for i in cfg["instructions"]}
    pred=defaultdict(set)
    for a,b in cfg["edges"]:
        if a in instructions and b in instructions:pred[b].add(a)
    def number(name):
        if name in ("xzr","wzr"):return 31
        if name=="lr":return 30
        if name=="fp":return 29
        if len(name)>1 and name[0] in "wx" and name[1:].isdigit():return int(name[1:])
        return None
    pending=deque([(site,reg)]);seen=set();result=[]
    while pending and len(seen)<10000:
        p,r=pending.popleft()
        if (p,r) in seen:continue
        seen.add((p,r))
        if r==31:
            result.append({"value":0,"reason":"zero_register","at":p});continue
        if not pred[p]:
            result.append({"value":None,"reason":"entry_or_missing_predecessor","at":p,"register":r});continue
        for a in sorted(pred[p]):
            row=instructions[a];i=next(cs.disasm(bytes.fromhex(row["bytes"]),a),None)
            if i is None:
                result.append({"value":None,"reason":"invalid_instruction","at":a});continue
            if i.mnemonic in ("bl","blr","blraa","blrab") and (r<=18 or r==30):
                result.append({"value":None,"reason":"call_clobber","at":a,"register":r});continue
            _,writes=i.regs_access()
            if r not in {number(i.reg_name(w)) for w in writes}:
                pending.append((a,r));continue
            ops=i.operands
            if i.mnemonic in ("mov","movz") and len(ops)==2 and ops[0].type==ARM64_OP_REG and number(i.reg_name(ops[0].reg))==r:
                v=ops[1]
                if v.type==ARM64_OP_IMM:
                    shift=v.shift.value if v.shift.type else 0
                    result.append({"value":(v.imm<<shift)&0xffffffff,"reason":"immediate_definition","at":a,"instruction":row});continue
                if v.type==ARM64_OP_REG:
                    src=number(i.reg_name(v.reg))
                    if src is not None:pending.append((a,src));continue
            result.append({"value":None,"reason":"unsupported_definition","at":a,"instruction":row})
    if pending:result.append({"value":None,"reason":"analysis_budget"})
    # Any loop with no reaching definition leaves an empty result and is
    # not considered verified. CFG gaps invalidate a universal claim.
    return {"site_rva":site,"register":reg,"definitions":result,
            "values":sorted({x["value"] for x in result if x["value"] is not None}),
            "unknown":sum(x["value"] is None for x in result),"visited":len(seen)}

def anchored_stack_argument(cfg,readcode):
    """Exact binary-specific proof for the observed builder tail.
    The local slot is assigned 22, reloaded into W1 after actor record
    copies, then the frame is restored. Check no alternative CFG entry
    bypasses the assignment. This is not a general stack alias analysis.
    """
    first,last,load=0x22baaac,0x22bab50,0x22bab30
    addresses=list(range(first,last+4,4))
    rows={i["rva"]:i for i in cfg["instructions"]}
    require(all(a in rows for a in addresses),"builder stack proof coverage")
    data=b"".join(bytes.fromhex(rows[a]["bytes"]) for a in addresses)
    require(digest(data)=="fe12f7c264041f0b6526e1d6dc5d369e0bed774df41f60d73df27b405aea7b53","builder tail bytes changed")
    require(readcode(first,len(data))==data,"builder tail dual-source mismatch")
    pred={a:set() for a in addresses}
    for a,b in cfg["edges"]:
        if b in pred:pred[b].add(a)
    require(all(pred[a]=={a-4} for a in addresses[1:]),"alternate predecessor in stack proof")
    require([last,0x3dbb160] in cfg["edges"],"builder tail target changed")
    require(rows[first]["op"].strip()=="mov w8, #0x16" and rows[first+4]["op"].strip()=="stur w8, [x29, #-4]" and rows[load]["op"].strip()=="ldur w1, [x29, #-4]","stack proof anchor mismatch")
    return {"site_rva":last,"register":1,"definitions":[{"value":22,"reason":"exact_builder_stack_slot_proof","at":first,"instruction":rows[first],"store":rows[first+4],"load":rows[load],"tail_sha256":digest(data),"instructions":len(addresses)}],"values":[22],"unknown":0,"visited":len(addresses)}

def run(root,baseline,out):
    out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((baseline/"summary.json").read_text("utf-8"))
    require(prior["schema"]=="acnh303-eventflow-scene-move-v1","V4.4 baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    require(digest(elf)==prior["elf_sha256"] and digest(nso)==prior["nso_sha256"],"source identity")
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def matched(a,n):
        try:b=raw(a,n)
        except (ValueError,IndexError):return None
        return b if get_bytes_va(elf,es,a+base,n)==b else None
    def readcode(a,n):return matched(a,n) if a%4==0 and start<=a and a+n<=end else None
    def ptr(a):
        x=rel.get(a,{})
        return x.get("addend") if x.get("type") in ("RELR",1027) and x.get("symbol")==0 else None
    def window(a,n):
        b=readcode(a,n);require(b is not None,"window source mismatch")
        return [{"rva":i.address,"ghidra_va":i.address+SLIDE,"bytes":bytes(i.bytes).hex(),"op":(i.mnemonic+" "+i.op_str).strip()} for i in cs.disasm(b,a)]
    request=prior["player_demo_move"]["helpers"]["request"]
    ins={}
    for i in request["instructions"]:
        b=readcode(i["rva"],4);require(b is not None and b.hex()==i["bytes"],"request source mismatch")
        ins[i["ghidra_va"]]=i["op"].strip()
    expected={0x2538424:"bl #0x61c8d0",0x2538490:"ldr w8, [x8, #0x280]",
              0x25384c0:"ldr x0, [x8, #0x60]",0x25384e4:"ldr x8, [x8, #0x100]",
              0x25384e8:"blr x8",0x25384ec:"tbz w0, #0, #0x2438564",
              0x2538558:"bl #0x22ba8fc",0x253855c:"mov w0, #1"}
    require(all(ins.get(a)==v for a,v in expected.items()),"request chain drift")
    known={v-SLIDE for v in ENTRIES.values()}|{request["entry_rva"]}
    cfg={k:walk(v-SLIDE,readcode,cs,known) for k,v in ENTRIES.items()}
    transition_target=ENTRIES["state_transition"]-SLIDE
    builder=cfg["record_builder"]
    edges=[i for i in builder["instructions"] if i["op"].strip() in (f"b #{hex(transition_target)}",f"bl #{hex(transition_target)}")]
    require(edges,"builder-to-state-transition edge missing")
    # Use register operands and CFG predecessor dataflow rather than a
    # textual match in a fixed 64-byte address window.
    register_arguments=[argument_evidence(builder,e["rva"],cs) for e in edges]
    arguments=[]
    for a in register_arguments:
        if a["site_rva"]==0x22bab50 and a["values"]==[] and a["unknown"]==1 and a["definitions"][0].get("instruction",{}).get("op","").strip()=="ldur w1, [x29, #-4]":
            arguments.append(anchored_stack_argument(builder,readcode))
        else:arguments.append(a)
    setters=[d["instruction"] for a in arguments for d in a["definitions"] if d["value"]==22 and "instruction" in d]
    # Record diagnostic evidence even if an assertion fails. The branch
    # into the known transition function is an intentional CFG boundary.
    lifecycle={}
    for name in ("demo_move_enter","demo_move_update","demo_move_leave"):
        f=cfg[name]
        transition_edges=[i for i in f["instructions"] if i["op"].strip() in (f"b #{hex(transition_target)}",f"bl #{hex(transition_target)}")]
        lifecycle[name]={"entry_rva":f["entry_rva"],"instructions":len(f["instructions"]),"gaps":f["gaps"],
                         "direct_transition_edges":transition_edges,
                         "transition_arguments":[argument_evidence(f,i["rva"],cs) for i in transition_edges],
                         "direct_calls":f["calls"]}
    lifecycle_helpers={name:walk(va-SLIDE,readcode,cs,known) for name,va in (("move_business",0x023bab68),("enter_common",0x02375730),("enter_tail",0x02377260),("leave_common",0x02377b20),("leave_tail",0x02377d00),("move_request6",0x023164ec),("move_request_index6",0x023752f4),("move_position_update",0x02416248))}
    diagnostic={"schema":"acnh303-eventflow-transition-diagnostic-v1","builder":builder,
                "edges":edges,"arguments":arguments,"register_arguments":register_arguments,"lifecycle":lifecycle,"lifecycle_helpers":lifecycle_helpers,
                "lifecycle_cfg":{k:cfg[k] for k in lifecycle}}
    (out/"transition_diagnostic.json").write_text(json.dumps(diagnostic,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"arguments":arguments,"lifecycle":lifecycle,"lifecycle_helpers":{k:{"instructions":len(v["instructions"]),"gaps":v["gaps"],"calls":v["calls"]} for k,v in lifecycle_helpers.items()}},indent=2))
    require(all(a["values"]==[22] and a["unknown"]==0 for a in arguments),"cDemoMove argument not resolved; see transition_diagnostic.json")
    # The fallback object constructor C export reports vtable VA 049BCA08.
    # Verify the relocation-backed slot only; the dynamic object's type
    # may have other vtables and this does not establish its gate semantics.
    vt=0x049bca08-SLIDE;slot=vt+0x100;t=ptr(slot)
    fallback={"vtable_rva":vt,"slot_rva":slot,"resolved":False}
    if type(t)==int and readcode(t,4) is not None and matched(slot,8) is not None:
        fallback.update(resolved=True,target_rva=t,target_ghidra_va=t+SLIDE,cfg=walk(t,readcode,cs,known))
    # Scan original text for immediate-offset stores/ADDs related to selector
    # and record base. No register-indexed writes, pair stores, copies,
    # interprocedural receiver tracking or dynamic accesses are claimed.
    candidates=[];counts=Counter()
    for offset,(word,) in enumerate(struct.iter_unpack("<I",code[:len(code)//4*4])):
        p=start+offset*4;st=unsigned_store(word);a=add_immediate(word)
        if st and st["offset"] in SELECTORS:
            kind="selector_immediate_store_candidate";extra=st
        elif a in (0xd68,0x6e8):
            kind="selector_or_record_address_candidate";extra={"immediate":a}
        else:continue
        b=readcode(p,4)
        if b is None:counts["dual_source_mismatch"]+=1;continue
        i=next(cs.disasm(b,p),None)
        if i is None:continue
        if st and st["offset"] in SELECTORS and st["base_register"]==31:kind="stack_store_excluded"
        counts[kind]+=1
        candidates.append({"kind":kind,"rva":p,"ghidra_va":p+SLIDE,"bytes":b.hex(),"op":i.mnemonic+" "+i.op_str,**extra})
    # Revalidate static storage addresses; no attempt to inspect actual player
    # data or use live memory. File-backed availability may be false for BSS.
    roots={}
    for name,x in prior["got"].items():
        a=x["slot_rva"];target=ptr(a);require(target==x["target_rva"] and matched(a,8) is not None,"GOT identity")
        roots[name]={**x,"target_file_backed":matched(target,2 if name=="stage_index" else 8) is not None}
    report={"schema":"acnh303-eventflow-player-transition-v1","elf_sha256":digest(elf),"nso_sha256":digest(nso),
            "baseline_run":46578058586,"baseline_artifact":15453382790,
            "request_anchors":expected,"cfg":cfg,"builder_transition_edges":edges,"state_argument_anchors":setters,"state_arguments":arguments,"register_arguments":register_arguments,"lifecycle":lifecycle,"lifecycle_helpers":lifecycle_helpers,
            "historical_state":{"id":22,"name":"State::cDemoMove","binding":"historical registry; static argument checked"},
            "fallback_vtable_slot":fallback,"candidate_counts":dict(counts),"snapshot_address_candidates":candidates,
            "scene_roots":roots,"runtime_verified":False,"production_eligible":False,"snapshot_publisher_verified":False,
            "free_input_permission_verified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"cfg":{k:{"instructions":len(v["instructions"]),"gaps":v["gaps"]} for k,v in cfg.items()},"builder_edges":edges,"state_arguments":setters,"candidate_counts":dict(counts),"fallback":{k:v for k,v in fallback.items() if k!="cfg"},"scene_roots":roots},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-player-transition"));a=p.parse_args();run(a.root,a.baseline,a.out)
