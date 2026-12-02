#!/usr/bin/env python3
"""Read-only original NSO/ELF arrival callback candidates; never calls game code."""
import argparse, hashlib, json, struct, zlib
from pathlib import Path
from collections import defaultdict

BASE=0x100000
NAMES=("EventFlowQueryIsMyVillage","EventFlowActionNetDemoNextStep",
       "EventFlowQueryNetIsDemoPlayer","EventFlowActionNetEnterVillage")
STEPS=("cStartArriveDemo","cArriveVisitor","cLeaveVisitor","cSeeOffVisitor")
CONTROL=(0x0497C330,0x01111FA0)
def sha(b): return hashlib.sha256(b).hexdigest()
def terms():
    from acnh303_r95_native_eventflags import murmur3
    h=defaultdict(list)
    for n in NAMES+STEPS:
        short=n.removeprefix("EventFlowAction").removeprefix("EventFlowQuery")
        for s in dict.fromkeys((n,short)):
            for alg,v in (("murmur3_seed0",murmur3(s)),("crc32",zlib.crc32(s.encode())&0xffffffff)):
                h[v].append({"name":s,"full_name":n,"algorithm":alg})
    return h

def selftest():
    from acnh303_r95_native_eventflags import murmur3
    expected=(0x21369dc3,0xaad092dc,0x9df67885,0x5257fd40,0x7ea31333,0xcfefb982,0xea07b45b,0xa6173997)
    assert tuple(map(murmur3,NAMES+STEPS))==expected
    assert all(terms()[v] for v in expected)
    print("arrival hash selftest: 8/8")

def run(root,out):
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va,survey,locate_xrefs,adr_target,adrp_target,add_imm,ldr_uimm
    from acnh303_item_capability_xrefs import branch_target
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from capstone.arm64 import ARM64_OP_REG,ARM64_OP_MEM
    elf,nso,mapped,_,raw,native_dynamic_tags,rel=dec.decode(root)
    es=parse_elf(elf)
    elfbase=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0]; end=start+len(code)
    executable=[s for s in es if s["flags"]&1]
    if len(code)%4: raise ValueError("unaligned text")
    for off in range(0,len(code),4096):
        chunk=code[off:off+4096]
        if get_bytes_va(elf,executable,elfbase+start+off,len(chunk))!=chunk:
            raise ValueError("NSO/ELF text mismatch")
    def matched(a,n):
        try: b=raw(a,n)
        except ValueError: return None
        return b if get_bytes_va(elf,es,elfbase+a,n)==b else None
    def ptr(a):
        rr=rel.get(a,{})
        t=rr.get("addend")
        if rr.get("type") in ("RELR",1027) and rr.get("symbol")==0 and isinstance(t,int) and matched(a,8) is not None:return t
        return None
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def va(a):return hex(a+BASE)
    def ins(a,n):
        lo=max(start,a);hi=min(end,a+n)
        return list(cs.disasm(code[lo-start:hi-start],lo)) if hi>lo else []
    def row(i):return {"va":va(i.address),"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
    def window(a,n):return [row(i) for i in ins(a,n)]
    def slots(a):
        result=[]
        for off in range(-0x10,0x80,8):
            q=a+off;b=matched(q,8)
            if b is None:continue
            t=ptr(q)
            result.append({"offset":off,"slot_va":va(q),"raw":b.hex(),"relocation":rel.get(q),
                           "target_va":va(t) if t is not None else None,
                           "entry_window":window(t,0x100) if t is not None and start<=t<end and t%4==0 else []})
        return result
    def idx(i,r):
        n=i.reg_name(r) or ""
        return int(n[1:]) if n and n[:1] in ("x","w") and n[1:].isdigit() else None
    hashes=terms();factories=[];seen=set()
    for q,rr in sorted(rel.items()):
        t=ptr(q)
        if t is None or not(start<=t<end and t%4==0):continue
        b=matched(q-8,16)
        if b is None:continue
        h=int.from_bytes(b[:4],"little")
        if h not in hashes:continue
        factories.append({"record_va":va(q-8),"slot_va":va(q),"target_va":va(t),"hash":hex(h),
                          "names":hashes[h],"raw":b.hex(),"relocation":rr,"target_rva":t,
                          "callback_verified":False})
        seen.add((q-8+BASE,t+BASE))
    if CONTROL not in seen:raise ValueError("historical NetEnterVillage control missing")
    constructors=[]
    for t in sorted({f["target_rva"] for f in factories}):
        stores=[];edges=[];regs={}
        # Linear conservative candidates only, bounded at first unconditional transfer.
        # Retain address candidates only while their register is known in this window.
        for i in ins(t,0x220):
            w=int.from_bytes(i.bytes,"little");rd=w&31;new={}
            a=adr_target(w,i.address);p=adrp_target(w,i.address);ad=add_imm(w);ld=ldr_uimm(w)
            if a is not None:new[rd]=a
            elif p is not None:new[rd]=p
            elif ad and ad["rn"] in regs:new[ad["rd"]]=regs[ad["rn"]]+ad["imm"]
            elif ld and ld["rn"] in regs and (w&0xffc00000)==0xf9400000:
                v=ptr(regs[ld["rn"]]+ld["imm"])
                if v is not None:new[ld["rt"]]=v
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if d is not None and s in regs:new[d]=regs[s]
            if i.mnemonic in ("str","stur","stp") and i.operands and i.operands[0].type==ARM64_OP_REG:
                v=regs.get(idx(i,i.operands[0].reg))
                if v is not None:
                    table=slots(v)
                    if any(x["entry_window"] for x in table):
                        stores.append({**row(i),"address_point_candidate_va":va(v),"slots":table,
                                       "role_verified":False})
            b=branch_target(w,i.address)
            if b is not None:
                edges.append({**row(i),"target_va":va(b),"target_window":window(b,0x100)})
            if i.mnemonic in ("ret","b","br"):break
            if i.mnemonic in ("bl","blr"):regs={k:v for k,v in regs.items() if 19<=k<=28}
            else:
                try:
                    _,wr=i.regs_access()
                    for r in wr:regs.pop(idx(i,r),None)
                except Exception:regs={}
            # Conditional branch splits invalidate linear reaching definitions.
            if i.mnemonic.startswith("b.") or i.mnemonic in ("cbz","cbnz","tbz","tbnz"):regs={}
            regs.update(new)
        constructors.append({"target_va":va(t),"linear_window":window(t,0x220),"direct_edges":edges,
                             "vtable_store_candidates":stores})
    # Post-CI focus: follow the observed allocation merge targets, not the
    # first unconditional branch in the constructor. Verify exact store opcodes
    # and source formations against authenticated text before reading the table.
    specs=[
      ("IsMyVillage",0x0114A400,0x0114A4B4,0x04973408,None,0xb0,
       [(0x0114A4A0,"08"),(0x0114A4A4,"08"),(0x0114A4B0,"08")]),
      ("NetDemoNextStep",0x0112B604,0x0112B6F0,None,0x04BB8500,0xf8,[]),
      ("NetIsDemoPlayer",0x01164D58,0x01164E0C,0x049753D8,None,0xb0,[]),
      ("NetEnterVillage",0x01111FA0,0x01112070,0x049521A0,None,0xd8,[])]
    out.mkdir(parents=True,exist_ok=True)
    focused=[]
    for label,ctor,store,direct,got,size,_ in specs:
        rva=store-BASE
        store_raw=matched(rva,4)
        expected=bytes.fromhex("090000f9" if got else "080000f9")
        if store_raw!=expected:raise ValueError("constructor store drift "+label)
        if got:
            t=ptr(got-BASE)
            if t is None:raise ValueError("missing relocated vptr GOT "+label)
            ap=t+0x10
        else:
            # Recover the last ADRP+ADD+ADD to x8 from the actual constructor.
            a=None
            for i in ins(rva-0x24,0x24):
                w=int.from_bytes(i.bytes,"little")
                p=adrp_target(w,i.address);ad=add_imm(w)
                if p is not None and w&31==8:a=p
                elif ad and ad["rd"]==8 and ad["rn"]==8 and a is not None:a+=ad["imm"]
            ap=a
            if ap is None or ap+BASE!=direct:raise ValueError("address point drift "+label)
        record={"name":label,"constructor_va":hex(ctor),"size":size,"store_va":hex(store),
                "store_context":window(rva-0x28,0x30),"address_point_va":va(ap),
                "got_slot_va":hex(got) if got else None,"got_relocation":rel.get(got-BASE) if got else None,
                "slots":slots(ap),"method_roles_verified":False}
        if label=="NetDemoNextStep":
            # Verify original parameter string bytes and descriptor vptr aliases.
            record["parameter_literals"]=[]
            for a in (0x3fc499f,0x3f7ebb1):
                b=bytearray()
                for k in range(128):
                    x=matched(a+k,1)
                    if x is None or x==bytes(1):break
                    b.extend(x)
                record["parameter_literals"].append({"rva":hex(a),"va":va(a),"raw":b.hex(),
                    "text":b.decode("utf-8",errors="replace")})
            record["descriptor_got"]=[{"slot_va":va(q),"relocation":rel.get(q),
                    "target_va":va(ptr(q)) if ptr(q) is not None else None}
                    for q in (0x4ab6560,0x4ab2020)]
        focused.append(record)
    (out/"focused_vtables.json").write_text(json.dumps(focused,ensure_ascii=False,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FOCUSED_VTABLES",json.dumps([{"name":x["name"],"address_point_va":x["address_point_va"],
        "slots":[[s["offset"],s["target_va"]] for s in x["slots"] if s["entry_window"]]} for x in focused]))
    # Method boundaries use the next observed distinct vtable entry; not a full CFG.
    method_specs=[("IsMyVillage",0x010417e8,0x0104191c),
                  ("NetDemoNextStep",0x00d6fca0,0x00d7053c),
                  ("NetIsDemoPlayer",0x01070090,0x01070180)]
    method_report=[]
    for label,begin,stop in method_specs:
        rows=ins(begin-BASE,stop-begin)
        branches=[]; formed=[]
        for i in rows:
            w=int.from_bytes(i.bytes,"little")
            t=branch_target(w,i.address)
            if t is not None:
                branches.append({**row(i),"target_va":va(t),"inside_method":begin-BASE<=t<stop-BASE,
                                 "target_window":window(t,0x100) if i.mnemonic=="bl" and not(begin-BASE<=t<stop-BASE) else []})
        # Step literals are read from matched original bytes, not inferred hashes.
        for i in rows:
            w=int.from_bytes(i.bytes,"little");a=adr_target(w,i.address)
            p=adrp_target(w,i.address)
            if a is not None: candidates=[a]
            elif p is not None:
                candidates=[]
                for f in ins(i.address+4,0x20):
                    fw=int.from_bytes(f.bytes,"little");ad=add_imm(fw)
                    if ad and ad["rn"]==(w&31):
                        candidates.append(p+ad["imm"])
                    if f.mnemonic in ("b","bl","blr","ret","br"):break
            else:continue
            for a in candidates:
                b=bytearray()
                for k in range(64):
                    v=matched(a+k,1)
                    if v is None or v==bytes(1):break
                    b.extend(v)
                if len(b)>=3 and all(32<=v<127 for v in b):
                    formed.append({"site_va":va(i.address),"candidate_va":va(a),"text":b.decode("ascii")})
        method_report.append({"name":label,"begin_va":hex(begin),"end_exclusive_va":hex(stop),
                              "instructions":[row(i) for i in rows],"direct_branches":branches,
                              "literal_candidates":formed,"runtime_verified":False})
    (out/"arrival_methods.json").write_text(json.dumps(method_report,ensure_ascii=False,indent=2)+chr(10),encoding="utf-8")
    # Recover the original seven-entry byte jump table at the observed BR.
    # The table stores word offsets from RVA 0xC70224, not state values.
    dispatch_rva=0xC70224
    jump_raw=matched(0x4069C1C,7)
    if jump_raw is None or len(jump_raw)!=7:
        raise ValueError("arrival step jump table not matched")
    step_names=("cSaveSuccess","cSaveFailed","cSaveDone","cStartArriveDemo",
                "cArriveVisitor","cLeaveVisitor","cSeeOffVisitor")
    step_dispatch=[]
    for k,delta in enumerate(jump_raw):
        target=dispatch_rva+4*delta
        if not dispatch_rva<=target<0xC7053C:
            raise ValueError("arrival step jump target outside method")
        step_dispatch.append({"step":step_names[k],"index":k,"raw_byte":delta,
                              "target_rva":hex(target),"target_va":va(target),
                              "entry_window":window(target,0x40)})
    # Enumerate direct branches and immediate stores across authenticated text.
    # A displacement alone does NOT establish SaveDataMgr ownership. Report
    # candidates, including wide stores overlapping the flag/request bytes.
    targets={0x2603058:"backend_selector",0x2603140:"thread_gate",
             0x2603290:"backend_construct",0x26052B0:"backend_cleanup",
             0x2569430:"village_compare_helper"}
    callers=[]; stores=[]
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+off*4
        if (w&0x7c000000)==0x14000000:
            imm=w&0x03ffffff
            if imm&0x02000000: imm-=0x04000000
            dst=pc+4*imm
            if dst in targets:
                callers.append({"rva":hex(pc),"va":va(pc),"opcode":struct.pack("<I",w).hex(),
                                "kind":"bl" if w&0x80000000 else "b",
                                "target_rva":hex(dst),"target":targets[dst],
                                "context":window(pc-0x10,0x24)})
        # STRB/STRH/STR W/STR X unsigned-immediate encodings.
        if (w&0x3fc00000)==0x39000000:
            width=1<<((w>>30)&3)
            disp=((w>>10)&0xfff)*width
            if disp<0x511 and disp+width>0x508:
                item={"rva":hex(pc),"va":va(pc),"opcode":struct.pack("<I",w).hex(),
                      "disp":hex(disp),"width":width,"base_reg":(w>>5)&31,
                      "source_reg":w&31,"owner_verified":False}
                if 0x25E0000<=pc<0x2630000:
                    item["context"]=window(pc-0x18,0x30)
                stores.append(item)
    mode_report={"schema":"acnh303-mode3-static-candidates-v1",
                 "elf_sha256":sha(elf),"nso_sha256":sha(nso),
                 "jump_table_rva":"0x4069c1c","jump_table_raw":jump_raw.hex(),
                 "step_dispatch":step_dispatch,"direct_callers":callers,
                 "immediate_store_candidates":stores,"runtime_verified":False,
                 "limits":"Immediate scalar STR candidates only; indirect branches, computed addresses, pair/vector/atomic stores and object provenance not resolved. Step indices are parser indices, not session state values."}
    (out/"mode3_step_dispatch.json").write_text(json.dumps(mode_report,indent=2)+chr(10),encoding="utf-8")
    json.loads((out/"mode3_step_dispatch.json").read_text("utf-8"))
    print("MODE3_STEP_DISPATCH",json.dumps([{"step":s["step"],"target_rva":s["target_rva"]} for s in step_dispatch]))
    print("MODE3_STATIC_CANDIDATES",json.dumps({"direct_callers":len(callers),"immediate_stores":len(stores),"runtime_verified":False}))
    # Validate JSON serialization itself; no literal backslash-n suffix permitted.
    json.loads((out/"focused_vtables.json").read_text("utf-8"))
    json.loads((out/"arrival_methods.json").read_text("utf-8"))
    # Decode the actual seven-entry unsigned byte jump table (not guessed by
    # order of the case blocks). BR base = RVA 0xC70224, scale = 4.
    jump=matched(0x4069c1c,7)
    if jump is None:raise ValueError("unmatched Step jump table")
    step_names=("cSaveSuccess","cSaveFailed","cSaveDone","cStartArriveDemo",
                "cArriveVisitor","cLeaveVisitor","cSeeOffVisitor")
    case_rows=[]
    for n,step in enumerate(step_names):
        target=0xc70224+4*jump[n]
        if not 0xc70224<=target<0xc7053c:raise ValueError("invalid Step case target")
        case_rows.append({"step":step,"enum":n,"table_byte":jump[n],"target_rva":hex(target),
                          "target_va":va(target),"window":window(target,0x90)})
    # Known helper roots from reviewed C and the preceding authenticated BL.
    helpers=[]
    for label,a,n in (("ownership_compare",0x02569430,0x160),
                      ("player_record_resolver",0x024830c0,0x400),
                      ("network_queue",0x01cb1df0,0x200),
                      ("demo_parameter_consumer",0x02817d90,0x240)):
        rows=ins(a,n)
        edges=[]
        for i in rows:
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({**row(i),"target_va":va(t)})
        helpers.append({"name":label,"rva":hex(a),"va":va(a),"window":list(map(row,rows)),
                        "direct_branches":edges})
    # Confirm original relocation aliases when present. A missing relocation
    # does not imply a runtime pointer has been resolved.
    anchors=(0x4ab32e0,0x4ab5038,0x4bd19d8,0x53f5738,0x538e168,0x527d558,
             0x54021a0,0x5474040,0x526e660,0x54c1b58,0x54c1098)
    roots=[{"rva":hex(a),"va":va(a),"relocation":rel.get(a),
            "aliases":[va(q) for q,rr in rel.items() if rr.get("addend")==a and ptr(q)==a]}
            for a in anchors]
    step_report={"schema":"acnh303-arrival-step-jump-table-v1","table_rva":"0x4069c1c",
                 "base_rva":"0xc70224","raw":jump.hex(),"cases":case_rows,
                 "helpers":helpers,"roots":roots,"runtime_verified":False}
    (out/"arrival_step_dispatch.json").write_text(json.dumps(step_report,indent=2)+chr(10),encoding="utf-8")
    json.loads((out/"arrival_step_dispatch.json").read_text("utf-8"))
    print("ARRIVAL_STEP_DISPATCH",json.dumps([{"step":x["step"],"enum":x["enum"],"target_va":x["target_va"]} for x in case_rows]))
    # Session +3D0 candidate write survey. An offset match is NOT proof of
    # object identity; distinguish direct 32-bit stores, overlapping stores
    # and paired stores. Register immediates are bounded local hints only.
    def store_candidates(w):
        # Unsigned-immediate integer STR (including byte/halfword).
        if w&0x3fc00000==0x39000000:
            width=1<<((w>>30)&3);off=((w>>10)&0xfff)*width
            return [(off,width,w&31,(w>>5)&31,"unsigned")]
        # Integer STP, signed imm7, offset/pre/post modes.
        if w&0x3e400000==0x28000000 and (w>>30)&3 in (0,2):
            width=4 if (w>>30)&3==0 else 8
            d=(w>>15)&0x7f;d=d-128 if d&64 else d
            mode=(w>>23)&3
            off=0 if mode==1 else d*width
            return [(off,width,w&31,(w>>5)&31,"pair"),
                    (off+width,width,(w>>10)&31,(w>>5)&31,"pair")]
        return []
    def imm_hint(site,reg):
        if reg==31:return {"value":0,"source":"zero_register"}
        for i in reversed(ins(max(start,site-0x30),min(0x30,site-start))):
            if i.mnemonic in ("bl","blr","b","br","ret") or i.mnemonic.startswith("b.") or i.mnemonic in ("cbz","cbnz","tbz","tbnz"):break
            try:_,wr=i.regs_access()
            except Exception:break
            if not any(idx(i,r)==reg for r in wr):continue
            if i.mnemonic in ("mov","movz") and len(i.operands)>=2 and i.operands[1].type==2:
                return {"value":i.operands[1].imm,"source":"bounded_linear_hint","site_va":va(i.address)}
            break
        return None
    writes=[];controls=set()
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k
        for off,width,rt,rn,kind in store_candidates(w):
            if off>=0x3d4 or off+width<=0x3d0:continue
            hint=imm_hint(site,rt)
            # Full scan is preserved; only local 0..4 and network-region
            # candidates get larger contexts to bound artifact size.
            local=bool(hint and hint["value"] in (0,1,2,3,4))
            in_network=0x1b00000<=site<0x1d00000
            rec={"site_va":va(site),"rva":hex(site),"bytes":struct.pack("<I",w).hex(),
                 "offset":hex(off),"width":width,"rt":rt,"rn":rn,"kind":kind,
                 "value_hint":hint,"owner_verified":False}
            if local or in_network:rec["context"]=window(site-0x28,0x50)
            writes.append(rec)
            if site==0xc7040c:controls.add("arrive_clear")
    if "arrive_clear" not in controls:raise ValueError("known cArriveVisitor clear not captured")
    # Preserve the separately observed wait consumer and constructor paths.
    wait_windows=[]
    for label,a,n in (("NetWaitDemo_consumer",0xc87de8,0x240),
                      ("NetWaitDemo_kind_parser",0xc879a8,0x440),
                      ("session_init_candidate",0x1c41828,0x480),
                      ("session_message_consumer",0x1c651dc,0x920)):
        wait_windows.append({"name":label,"rva":hex(a),"window":window(a,n)})
    write_report={"schema":"acnh303-arrival-session-field-writers-v1",
        "field":"0x3D0","controls":sorted(controls),"candidates":writes,"wait_windows":wait_windows,
        "limits":"Immediate integer STR and STP overlaps only; misses derived bases, indexed stores, memset, atomics and SIMD. Local value hints are not CFG dataflow or object identity. No runtime writes or network sends.",
        "runtime_verified":False}
    (out/"arrival_session_writers.json").write_text(json.dumps(write_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_WRITER_SUMMARY",json.dumps({"candidates":len(writes),
        "value_4_hints":[x["site_va"] for x in writes if x["value_hint"] and x["value_hint"]["value"]==4],
        "controls":sorted(controls)}))
    # Resolve direct call and relocation references to the adjacent wait
    # callbacks. Address-point/owner inference is intentionally separate.
    wait_targets={0x1c599e0:"set3",0x1c59a1c:"poll3",0x1c59a40:"set4",
                  0x1c59a4c:"poll4",0x1c651dc:"message_consumer",
                  0xc87de8:"wait_demo_consumer",0x25ee9a4:"manager_callback_candidate"}
    wait_refs=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+4*k
        if w&0x7c000000!=0x14000000:continue
        imm=w&0x3ffffff
        if imm&0x2000000:imm-=0x4000000
        dst=pc+imm*4
        if dst in wait_targets:
            wait_refs.append({"kind":"bl" if w&0x80000000 else "b","site_rva":hex(pc),
                              "target_rva":hex(dst),"name":wait_targets[dst],
                              "context":window(pc-0x20,0x44)})
    wait_tables=[]
    for q,rr in sorted(rel.items()):
        if rr.get("addend") not in wait_targets:continue
        t=ptr(q)
        if t not in wait_targets:continue
        wait_tables.append({"slot_rva":hex(q),"target_rva":hex(t),"name":wait_targets[t],
                            "relocation":rr,"nearby_slots":slots(q)})
    # Preserve the complete known function windows, not merely the STORE site.
    focus=[]
    for label,a,n in (("wait_set_poll_cluster",0x1c59900,0x240),
                      ("wait_demo_consumer_extended",0xc87de8,0x2a0),
                      ("manager_completion_candidate",0x25ee9a4,0x148),
                      ("session_message_consumer_extended",0x1c651dc,0x900)):
        focus.append({"name":label,"rva":hex(a),"window":window(a,n)})
    # Control gate: authenticate all three words of the short setter.
    if matched(0x1c59a40,12)!=bytes.fromhex("8800805208d003b9c0035fd6"):
        raise ValueError("wait state 4 setter drift")
    followup={"schema":"acnh303-wait-callback-bindings-v1","direct_references":wait_refs,
              "relocation_references":wait_tables,"focus":focus,
              "setter_opcode_verified":True,"runtime_verified":False,
              "limits":"Direct B/BL and authenticated relocation references only. Nearby tables may cross adjacent objects; callback owner requires additional proof."}
    (out/"arrival_wait_bindings.json").write_text(json.dumps(followup,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_WAIT_BINDINGS",json.dumps({"direct":len(wait_refs),
        "relocations":len(wait_tables),"by_target":{n:{"direct":sum(x["name"]==n for x in wait_refs),
        "relocations":sum(x["name"]==n for x in wait_tables)} for n in wait_targets.values()},
        "setter_opcode_verified":True}))
    # Focus on actual state-4 setter/predicate recovered in prior CI.
    # No function invocations; inspect original code and relocation records only.
    specs={"set3":0x1c599e0,"set4":0x1c59a40,"not4":0x1c59a4c,
           "not3":0x1c59a1c,"set5_a":0x1c614ac,"set5_b":0x1c61a38,
           "set5_c":0x1c635bc}
    # Assert decoded semantics rather than trusting a guessed instruction word.
    check=ins(specs["set4"],12)
    if len(check)!=3 or check[0].mnemonic!="mov" or check[0].op_str!="w8, #4" or check[1].op_str!="w8, [x0, #0x3d0]" or check[2].mnemonic!="ret":
        raise ValueError("state4 setter control drift")
    target_names=defaultdict(list)
    for label,a in specs.items():target_names[a].append(label)
    callers=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k;t=branch_target(w,site)
        if t in target_names:
            callers.append({"site_va":va(site),"target_va":va(t),"names":target_names[t],
                            "context":window(site-0x30,0x70)})
    references=[]
    for q,rr in rel.items():
        t=rr.get("addend")
        if t in target_names and ptr(q)==t:
            references.append({"slot_va":va(q),"target_va":va(t),"names":target_names[t],
                               "relocation":rr,"nearby_slots":slots(q)})
    # Recover nearby pointer-table references without treating proximity as proof.
    watched={int(x["slot_va"],16)-BASE for x in references}
    watched|={q for q,rr in rel.items() if rr.get("addend") in watched and ptr(q)==rr.get("addend")}
    table_refs=[]
    watched_pages={q&~4095 for q in watched}
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k;page=adrp_target(w,site)
        a=adr_target(w,site)
        if a in watched:table_refs.append({"site_va":va(site),"address_va":va(a),"context":window(site-0x18,0x48)})
        if page not in watched_pages:continue
        for i in ins(site+4,0x18):
            fw=int.from_bytes(i.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw)
            if ad and ad["rn"]==w&31:a=page+ad["imm"]
            elif ld and ld["rn"]==w&31:a=page+ld["imm"]
            else:a=None
            if a in watched:table_refs.append({"site_va":va(site),"address_va":va(a),"context":window(site-0x18,0x48)})
            if i.mnemonic in ("b","bl","blr","ret","br"):break
    # Record neighboring field writes, preserving packed 64-bit values as hints.
    progress=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k
        if not 0x1c40000<=site<0x1c80000:continue
        for off,width,rt,rn,kind in store_candidates(w):
            if off>=0x3dc or off+width<=0x3d0:continue
            hint=imm_hint(site,rt)
            fields={}
            if hint and width>=4:
                for f in (0x3d0,0x3d4,0x3d8):
                    if off<=f and f+4<=off+width:fields[hex(f)]=(hint["value"]>>(8*(f-off)))&0xffffffff
            progress.append({"site_va":va(site),"offset":hex(off),"width":width,
                             "hint":hint,"covered_u32_hints":fields,
                             "context":window(site-0x20,0x48)})
    report={"schema":"acnh303-arrival-state4-lifecycle-v1","setter_control_verified":True,
            "cluster":window(0x1c59980,0x140),"direct_callers":callers,
            "relative_pointer_references":references,"table_address_candidates":table_refs,
            "progress_store_candidates":progress,"runtime_verified":False,
            "limits":"Direct branches and relocation entries do not prove runtime registration or receiver identity. Local MOV hints may omit MOVK/other paths; packed hints are not proven values. Offset matches may be other objects. No network commands or live writes."}
    (out/"arrival_state4_lifecycle.json").write_text(json.dumps(report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_STATE4_LIFECYCLE",json.dumps({"direct_callers":len(callers),"relocations":len(references),
        "table_address_candidates":len(table_refs),"progress_candidates":len(progress)}))
    # Expand from individual slots to the surrounding original callback tables.
    # A 16-byte record can be a member-function pointer with an adjustment word;
    # do not assign ABI or exact boundaries from shape alone.
    group_centers={"A":0x4a55ba8-BASE,"B":0x4a561c8-BASE,"C":0x4a56748-BASE}
    def callback_record(q):
        b=matched(q,16)
        if b is None:return None
        t=ptr(q)
        return {"slot_va":va(q),"raw":b.hex(),"target_va":va(t) if t is not None else None,
                "second_u64":hex(int.from_bytes(b[8:],"little")),
                "second_relocation":rel.get(q+8),"code_target":t is not None and start<=t<end and t%4==0}
    tables=[];ranges=[]
    for label,center in group_centers.items():
        lo=center;hi=center+16
        # Limit the shape scan so adjacent arrays cannot silently absorb all data.
        for direction in (-1,1):
            for k in range(1,129):
                q=center+direction*16*k;v=callback_record(q)
                if v is None or not v["code_target"] or v["second_u64"]!="0x0" or v["second_relocation"]:break
                if direction<0:lo=q
                else:hi=q+16
        ranges.append((label,lo,hi))
        records=[callback_record(q) for q in range(lo,hi,16)]
        tables.append({"name":label,"center_va":va(center),"shape_begin_va":va(lo),"shape_end_exclusive_va":va(hi),
                       "shape_records":records,"boundary_before":callback_record(lo-16),
                       "boundary_after":callback_record(hi),"scan_capped":lo==center-128*16 or hi==center+129*16})
    # Include headers and every record address, not just the two setter slots.
    lo=min(a for _,a,b in ranges)-0x100;hi=max(b for _,a,b in ranges)+0x100
    def in_span(a):return isinstance(a,int) and lo<=a<hi
    data_refs=[]
    for q,rr in rel.items():
        t=rr.get("addend")
        if in_span(t) and ptr(q)==t:data_refs.append({"slot_va":va(q),"target_va":va(t),"relocation":rr})
    alias_slots={int(x["slot_va"],16)-BASE for x in data_refs}
    pages=set(range(lo&~4095,(hi+4095)&~4095,4096))|{x&~4095 for x in alias_slots}
    code_refs=[];seen=set()
    def note(site,a,kind):
        if not(in_span(a) or a in alias_slots):return
        key=(site,a,kind)
        if key in seen:return
        seen.add(key)
        code_refs.append({"site_va":va(site),"address_va":va(a),"kind":kind,
                          "relocated_target_va":va(ptr(a)) if a in alias_slots and ptr(a) is not None else None,
                          "context":window(site-0x30,0xa0)})
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+k*4
        a=adr_target(w,site);page=adrp_target(w,site)
        if a is not None:note(site,a,"ADR")
        if page not in pages:continue
        # Conservative local reaching definitions through MOV/ADD/LDR.
        regs={w&31:page}
        for i in ins(site+4,0x80):
            fw=int.from_bytes(i.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw);new={}
            if ad and ad["rn"] in regs:
                a=regs[ad["rn"]]+ad["imm"];new[ad["rd"]]=a;note(i.address,a,"ADD")
            if ld and ld["rn"] in regs:
                a=regs[ld["rn"]]+ld["imm"];note(i.address,a,"LDR")
                if fw&0xffc00000==0xf9400000 and a in alias_slots and ptr(a) is not None:new[ld["rt"]]=ptr(a)
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if s in regs and d is not None:new[d]=regs[s]
            if i.mnemonic in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):break
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:break
            regs.update(new)
            if not regs:break
    # Export unique neighboring method entries once. Windows may include adjacent functions.
    targets=sorted({int(x["target_va"],16)-BASE for t in tables for x in t["shape_records"] if x and x["code_target"]})
    method_entries=[{"va":va(t),"window":window(t,0x100)} for t in targets]
    # Inspect candidate session initialization and root publication code for
    # the table pointers or dynamic receiver. The wider windows are bounded.
    owner_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in
        (("session_init_candidate",0x1c41828,0x1000),("session_consumer",0x1c651dc,0xa00),
         ("shared_pre_arrival_A",0x1c55bd0,0x210),("shared_pre_arrival_BC",0x1c55de0,0x180),
         ("shared_after_arrival",0x1c557d0,0x1e4))]
    table_report={"schema":"acnh303-arrival-table-shape-v1","tables":tables,
                  "scan_range_va":[va(lo),va(hi)],"data_references":data_refs,
                  "code_address_candidates":code_refs,"method_entries":method_entries,
                  "owner_windows":owner_windows,"runtime_verified":False,
                  "limits":"Contiguous same-shaped records are not proven array boundaries; adjacent arrays may merge. Local ADRP tracking omits control-flow and derived addresses; candidates are not runtime dispatch. No game code invocation."}
    (out/"arrival_callback_tables.json").write_text(json.dumps(table_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CALLBACK_TABLES",json.dumps({"shapes":[[t["name"],t["shape_begin_va"],t["shape_end_exclusive_va"],len(t["shape_records"])] for t in tables],
          "data_references":len(data_refs),"code_address_candidates":len(code_refs),"unique_methods":len(targets)}))
    # Authenticate NetWaitDemo Kind literals and its separate jump table.
    wait_kinds=(("cStartSave",0x4853728),("cEndSave",0x4853735),
                ("cVisitorArrive",0x4853740),("cEnterDream",0x4853751),
                ("cExitDream",0x485375f),("cStartGym",0x485376c))
    wait_jump=matched(0x4069c84,6)
    if wait_jump is None:raise ValueError("unmatched wait kind jump table")
    wait_cases=[]
    for k,(name,addr) in enumerate(wait_kinds):
        literal=matched(addr,len(name)+1)
        if literal!=name.encode("ascii")+bytes(1):
            raise ValueError("wait kind literal drift "+name)
        target=0xc87e58+4*wait_jump[k]
        if not 0xc87e58<=target<0xc88048:
            raise ValueError("invalid wait kind target")
        wait_cases.append({"kind":name,"index":k,"literal_rva":hex(addr),
            "raw_byte":wait_jump[k],"target_rva":hex(target),"entry_window":window(target,0x80)})
    # Authenticate three independent callback descriptor pairs.
    pairs=[]
    for q in (0x4955ba8,0x49561c8,0x4956748):
        if ptr(q)!=0x1c59a40 or ptr(q+0x10)!=0x1c59a4c:
            raise ValueError("state4 callback pair drift")
        pair_bytes=matched(q,0x20)
        if pair_bytes is None:raise ValueError("state4 callback descriptor missing")
        pairs.append({"slot_rva":hex(q),"raw":pair_bytes.hex(),"set_target":hex(ptr(q)),
                      "poll_target":hex(ptr(q+0x10)),"trailing_words_zero":pair_bytes[8:16]==bytes(8) and pair_bytes[24:32]==bytes(8)})
    report_wait={"schema":"acnh303-wait-kind-dispatch-v1","table_rva":"0x4069c84",
                 "base_rva":"0xc87e58","raw":wait_jump.hex(),"cases":wait_cases,
                 "state4_descriptor_pairs":pairs,"runtime_verified":False}
    (out/"arrival_wait_kind_dispatch.json").write_text(json.dumps(report_wait,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_WAIT_KIND_DISPATCH",json.dumps({"raw":wait_jump.hex(),
         "cases":[{"kind":c["kind"],"index":c["index"],"target_rva":c["target_rva"]} for c in wait_cases],
         "pairs":len(pairs),"runtime_verified":False}))
    # Mode3 manager completion gate: direct scalar accesses, callback roots
    # and embedded task object registration. No inferred receiver ownership.
    gate_targets={0x25ee9a8:"request_notify",0x25ee9c4:"task_enqueue",
                  0x25eea60:"completion_callback",0x2603290:"backend_construct",
                  0x2602f58:"request_prepare",0x3dbb160:"notify_helper"}
    gate_accesses=[]; gate_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+4*k
        if w&0x7c000000==0x14000000:
            imm=w&0x3ffffff
            if imm&0x2000000:imm-=0x4000000
            target=pc+imm*4
            if target in gate_targets:
                gate_calls.append({"site_rva":hex(pc),"target_rva":hex(target),
                    "name":gate_targets[target],"context":window(pc-0x18,0x34)})
        op=w&0x3fc00000
        if op not in (0x39000000,0x39400000):continue
        width=1<<((w>>30)&3);disp=((w>>10)&0xfff)*width
        if not disp<=0x511<disp+width:continue
        item={"rva":hex(pc),"kind":"store" if op==0x39000000 else "load",
              "width":width,"disp":hex(disp),"opcode":struct.pack("<I",w).hex(),
              "base_reg":(w>>5)&31,"rt":w&31,"owner_verified":False}
        if 0x25e0000<=pc<0x2630000:
            item["context"]=window(pc-0x30,0x50)
        gate_accesses.append(item)
    gate_relocations=[]
    for q,rr in rel.items():
        t=rr.get("addend")
        if t in gate_targets and ptr(q)==t:
            gate_relocations.append({"slot_rva":hex(q),"target_rva":hex(t),
                "name":gate_targets[t],"nearby_slots":slots(q)})
    if matched(0x25eea60,8)!=bytes.fromhex("08445439e8010034"):
        raise ValueError("completion gate opcode drift")
    gate_report={"schema":"acnh303-mode3-completion-gate-v1","accesses":gate_accesses,
                 "direct_calls":gate_calls,"relocations":gate_relocations,
                 "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in
                     (("manager_callbacks",0x25ee9a8,0x140),("request_prepare",0x2602f58,0x100))],
                 "runtime_verified":False,
                 "limits":"Scalar immediate accesses overlapping +511 are candidates; misses derived bases, pair, SIMD, atomic and indirect accesses. No object identity inferred."}
    (out/"mode3_completion_gate.json").write_text(json.dumps(gate_report,indent=2)+chr(10),encoding="utf-8")
    print("MODE3_COMPLETION_GATE",json.dumps({"accesses":len(gate_accesses),
        "stores":sum(x["kind"]=="store" for x in gate_accesses),
        "local":[{k:v for k,v in x.items() if k!="context"} for x in gate_accesses if "context" in x],
        "calls":len(gate_calls),"relocations":len(gate_relocations)}))
    # Decode the six bounded flow tables from authenticated initialization evidence.
    # These are research labels, not recovered game type names.
    flow_specs=(("A",0x49559c8,22,15),("A_alt",0x4955c88,17,None),
                ("B",0x4955f48,27,20),("B_alt",0x49562a8,19,None),
                ("C",0x4956548,23,16),("C_alt",0x4956828,14,None))
    flow_tables=[]; flow_methods=set()
    for label,base,count,arrival_index in flow_specs:
        records=[]
        for k in range(count):
            q=base+0x20*k
            raw_record=matched(q,0x20)
            if raw_record is None:raise ValueError("unmatched flow record "+label)
            halves=[]
            for off in (0,16):
                p=q+off; target=ptr(p)
                adjustment=int.from_bytes(raw_record[off+8:off+16],"little",signed=True)
                is_code=target is not None and start<=target<end and target%4==0
                if is_code:flow_methods.add(target)
                halves.append({"slot_rva":hex(p),"raw_word":hex(int.from_bytes(raw_record[off:off+8],"little")),
                    "target_rva":hex(target) if target is not None else None,
                    "code_target":is_code,"second_word":adjustment,"relocation":rel.get(p),
                    "second_relocation":rel.get(p+8)})
            records.append({"index":k,"rva":hex(q),"raw":raw_record.hex(),
                            "first":halves[0],"second":halves[1]})
        if arrival_index is not None:
            r=records[arrival_index]
            if r["first"]["target_rva"]!="0x1c59a40" or r["second"]["target_rva"]!="0x1c59a4c":
                raise ValueError("flow arrival pair drift "+label)
        flow_tables.append({"label":label,"base_rva":hex(base),"count":count,
            "end_rva":hex(base+count*0x20),"records":records,
            "arrival_indices":[r["index"] for r in records if r["first"]["target_rva"]=="0x1c59a40" and r["second"]["target_rva"]=="0x1c59a4c"]})
    # Record both initialization and indirect dispatcher windows.  Do not
    # interpret a fixed-size window as a proven function boundary.
    dispatcher_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in
        (("A_init_and_dispatch",0x1c45270,0x400),("B_init_and_dispatch",0x1c45c00,0x400),
         ("C_init_and_dispatch",0x1c46990,0x400),("short_flow_dispatch",0x1c437bc,0x140),
         ("wait_demo",0xc87de8,0x260))]
    # Compare matching callback pairs across variants without guessing their roles.
    from collections import Counter
    pair_counts=Counter((r["first"]["target_rva"],r["second"]["target_rva"])
        for t in flow_tables for r in t["records"])
    method_windows=[{"rva":hex(a),"window":window(a,0x80)} for a in sorted(flow_methods)]
    flow_report={"schema":"acnh303-flow-records-v1","record_size":32,"tables":flow_tables,
        "pair_counts":[{"first":a,"second":b,"count":n} for (a,b),n in pair_counts.most_common()],
        "method_windows":method_windows,"dispatcher_windows":dispatcher_windows,
        "runtime_verified":False,"limits":"Bounds from reviewed initializer windows; table labels and two 16-byte descriptor roles remain research candidates. No game calls."}
    (out/"arrival_flow_records.json").write_text(json.dumps(flow_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FLOW_RECORDS",json.dumps({"tables":[{"label":t["label"],"count":t["count"],
        "arrival_indices":t["arrival_indices"],"code_descriptors":sum(r[x]["code_target"] for r in t["records"] for x in ("first","second")),
        "nonzero_second_words":sum(r[x]["second_word"]!=0 for r in t["records"] for x in ("first","second"))} for t in flow_tables],
        "unique_methods":len(flow_methods),"unique_pairs":len(pair_counts)}))
    # Focused completion windows for the two cJoinGame variants.
    # The six flow tables are already decoded above; reuse exact bounds.
    join_tables=[t for t in flow_tables if t["label"] in ("A","A_alt")]
    if [t["count"] for t in join_tables]!=[22,17]:raise ValueError("join table count drift")
    if any(t["records"][-1]["second"]["target_rva"]!="0x1c56068" for t in join_tables):
        raise ValueError("join terminal predicate drift")
    focus_specs=[
        ("owner_publish",0x1cbc4e8,0x240),("owner_init_caller",0x1b87f18,0x440),
        ("join_init",0x1c45248,0x1ac),("join_update",0x1c453f4,0x1d0),
        ("join_exit",0x1c455c4,0x1c),("visitor_init",0x1c455e0,0xc),
        ("visitor_update",0x1c455ec,0x21c),("join_last_poll",0x1c56068,0x800),
        ("join_save_poll",0x1c54e2c,0x54),("wait_state5_set",0x1c61490,0x28),
        ("wait_state5_poll",0x1c614b8,0x300),("wait_state5_alt_set",0x1c635a0,0x98),
        ("wait_state5_alt_poll",0x1c63638,0x15c)]
    focus_windows=[]
    for n,a,size in focus_specs:
        rows=ins(a,size);calls=[]
        for i in rows:
            target=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if target is not None:calls.append({**row(i),"target_va":va(target),"inside_window":a<=target<a+size,
                "entry_window":window(target,0x90) if i.mnemonic=="bl" and not(a<=target<a+size) else []})
        focus_windows.append({"name":n,"rva":hex(a),"size":size,"window":list(map(row,rows)),"direct_edges":calls})
    # All referenced join callbacks have bounded original instruction windows;
    # use a next known entry to avoid crossing obvious callback boundaries.
    join_methods=sorted({int(r[k]["target_rva"],16) for t in join_tables for r in t["records"]
                         for k in ("first","second") if r[k]["code_target"]})
    all_known=sorted(flow_methods|set(join_methods))
    join_entries=[]
    for a in join_methods:
        later=next((b for b in all_known if b>a),a+0x800)
        stop=min(later,a+0x800)
        rows=ins(a,stop-a)
        join_entries.append({"rva":hex(a),"end_exclusive_rva":hex(stop),"next_known_entry":hex(later),
            "capped":stop<later,"window":list(map(row,rows))})
    join_report={"schema":"acnh303-join-completion-v1","tables":join_tables,
        "focus":focus_windows,"methods":join_entries,
        "runtime_verified":False,
        "limits":"Bounded windows are not full CFG/function recovery. State names sourced from original registration C; code pointers and windows authenticated against NSO/ELF. No game calls or writes."}
    (out/"arrival_join_completion.json").write_text(json.dumps(join_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_JOIN_COMPLETION",json.dumps({"tables":len(join_tables),"steps":sum(t["count"] for t in join_tables),
        "unique_callbacks":len(join_entries),"focus_windows":len(focus_windows)}))
    # Post-arrival completion comparison: use the six actual final records,
    # not guessed state values. Track the independent scene/demo lock candidate.
    post_tables=[]
    for t in flow_tables:
        if not t["arrival_indices"]:continue
        idx4=t["arrival_indices"][0]
        tail=t["records"][idx4+1:]
        if len(tail)!=6:raise ValueError("post-arrival record count drift")
        post_tables.append({"label":t["label"],"arrival_index":idx4,"tail":tail})
    # Verify receiver self-publication and owner publication from authenticated bytes.
    receiver_sites=(0x1c4199c,0x1cbc638)
    receiver_rows=[]
    for a in receiver_sites:
        ii=ins(a,4)
        if len(ii)!=1 or ii[0].mnemonic!="str":raise ValueError("receiver publication drift")
        receiver_rows.append(row(ii[0]))
    # Resolve the GOT entry used by the final JoinGame predicate.
    root_slot=0x4ab27f0
    root_target=ptr(root_slot)
    if root_target is None:raise ValueError("missing completion root relocation")
    root_aliases=[hex(q) for q,rr in rel.items() if rr.get("addend")==root_target and ptr(q)==root_target]
    lock_accesses=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+4*k
        op=w&0x3fc00000
        if op not in (0x39000000,0x39400000):continue
        width=1<<((w>>30)&3);disp=((w>>10)&0xfff)*width
        if not disp<=0x43c<disp+width:continue
        item={"rva":hex(pc),"kind":"store" if op==0x39000000 else "load",
              "width":width,"disp":hex(disp),"opcode":struct.pack("<I",w).hex(),
              "base_reg":(w>>5)&31,"rt":w&31,"owner_verified":False}
        if item["kind"]=="store" and (0x1b00000<=pc<0x1d00000 or 0x2800000<=pc<0x2840000):
            item["context"]=window(pc-0x20,0x40)
        lock_accesses.append(item)
    post_specs=(("session_self_receiver",0x1c41970,0x60),
                ("owner_session_publish",0x1cbc600,0x60),
                ("demo_request_gate",0x2830ce0,0x230),
                ("shared_post_arrival_poll",0x1c557d0,0x1e4),
                ("shared_post_arrival_gate",0x1c559b8,0x128),
                ("post_arrival_helper",0x1ca7080,0x1b0),
                ("local_wait_helper",0x1c66f58,0x220),
                ("host_visitor_final_poll",0x1c56474,0x400),
                ("join_final_poll",0x1c56068,0x408))
    post_focus=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in post_specs]
    if not any(x["rva"]=="0x1c5644c" and x["kind"]=="store" for x in lock_accesses):
        raise ValueError("known final predicate flag clear missing")
    post_report={"schema":"acnh303-post-arrival-v1","tables":post_tables,
        "receiver_publication":receiver_rows,"completion_root":{"got_rva":hex(root_slot),
        "target_rva":hex(root_target),"aliases":root_aliases},
        "flag_access_candidates":lock_accesses,"focus":post_focus,
        "runtime_verified":False,"limits":"Scalar immediate offset overlap does not establish object identity. Final predicate has side effects; no external invocation."}
    (out/"arrival_post_completion.json").write_text(json.dumps(post_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_POST_COMPLETION",json.dumps({"tables":len(post_tables),
        "tail_records":sum(len(t["tail"]) for t in post_tables),
        "completion_root":hex(root_target),"root_aliases":len(root_aliases),
        "flag_access_candidates":len(lock_accesses),"flag_store_candidates":sum(x["kind"]=="store" for x in lock_accesses)}))
    # Arrival terminal demo submission versus actual completion.
    # Verify the GOT alias and inspect the request globals and bitmask accesses.
    from acnh303_r95_native_eventflags import murmur3
    import re
    flag_got=0x4ab27f0
    flag_root=ptr(flag_got)
    if flag_root!=0x546aa70:raise ValueError("arrival flag owner alias drift")
    req_root=0x54c10d0
    anchors={"flag_got":flag_got,"flag_owner":flag_root,"request_object":req_root,
             "request_pending":req_root+0x9c,"request_name_ptr":req_root+8,
             "request_gate_ptr":0x54cdb40,"request_player":req_root+0xb8,
             "demo_registry_sentinel":0x54c1b58,"demo_registry_head":0x54c1b60}
    focus_specs=[
      ("join_start",0x1c58b7c,0x220),("join_last_poll",0x1c56068,0x408),
      ("join_update",0x1c453f4,0x1d0),("request_submit",0x2830ce0,0x1f0),
      ("request_prepare_alt",0x2830400,0x300),("request_gate_predicate",0x281e3c8,0x180),
      ("demo_setup_consumer",0x2811440,0x900),("demo_update_candidate",0x280e700,0x1400),
      ("demo_init",0x2832fe0,0x800),("flag_set_related_1",0x1c5ce5c,0x100),
      ("flag_set_related_2",0x1c5a798,0x180),("flag_set_related_3",0x1c58a38,0x100),
      ("flag_set_related_4",0x1c5db30,0x200),("flag_set_1",0x1b7538c,0x80),
      ("flag_bit1_transition",0x26c3440,0x300),("flag_bit2_clear",0x1089040,0x400)]
    focus=[]
    for label,a,size in focus_specs:
        focus.append({"name":label,"rva":hex(a),"window":window(a,size)})
    # Scalar immediate accesses to the field and join marker; owner identity
    # is not assumed from the offset alone.
    candidates=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k;op=w&0x3fc00000
        if op not in (0x39000000,0x39400000):continue
        width=1<<((w>>30)&3);off=((w>>10)&0xfff)*width
        fields=[name for name,base,n in (("flag_mask",0x43c,4),("join_marker",0xab1,1))
                if off<base+n and off+width>base]
        if not fields:continue
        rec={"site_va":va(site),"rva":hex(site),"fields":fields,"kind":"load" if op==0x39400000 else "store",
             "width":width,"offset":hex(off),"base_register":(w>>5)&31,"value_register":w&31,"owner_verified":False}
        if 0x1c40000<=site<0x1c80000 or any(a<=site<a+n for _,a,n in focus_specs):
            rec["context"]=window(site-0x20,0x50)
        candidates.append(rec)
    # Find actual address formations for the global roots, with conservative
    # linear register tracking. Preserve GOT and direct root references.
    watch=set(anchors.values())
    aliases={q:rr.get("addend") for q,rr in rel.items() if rr.get("addend") in watch and ptr(q)==rr.get("addend")}
    watch|=set(aliases);pages={a&~4095 for a in watch}
    xrefs=[];seen=set()
    def record_xref(site,a,kind):
        if a not in watch or (site,a,kind) in seen:return
        seen.add((site,a,kind))
        xrefs.append({"site_va":va(site),"address_va":va(a),"kind":kind,
                      "alias_target_va":va(aliases[a]) if a in aliases else None,
                      "context":window(site-0x20,0x60)})
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        site=start+4*k;a=adr_target(w,site);page=adrp_target(w,site)
        if a is not None:record_xref(site,a,"ADR")
        if page not in pages:continue
        regs={w&31:page}
        for i in ins(site+4,0x50):
            fw=int.from_bytes(i.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw);new={}
            if ad and ad["rn"] in regs:
                a=regs[ad["rn"]]+ad["imm"];new[ad["rd"]]=a;record_xref(i.address,a,"ADD")
            if ld and ld["rn"] in regs:
                a=regs[ld["rn"]]+ld["imm"];record_xref(i.address,a,"LDR")
                if fw&0xffc00000==0xf9400000 and a in aliases:new[ld["rt"]]=aliases[a]
            if i.mnemonic in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):break
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:break
            regs.update(new)
            if not regs:break
    # Recover candidate original strings for the two registry hashes seen
    # in the decompiled submit helpers; require matching bytes, not filenames.
    target_hashes={0x6622bd46,(-0x24a26848)&0xffffffff}
    hash_matches=[];checked=0
    for a,data in mapped[1:]:
        for m in re.finditer(rb"[A-Za-z][A-Za-z0-9_./:]{5,127}\x00",data):
            s=m.group()[:-1].decode("ascii");h=murmur3(s);checked+=1
            if h in target_hashes and matched(a+m.start(),len(m.group()))==m.group():
                hash_matches.append({"hash":hex(h),"va":va(a+m.start()),"text":s})
    demo_report={"schema":"acnh303-arrival-demo-lifecycle-v1","anchors":{k:hex(v) for k,v in anchors.items()},
                 "flag_got_relocation":rel.get(flag_got),"focus":focus,"scalar_candidates":candidates,
                 "global_xrefs":xrefs,"registry_hash_candidates":hash_matches,"strings_checked":checked,
                 "runtime_verified":False,"limits":"Scalar offset candidates are not object-proven; local xrefs miss derived addresses and cross-CFG paths. String hash matches require registration verification. No game calls, writes or network actions."}
    (out/"arrival_demo_lifecycle.json").write_text(json.dumps(demo_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_DEMO_LIFECYCLE",json.dumps({"flag_root":hex(flag_root),"scalar_candidates":len(candidates),
        "global_xrefs":len(xrefs),"hash_matches":hash_matches,"strings_checked":checked}))
    # Cross-check exact root-proven local read/modify/write patterns instead of
    # counting unrelated structures with the same displacement.
    # Only a contiguous rooted sequence with identical receiver and value
    # registers is admitted; broader patterns remain in scalar_candidates.
    rooted_rmw=[]; rooted_seen=set()
    known_flow_entries=sorted(flow_methods)
    for xr in xrefs:
        if xr["address_va"] not in (va(flag_got),va(flag_root)):continue
        a=int(xr["site_va"],16)-BASE
        # At a GOT load or direct ADD, the destination holds the address
        # of the pointer slot, not the live object.
        rr=ins(a,4)
        if len(rr)!=1:continue
        i=rr[0]
        if i.mnemonic not in ("ldr","add","adr"):continue
        if not i.operands or i.operands[0].type!=ARM64_OP_REG:continue
        rname=i.reg_name(i.operands[0].reg)
        rows=ins(a+4,0x20)
        # Require explicit dereference and null gate followed by three
        # consecutive instructions using the same 32-bit mask register.
        if len(rows)<5:continue
        deref,gate,load,modify,store=rows[:5]
        if deref.mnemonic!="ldr" or deref.op_str!=f"{rname}, [{rname}]":continue
        if gate.mnemonic!="cbz" or not gate.op_str.startswith(rname+", "):continue
        if load.mnemonic!="ldr" or store.mnemonic!="str":continue
        v=load.op_str.split(", ")[0]
        if not v.startswith("w") or load.op_str!=f"{v}, [{rname}, #0x43c]" or store.op_str!=load.op_str:continue
        if modify.mnemonic not in ("orr","and") or len(modify.operands)!=3 or modify.operands[2].type!=2:continue
        if not modify.op_str.startswith(f"{v}, {v}, "):continue
        if gate.operands[1].type!=2 or gate.operands[1].imm!=store.address+4:continue
        if store.address in rooted_seen:continue
        rooted_seen.add(store.address)
        mask=modify.operands[2].imm&0xffffffff
        prev=max((b for b in known_flow_entries if b<=store.address),default=None)
        rooted_rmw.append({"store_rva":hex(store.address),"operation":modify.mnemonic,
           "mask":hex(mask),"root_form_rva":hex(a),"root_address_va":xr["address_va"],
           "nearest_flow_entry_rva":hex(prev) if prev is not None and store.address-prev<0x800 else None,
           "window":list(map(row,[i,deref,gate,load,modify,store]))})
    expected={"0x1c58d84","0x1c5644c"}
    if not expected.issubset({r["store_rva"] for r in rooted_rmw}):
        raise ValueError("rooted bit3 positive controls missing")
    from collections import Counter
    rmw_summary=Counter((r["operation"],r["mask"]) for r in rooted_rmw)
    # Identify exact flow membership of shared helpers only when their
    # addresses occur in the already authenticated 122 records.
    final_pairs=[]
    for t in flow_tables:
        rec=t["records"][-1]
        final_pairs.append({"label":t["label"],"last_index":rec["index"],
          "enter":rec["first"]["target_rva"],"poll":rec["second"]["target_rva"]})
    rooted_report={"schema":"acnh303-rooted-transition-mask-v1",
       "root_rva":hex(flag_root),"rooted_rmw":sorted(rooted_rmw,key=lambda r:int(r["store_rva"],16)),
       "final_pairs":final_pairs,"positive_controls":sorted(expected),"runtime_verified":False,
       "limits":"Only contiguous root-dereference/null-gate/read/modify/write sequences. Nearest entry is a hint, not function ownership. No writes or game invocation."}
    (out/"arrival_rooted_transition_mask.json").write_text(json.dumps(rooted_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ROOTED_TRANSITION_MASK",json.dumps({"rooted":len(rooted_rmw),
       "by_operation":[[op,mask,n] for (op,mask),n in sorted(rmw_summary.items())],
       "final_pairs":final_pairs}))
    # Autosave coordinator: distinct from Session and the input lock.
    save_owner=ptr(0x4ab27f0)
    if save_owner!=0x546aa70:raise ValueError("save coordinator root drift")
    save_specs=(("allocate_publish",0x25bd8bc,0xe4),("destroy",0x25bd774,0xc0),
                ("initialize",0x25bd9a0,0x1664),("non_idle_predicate",0x25c3834,0x60),
                ("idle_consumer",0x26c3440,0x300),("another_idle_consumer",0x26c413c,0x180),
                ("join_start",0x1c58b7c,0x220),("join_end",0x1c56068,0x408))
    save_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in save_specs]
    save_targets={a:n for n,a,_ in save_specs}
    save_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+4*k;t=branch_target(w,a)
        if t in save_targets:
            save_calls.append({"site_va":va(a),"target_va":va(t),"name":save_targets[t],
                               "context":window(a-0x20,0x48)})
    # Extract original strings in the initializer's address formations.
    # Text names are evidence; numeric index/callback bindings remain separate.
    save_names=[]; seen_names=set()
    for i in ins(0x25bd9a0,0x1664):
        w=int.from_bytes(i.bytes,"little");a=adr_target(w,i.address);page=adrp_target(w,i.address)
        formed=[a] if a is not None else []
        if page is not None:
            for f in ins(i.address+4,0x20):
                fw=int.from_bytes(f.bytes,"little");ad=add_imm(fw)
                if ad and ad["rn"]==(w&31):formed.append(page+ad["imm"])
                if f.mnemonic in ("b","bl","blr","br","ret"):break
        for a in formed:
            b=matched(a,80)
            if b is None or not b.startswith(b"State::"):continue
            name=b.split(bytes(1),1)[0].decode("ascii",errors="replace")
            if (i.address,name) in seen_names:continue
            seen_names.add((i.address,name))
            save_names.append({"site_va":va(i.address),"string_va":va(a),"name":name,
                               "context":window(i.address-0x10,0x38)})
    save_report={"schema":"acnh303-arrival-autosave-coordinator-v1","root_rva":hex(save_owner),
                 "focus":save_windows,"direct_branches":save_calls,"state_name_candidates":save_names,
                 "runtime_verified":False,"limits":"Bounded windows and names are not a complete CFG. State registration and idle semantics reviewed separately in C. No game calls or memory writes."}
    (out/"arrival_autosave_coordinator.json").write_text(json.dumps(save_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_AUTOSAVE_COORDINATOR",json.dumps({"root":hex(save_owner),"names":len(save_names),
        "direct_branches":len(save_calls),"windows":len(save_windows)}))
    # Independent original EventFlow factory candidates for stage and current
    # field, plus player AI. Do not conflate stage category and island identity.
    from acnh303_r95_native_eventflags import murmur3
    field_names=("EventFlowQuerySystemCheckNowStage",
                 "EventFlowQueryStructureIsExistBridgeSlopeCurrentField",
                 "EventFlowQueryPlayerCheckAI")
    join_names=("EventFlowActionNetJoinSessionVillage","EventFlowActionNetFindSessionVillage","EventFlowActionNetFindSessionCloudIsland","EventFlowActionOpenVillageList","EventFlowActionUICloudIslandDialogSelectIsland","EventFlowQueryNetIsDecidedVillage","EventFlowQueryNetFoundVillageNum","EventFlowActionNetDemoLock")
    field_hashes={murmur3(n):n for n in field_names+join_names}
    if len(field_hashes)!=len(field_names)+len(join_names):raise ValueError("factory target hash collision")
    field_factories=[]
    for q,rr in sorted(rel.items()):
        t=ptr(q)
        if t is None or not(start<=t<end and t%4==0):continue
        b=matched(q-8,16)
        if b is None:continue
        h=int.from_bytes(b[:4],"little")
        if h not in field_hashes:continue
        # Recover address formations along constructor windows. These are
        # candidate vtable address points, not a verified execution slot.
        regs={};stores=[]
        for i in ins(t,0x300):
            w=int.from_bytes(i.bytes,"little");rd=w&31;new={}
            a=adr_target(w,i.address);page=adrp_target(w,i.address)
            ad=add_imm(w);ld=ldr_uimm(w)
            if a is not None:new[rd]=a
            elif page is not None:new[rd]=page
            elif ad and ad["rn"] in regs:new[ad["rd"]]=regs[ad["rn"]]+ad["imm"]
            elif ld and ld["rn"] in regs and w&0xffc00000==0xf9400000:
                v=ptr(regs[ld["rn"]]+ld["imm"])
                if v is not None:new[ld["rt"]]=v
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if s in regs and d is not None:new[d]=regs[s]
            if i.mnemonic in ("str","stur","stp") and i.operands and i.operands[0].type==ARM64_OP_REG:
                v=regs.get(idx(i,i.operands[0].reg))
                if v is not None:
                    table=slots(v)
                    if any(x["entry_window"] for x in table):
                        stores.append({**row(i),"address_point_candidate_va":va(v),"slots":table})
            if i.mnemonic in ("ret","br"):break
            # Reset across branch joins; a fallthrough window alone is not CFG.
            if i.mnemonic in ("bl","blr"):regs={k:v for k,v in regs.items() if 19<=k<=28}
            elif i.mnemonic=="b" or i.mnemonic.startswith("b.") or i.mnemonic in ("cbz","cbnz","tbz","tbnz"):
                regs={}
            else:
                try:
                    for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
                except Exception:regs={}
            regs.update(new)
        field_factories.append({"name":field_hashes[h],"hash":hex(h),"record_va":va(q-8),
            "constructor_va":va(t),"raw":b.hex(),"constructor_window":window(t,0x300),
            "vtable_store_candidates":stores})
    join_factories=[f for f in field_factories if f["name"] in join_names]
    field_factories=[f for f in field_factories if f["name"] in field_names]
    join_report={"schema":"acnh303-join-selection-factory-candidates-v1",
        "hashes":{n:hex(murmur3(n)) for n in join_names},
        "factories":join_factories,"counts":{n:sum(f["name"]==n for f in join_factories) for n in join_names},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Hash and RELR candidates plus bounded constructor vptr stores; no final receiver or execute slot proof, no target identity claim."}
    (out/"arrival_join_selection_factories.json").write_text(json.dumps(join_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_JOIN_SELECTION_FACTORIES",json.dumps({"counts":join_report["counts"],"candidates":len(join_factories)}))
    field_report={"schema":"acnh303-current-field-query-candidates-v1",
                 "hashes":{n:hex(murmur3(n)) for n in field_names},
                 "factories":field_factories,"runtime_verified":False,
                 "limits":"Factory hash records and linear vptr candidates do not establish query callback semantics. Stage type is not unique island identity; no game calls or memory writes."}
    (out/"arrival_current_field_queries.json").write_text(json.dumps(field_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CURRENT_FIELD_QUERIES",json.dumps({"factories":[[f["name"],f["constructor_va"],len(f["vtable_store_candidates"])] for f in field_factories]}))
    # Distinguish requested-scene directory from SaveDataMgr selection.
    scene_got=0x4ab27a8
    scene_root=ptr(scene_got)
    if scene_root!=0x509d040:raise ValueError("FieldSystem GOT alias drift")
    scene_aliases={q for q,rr in rel.items() if rr.get("addend")==scene_root and ptr(q)==scene_root}
    scene_watch=scene_aliases|{scene_root}
    scene_pages={q&~4095 for q in scene_watch}
    scene_refs=[];scene_seen=set()
    def note_scene(site,addr,kind):
        if addr not in scene_watch or (site,addr,kind) in scene_seen:return
        scene_seen.add((site,addr,kind))
        scene_refs.append({"rva":hex(site),"address_rva":hex(addr),"kind":kind,
            "alias":addr in scene_aliases,"context":window(site-0x18,0x60)})
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+k*4
        a=adr_target(w,pc);p=adrp_target(w,pc)
        if a is not None:note_scene(pc,a,"ADR")
        if p not in scene_pages:continue
        regs={w&31:p}
        for i in ins(pc+4,0x40):
            fw=int.from_bytes(i.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw);new={}
            if ad and ad["rn"] in regs:
                a=regs[ad["rn"]]+ad["imm"];new[ad["rd"]]=a;note_scene(i.address,a,"ADD")
            if ld and ld["rn"] in regs:
                a=regs[ld["rn"]]+ld["imm"];note_scene(i.address,a,"LDR")
                if fw&0xffc00000==0xf9400000 and a in scene_aliases:new[ld["rt"]]=scene_root
            if i.mnemonic in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):break
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:break
            regs.update(new)
            if not regs:break
    scene_specs=(("field_create",0x12628b8,0xdc),("field_destroy",0x1262770,0xe4),
                 ("field_construct",0x1262994,0x4cc),("requested_scene_resolver",0x1950970,0x174),
                 ("grid_consumer",0x11e5290,0x288),("save_backend_selector",0x2603058,0xe8),
                 ("player_record_resolver",0x24830c0,0x400),("ownership_compare",0x2569430,0x160))
    scene_focus=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in scene_specs]
    scene_selectors=[{"site_rva":x["rva"],"context":window(int(x["rva"],16)-0x40,0xc0)}
                       for x in mode_report["direct_callers"] if x["target"]=="backend_selector"]
    if len(scene_selectors)!=32:raise ValueError("backend selector caller count drift")
    scene_report={"schema":"acnh303-current-field-candidates-v1",
        "field_root_rva":hex(scene_root),"field_got_rva":hex(scene_got),
        "field_aliases":[hex(q) for q in sorted(scene_aliases)],"field_refs":scene_refs,
        "focus":scene_focus,"selector_contexts":scene_selectors,
        "runtime_verified":False,"limits":"Requested scene directory selection is not proof of active scene, identity, or control state. Local root tracking is not full CFG. No game calls or writes."}
    (out/"arrival_current_field_candidates.json").write_text(json.dumps(scene_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CURRENT_FIELD",json.dumps({"root":hex(scene_root),"aliases":len(scene_aliases),
        "refs":len(scene_refs),"selector_contexts":len(scene_selectors),"focus":len(scene_focus)}))
    # Original byte control and bounded character/demo evidence windows.
    actor_control=bytes.fromhex("683a40f9e80000b4098142b93f210571")
    if matched(0x2219134,len(actor_control))!=actor_control:
        raise ValueError("player behavior consumer control mismatch")
    actor_specs=(("player_behavior_registry",0x2287054,0x808c),
                 ("player_state_consumer",0x221910c,0x100),
                 ("player_actor_registration",0x2229eb0,0x220),
                 ("player_actor_mgr_registration",0x22599d0,0x220),
                 ("demo_mgr_actor_registration",0x97a5a0,0xc0),
                 ("demo_mgr_actor_factory",0x97a280,0x80),
                 ("demo_related_owner_publish",0x97130c,0xe4),
                 ("demo_related_owner_destroy",0x9711c4,0x100),
                 ("demo_related_player_type_consumer",0x974b78,0x500),
                 ("demo_related_reset_a",0x1cacb50,0x90),
                 ("demo_related_reset_b",0x1cab520,0x90),
                 ("wait_callback_slot2",0x228fa18,0x9c),
                 ("move_callback_slot2",0x2290770,0x9c),
                 ("demo_wait_callback_slot2",0x2291854,0x78))
    actor_reg_calls=[]
    for i in ins(0x2287054,0x808c):
        w=int.from_bytes(i.bytes,"little")
        if branch_target(w,i.address)==0x3dbaf40:
            actor_reg_calls.append({"site":row(i),"context":window(i.address-0x20,0x24)})
    demo_alias=ptr(0x4ab6270)
    actor_report={"schema":"acnh303-arrival-player-control-v1","control_verified":True,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in actor_specs],
        "registry_direct_name_call_candidates":actor_reg_calls,
        "demo_owner_got_rva":"0x4ab6270","demo_owner_alias_rva":hex(demo_alias) if demo_alias is not None else None,
        "demo_owner_alias_expected_match":demo_alias==0x4ca4ab8,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded original instruction windows; direct name calls are not complete state or receiver binding. Actor manager resolution and input permission are unverified."}
    (out/"arrival_player_control.json").write_text(json.dumps(actor_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_CONTROL",json.dumps({"control_verified":True,"registry_direct_name_call_candidates":len(actor_reg_calls),
        "demo_owner_alias_expected_match":demo_alias==0x4ca4ab8,"windows":len(actor_specs)}))
    # Player state update gates, movement consumers, and handle registry.
    control_sites=((0x228fa18,"e8f982520868683888040037"),(0x228fa70,"246dff97"),
                   (0x2290770,"e8f982520868683888040037"),(0x22907c8,"a4200294"),
                   (0x2291854,"e8f982520868683868030037"),
                   (0x228fa4c,"0019407a"),(0x22907a4,"0019407a"),(0x2291878,"0019407a"))
    for a,h in control_sites:
        if matched(a,len(bytes.fromhex(h)))!=bytes.fromhex(h):
            raise ValueError("actor callback byte drift "+hex(a))
    if len(actor_reg_calls)!=329:raise ValueError("actor registration count drift")
    player_handle_gots=[]
    for n,a in (("actor_registry",0x4ab27c0),("player_handle_owner",0x4ab4718),
                ("player_index_context",0x4ab39b0),("default_player_index",0x4ab32e0),
                ("session",0x4ab27d0),("fallback_player_index",0x4ab5038)):
        dest=ptr(a)
        player_handle_gots.append({"name":n,"got_rva":hex(a),"target_rva":hex(dest) if dest is not None else None})
    control_focus=[]
    for n,a,s in (("wait_business",0x226af00,0x800),("move_business",0x2318a58,0x500),
                  ("turn_to_move_candidate",0x231a6f4,0x400),("transition",0x3dbb160,0x100),
                  ("player_handle_consumer",0x245af6c,0x400),("local_player_handle_consumer",0x2224acc,0x200),
                  ("handle_resolver_a",0x61cb58,0x180),("handle_resolver_b",0x61c8d0,0x180),
                  ("actor_registry_insert",0x663500,0x140),("actor_descriptor_register",0x6621e0,0x250),
                  ("actor_manager_factory_candidate",0x2255090,0x100),("player_factory_candidate",0x220cc20,0x100),
                  ("wait_animation_predicate",0x221fa2c,0x100)):
        edges=[]
        rows=ins(a,s)
        for i in rows:
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None and i.mnemonic in ("b","bl"):
                edges.append({**row(i),"target_rva":hex(t)})
        control_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"direct_edges":edges})
    control_v2={"schema":"acnh303-player-update-handle-v2","verified_callback_sites":len(control_sites),
        "registry_call_count":len(actor_reg_calls),"got_aliases":player_handle_gots,"focus":control_focus,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Callback gates also apply to DemoWait; update eligibility is not input permission. Bounded static windows, not full CFG. Handle candidate requires type, identity, lifecycle and coherent runtime snapshot validation."}
    (out/"arrival_player_update_handle.json").write_text(json.dumps(control_v2,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_UPDATE_HANDLE",json.dumps({"verified_callback_sites":len(control_sites),"registry_call_count":len(actor_reg_calls),
        "got_aliases":player_handle_gots,"windows":len(control_focus),"runtime_verified":False}))
    # Lifecycle and handle provenance, with explicit source/consumer separation.
    handle_roots={"actor_registry":(0x4ab27c0,0x4b93e08),
                  "player_handle_owner":(0x4ab4718,0x53f5738),
                  "index_context":(0x4ab39b0,0x4bd19d8),
                  "default_index":(0x4ab32e0,0x538e140),
                  "session":(0x4ab27d0,0x527d558),
                  "fallback_index":(0x4ab5038,0x538e168)}
    for name,(got,target) in handle_roots.items():
        if ptr(got)!=target:raise ValueError("handle root alias drift "+name)
    fallback_handle=ptr(0x4ab3238)
    lifecycle_specs=(
        ("actor_mgr_publish",0x63fdac,0xd8),("actor_mgr_destroy",0x63fc64,0x148),
        ("actor_mgr_init",0x63fe84,0x460),("actor_create_and_handle",0x6402e0,0x3e0),
        ("registry_insert_and_generation",0x663500,0x200),
        ("player_owner_publish",0x2414944,0xe0),("player_owner_destroy",0x24147fc,0x148),
        ("player_owner_init",0x2414a24,0x800),
        ("player_handle_create_publish",0x22564c0,0x900),
        ("player_handle_reset_a",0x24176f0,0x100),("player_handle_reset_b",0x2417c80,0x100),
        ("player_handle_getter",0x242cb54,0x100),("index_reverse_lookup",0x242fe74,0x280),
        ("explicit_player_actor_consumer",0x24581e0,0x300),
        ("reset_consumer_a",0x721780,0x500),("reset_consumer_b",0x724be0,0x500))
    lifecycle=[]
    for n,a,s in lifecycle_specs:
        rows=ins(a,s)
        edges=[]
        for i in rows:
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None and i.mnemonic in ("b","bl"):
                edges.append({**row(i),"target_rva":hex(t)})
        lifecycle.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"direct_edges":edges})
    by_name={x["name"]:x for x in lifecycle}
    expected_edges=(("actor_mgr_publish",0x63fe84),("player_owner_publish",0x2414a24),
                    ("actor_create_and_handle",0x663500),("player_handle_create_publish",0x6402e0))
    for n,target in expected_edges:
        if not any(int(e["target_rva"],16)==target for e in by_name[n]["direct_edges"]):
            raise ValueError("handle lifecycle edge missing "+n)
    lifecycle_report={"schema":"acnh303-player-handle-lifecycle-v1",
        "roots":[{"name":n,"got_rva":hex(g),"target_rva":hex(t)} for n,(g,t) in handle_roots.items()],
        "fallback_handle_got_rva":"0x4ab3238","fallback_handle_target_rva":hex(fallback_handle) if fallback_handle is not None else None,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in expected_edges],
        "focus":lifecycle,"runtime_verified":False,"production_eligible":False,
        "limits":"Exact GOT aliases and direct call edges; bounded instruction windows do not prove all writers or runtime lifetimes. External readers must reject stale handles, invalid index, null and incoherent snapshots. No game calls or writes."}
    (out/"arrival_player_handle_lifecycle.json").write_text(json.dumps(lifecycle_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_HANDLE_LIFECYCLE",json.dumps({"roots":len(handle_roots),"edges":len(expected_edges),
        "windows":len(lifecycle),"fallback_handle_target_rva":lifecycle_report["fallback_handle_target_rva"],"runtime_verified":False}))
    # Actor lifecycle activation and removal: bounded original instruction evidence.
    activation_specs=(
        ("actor_mgr_load_workers",0x640afc,0x588),("registry_container_init",0x6633b0,0x150),
        ("actor_base_constructor",0x5f94c0,0x300),("actor_component_init",0x5f98d0,0x6f0),
        ("actor_mgr_activation_and_delete",0x641460,0xc00),("actor_unregister_request",0x5fb3d0,0x220),
        ("actor_deactivate",0x5faf20,0x220),("actor_transition_request",0x5fb5f0,0x180),
        ("component_update_registration",0x5fa6b0,0x370),("actor_update_dispatch",0x5faa20,0x140),
        ("actor_calculation_worker",0x6410b0,0x3b0),("actor_load_thread_name_consumer",0x2601110,0x170),
        ("load_callback_a",0x640788,0x28),("load_callback_b",0x6407b0,0x1dc),
        ("load_callback_c",0x64098c,0x20),("load_callback_d",0x6409ac,0x150),
        ("load_callback_e",0x64109c,0x14))
    activation=[]
    for n,a,s in activation_specs:
        rows=ins(a,s)
        edges=[]
        for i in rows:
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None and i.mnemonic in ("b","bl"):
                edges.append({**row(i),"target_rva":hex(t)})
        activation.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"direct_edges":edges})
    activation_by_name={x["name"]:x for x in activation}
    activation_edges=(("actor_mgr_load_workers",0x6633b0),
                      ("actor_mgr_activation_and_delete",0x5fb3d0),
                      ("actor_mgr_activation_and_delete",0x5fa6b0))
    for n,t in activation_edges:
        if not any(int(e["target_rva"],16)==t for e in activation_by_name[n]["direct_edges"]):
            raise ValueError("actor activation edge missing "+n)
    activation_report={"schema":"acnh303-actor-activation-v1","focus":activation,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in activation_edges],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded direct edges and disassembly only. C evidence links bit4 to activation and bit1 to deletion; these are not universal input permission or scene readiness. Worker names are not proof of two serial loading stages."}
    (out/"arrival_actor_activation.json").write_text(json.dumps(activation_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ACTOR_ACTIVATION",json.dumps({"windows":len(activation),"edges":len(activation_edges),"runtime_verified":False}))
    # Authenticated query address points and their bounded execution windows.
    query_specs=(("SystemCheckNowStage",0x48705c0,0xefcfe0,0x142c),
                 ("PlayerCheckAI",0x486cd70,0xea1450,0x1d0),
                 ("StructureIsExistBridgeSlopeCurrentField",0x4870578,0xefcbe4,0x84))
    query_methods=[]
    for label,table,entry,size in query_specs:
        if ptr(table+0x30)!=entry:raise ValueError("query slot drift "+label)
        method_rows=ins(entry,size)
        edges=[]
        for i in method_rows:
            dest=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if dest is not None and i.mnemonic in ("b","bl"):
                edges.append({**row(i),"target_rva":hex(dest),"target_window":window(dest,0x80) if i.mnemonic=="bl" else []})
        query_methods.append({"name":label,"address_point_rva":hex(table),"method_rva":hex(entry),
                              "window":list(map(row,method_rows)),"direct_edges":edges})
    query_enums=[]
    for label,base,count in (("stage",0x48708c8,40),("player_ai",0x486cee0,11)):
        entries=[]
        for k in range(count):
            slot=base+8*k
            b=matched(slot,8)
            target=ptr(slot)
            literal=None
            if target is not None:
                buf=bytearray()
                for j in range(128):
                    ch=matched(target+j,1)
                    if ch is None:break
                    if ch==bytes(1):
                        if all(32<=x<127 for x in buf):literal=buf.decode("ascii")
                        break
                    buf.extend(ch)
            entries.append({"index":k,"slot_rva":hex(slot),"raw":b.hex() if b else None,
                "target_rva":hex(target) if target is not None else None,"literal":literal})
        query_enums.append({"name":label,"base_rva":hex(base),"count":count,"entries":entries})
    bridge_raw=matched(0x406a470,4)
    if bridge_raw is None:raise ValueError("bridge query table missing")
    bridge_cases=[{"index":k,"target_rva":hex(0xefcc10+4*b),"window":window(0xefcc10+4*b,0x20)}
                  for k,b in enumerate(bridge_raw)]
    query_report={"schema":"acnh303-field-query-methods-v1","methods":query_methods,
        "enum_tables":query_enums,"bridge_jump_raw":bridge_raw.hex(),"bridge_cases":bridge_cases,
        "bridge_helpers":[{"rva":hex(a),"window":window(a,0x600)} for a in (0x2a61020,0x2a61630)],
        "runtime_verified":False,"limits":"Bounded windows may include neighboring functions. String parameter index is not necessarily runtime state. No game calls or writes."}
    (out/"arrival_field_query_methods.json").write_text(json.dumps(query_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_QUERY_METHODS",json.dumps({"methods":len(query_methods),
        "enums":[{"name":t["name"],"count":t["count"],"resolved":sum(x["literal"] is not None for x in t["entries"])} for t in query_enums],
        "bridge_jump_raw":bridge_raw.hex()}))
    # Authenticate exact query vptr writes and their execution slots.
    query_specs=(("SystemCheckNowStage",0x105249c,0x1052560,0x48705c0,0xefcfe0,0x500),
        ("StructureIsExistBridgeSlopeCurrentField",0x1077b70,0x1077c30,0x4870578,0xefcbe4,0x84),
        ("PlayerCheckAI",0x1057a9c,0x1057b60,0x486cd70,0xea1450,0x160))
    verified_queries=[]
    for name,ctor,store,ap,method,size in query_specs:
        if matched(store,4)!=bytes.fromhex("080000f9"):raise ValueError("query vptr store drift "+name)
        formed=None
        for i in ins(store-12,12):
            w=int.from_bytes(i.bytes,"little");page=adrp_target(w,i.address);ad=add_imm(w)
            if page is not None and w&31==8:formed=page
            elif ad and ad["rd"]==8 and ad["rn"]==8 and formed is not None:formed+=ad["imm"]
        if formed!=ap or ptr(ap+0x30)!=method:raise ValueError("query method drift "+name)
        verified_queries.append({"name":name,"ctor_rva":hex(ctor),"store_rva":hex(store),
          "vptr_rva":hex(ap),"method_rva":hex(method),"window":window(method,size)})
    # Stage and AI descriptor enum tables: actual relocation-backed entries only.
    def read_ascii(a):
        b=bytearray()
        for k in range(128):
            x=matched(a+k,1)
            if x is None:return None
            if x==bytes(1):return b.decode("ascii",errors="replace")
            b.extend(x)
        return None
    descriptor_tables=[]
    for name,base,count in (("stage",0x48705f8+0x2d0,40),("player_ai",0x486cda8+0x138,11)):
        entries=[]
        for i in range(count):
            a=base+i*8;t=ptr(a)
            entries.append({"index":i,"slot_rva":hex(a),"target_rva":hex(t) if t is not None else None,
                            "name":read_ascii(t) if t is not None else None})
        descriptor_tables.append({"name":name,"entries":entries})
    # CurrentField helper paths and FieldSystem singleton lifecycle.
    field_specs=(("field_allocate",0x12628b8,0xdc),("field_init",0x1262994,0x700),
        ("bridge_helper",0x2a61020,0x220),("slope_helper",0x2a61630,0x100),
        ("field_geometry_consumer",0x1218f40,0x300),("field_consumer",0x1267c60,0x180))
    field_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in field_specs]
    # Collect scalar loads/stores to CurrentField slot and candidate publication
    # sites.  Offset matches alone are not receiver proof.
    field_root=0x509d040
    field_aliases={q:rr.get("addend") for q,rr in rel.items() if rr.get("addend")==field_root and ptr(q)==field_root}
    field_access=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4
        if w&0xffc00000 not in (0xf9400000,0xf9000000):continue
        if ((w>>10)&0xfff)*8!=0x1f8:continue
        field_access.append({"site_rva":hex(a),"kind":"load" if w&0xffc00000==0xf9400000 else "store",
            "base":(w>>5)&31,"reg":w&31,"context":window(a-0x18,0x28) if 0x1200000<=a<0x1300000 else []})
    result={"schema":"acnh303-current-field-methods-v1","queries":verified_queries,
       "descriptor_tables":descriptor_tables,"field_root_rva":hex(field_root),
       "field_root_aliases":[{"slot_rva":hex(q),"relocation":rel[q]} for q in sorted(field_aliases)],
       "field_windows":field_windows,"slot_access_candidates":field_access,"runtime_verified":False,
       "limits":"Bounded method windows; slot accesses are not receiver-proven. Stage and field presence do not establish unique island ownership. No calls or memory writes."}
    (out/"arrival_current_field_methods.json").write_text(json.dumps(result,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CURRENT_FIELD_METHODS",json.dumps({"queries":len(verified_queries),
         "stage_names":[x["name"] for x in descriptor_tables[0]["entries"]],
         "ai_names":[x["name"] for x in descriptor_tables[1]["entries"]],
         "field_aliases":len(field_aliases),"field_access_candidates":len(field_access)}))
    # Exact dispatch bytes and bounded helper windows; all lookups remain static.
    dispatch_specs=(("stage",0x406a474,40,2,0xefd104,0xefcfe0,0xefe40c),
                    ("player_ai",0x406a2f4,11,1,0xea158c,0xea1450,0xea1620))
    exact_dispatch=[]
    for label,table,count,width,base,lo,hi in dispatch_specs:
        data=matched(table,count*width)
        if data is None:raise ValueError("query dispatch table missing "+label)
        entries=[]
        for j in range(count):
            delta=int.from_bytes(data[j*width:(j+1)*width],"little")
            target=base+4*delta
            if not lo<=target<hi:raise ValueError("query dispatch target outside method "+label)
            entries.append({"index":j,"delta":delta,"target_rva":hex(target),"window":window(target,min(0x70,hi-target))})
        exact_dispatch.append({"name":label,"table_rva":hex(table),"raw":data.hex(),"entries":entries})
    helper_specs=(("ai_actor_lookup",0x24581e0,0x1d0),
                  ("bridge_enum",0x2a61020,0xf4),("slope_enum",0x2a61630,0xf4),
                  ("structure_record_reader",0x1260490,0x250))
    dispatch_report={"schema":"acnh303-query-dispatch-v1","tables":exact_dispatch,
        "helpers":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in helper_specs],
        "actor_manager_got_rva":"0x4ab27c0","actor_manager_root_rva":hex(ptr(0x4ab27c0)) if ptr(0x4ab27c0) is not None else None,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Query parameter indices are not live state enums. Target windows may overlap. No game invocation, writes or runtime inference."}
    (out/"arrival_query_dispatch.json").write_text(json.dumps(dispatch_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_QUERY_DISPATCH",json.dumps({"tables":[{"name":t["name"],"count":len(t["entries"]),"raw":t["raw"]} for t in exact_dispatch],
        "actor_manager_root_rva":dispatch_report["actor_manager_root_rva"]}))
    # Field/SaveBackend co-consumers: prove local references without assigning
    # the loaded island identity to a save backend just from co-occurrence.
    field_root_rva=0x509d040
    save_root_rva=0x5474040
    if ptr(0x4ab27a8)!=field_root_rva or ptr(0x4ab46b0)!=save_root_rva:
        raise ValueError("field/save root alias drift")
    field_backend_specs=(
        ("field_save_sync",0x1267790,0x4d0),("field_save_aux",0x1267c60,0x180),
        ("field_save_selector",0x1227524,0x310),("field_data_consumer",0x12668a0,0x900),
        ("field_grid_check",0x1218220,0x130),("field_grid_height",0x1217db0,0x130),
        ("player_ai_helper",0x24581e0,0x200))
    field_backend_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in field_backend_specs]
    # Linear intra-block provenance from ADR/ADRP of direct roots or GOT slots.
    # Conservative: stop at control-flow edges/calls; never promote offset-only hits.
    root_addrs={field_root_rva:"field",save_root_rva:"save"}
    root_aliases={q:root_addrs[rr["addend"]] for q,rr in rel.items()
                  if rr.get("addend") in root_addrs and ptr(q)==rr["addend"]}
    pages={a&~4095 for a in set(root_addrs)|set(root_aliases)}
    rooted={}
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+k*4;a=adr_target(w,pc);page=adrp_target(w,pc)
        if page not in pages and a not in root_addrs and a not in root_aliases:continue
        regs={w&31:("addr",a if a is not None else page)}
        for i in ins(pc+4,0xa0):
            fw=int.from_bytes(i.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw);new={}
            if ad and ad["rn"] in regs:
                kind,v=regs[ad["rn"]]
                if kind=="addr":new[ad["rd"]]=("addr",v+ad["imm"])
            if ld and ld["rn"] in regs and fw&0xffc00000==0xf9400000:
                kind,v=regs[ld["rn"]];off=ld["imm"]
                if kind=="addr":
                    addr=v+off
                    if addr in root_aliases:new[ld["rt"]]=("addr",ptr(addr))
                    elif addr in root_addrs:new[ld["rt"]]=("owner",root_addrs[addr])
                elif kind=="owner" and v=="field" and off==0x1f8:
                    new[ld["rt"]]=("field","current_candidate")
                    rooted[(i.address,"load") ]={"rva":hex(i.address),"origin_rva":hex(pc),"kind":"load","context":window(i.address-0x18,0x40)}
            if fw&0xffc00000==0xf9000000 and ((fw>>10)&0xfff)*8==0x1f8:
                rn=(fw>>5)&31;rt=fw&31
                if regs.get(rn)==("owner","field"):
                    rooted[(i.address,"store")]={"rva":hex(i.address),"origin_rva":hex(pc),"kind":"store","zero_register":rt==31,
                        "context":window(i.address-0x20,0x58)}
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if d is not None and s in regs:new[d]=regs[s]
            if i.mnemonic in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):break
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:break
            regs.update(new)
            if not regs:break
    field_backend_report={"schema":"acnh303-field-backend-association-v1",
        "field_root_rva":hex(field_root_rva),"save_root_rva":hex(save_root_rva),
        "focus":field_backend_windows,"rooted_current_slot_accesses":list(rooted.values()),
        "runtime_verified":False,"production_eligible":False,
        "limits":"Linear provenance stops at branch/call and misses receiver arguments, indexed and pair stores, and guarded CFG paths; no exhaustive writer claim. Co-consumption is not island identity ownership."}
    (out/"arrival_field_backend_association.json").write_text(json.dumps(field_backend_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_BACKEND_ASSOCIATION",json.dumps({"windows":len(field_backend_windows),
        "rooted_loads":sum(x["kind"]=="load" for x in rooted.values()),
        "rooted_stores":sum(x["kind"]=="store" for x in rooted.values())}))
    # V2: follow bounded conditional branches and symbolic owner+offset
    # address formation. A path is a candidate, not proven feasible.
    field_path_root=0x509d040;got=0x4ab27a8;seeds={0x1218224}
    for rec in scene_refs:
        for item in rec["context"]:
            pc=int(item["rva"],16);w=int.from_bytes(bytes.fromhex(item["bytes"]),"little")
            if adrp_target(w,pc) in {field_path_root&~4095,got&~4095} or adr_target(w,pc) in {field_path_root,got}:seeds.add(pc)
    from functools import lru_cache
    @lru_cache(maxsize=65536)
    def one_ins(pc):
        a=ins(pc,4);return a[0] if a else None
    found={};truncated=0
    for seed in sorted(seeds):
        stack=[(seed,{},0)];seen=set();budget=0
        while stack and budget<256:
            pc,regs,depth=stack.pop()
            if not(start<=pc<end and abs(pc-seed)<=0x300 and depth<96):continue
            sig=(pc,tuple(sorted(regs.items())))
            if sig in seen:continue
            seen.add(sig);budget+=1;i=one_ins(pc)
            if i is None:continue
            w=int.from_bytes(i.bytes,"little");rd=w&31;new={}
            a=adr_target(w,pc);page=adrp_target(w,pc);ad=add_imm(w)
            if a is not None:new[rd]=("address",a)
            elif page is not None:new[rd]=("address",page)
            elif ad and ad["rn"] in regs:
                kind,v=regs[ad["rn"]];new[ad["rd"]]=(kind,v+ad["imm"])
            op=w&0xffc00000
            if op in (0xf9400000,0xf9000000):
                rn=(w>>5)&31;off=((w>>10)&0xfff)*8
                if rn in regs:
                    kind,v=regs[rn];loc=v+off
                    if op==0xf9400000 and kind=="address":
                        if loc==got:new[rd]=("address",field_path_root)
                        elif loc==field_path_root:new[rd]=("owner",0)
                    if kind=="owner" and loc==0x1f8:
                        access="load" if op==0xf9400000 else "store"
                        key=(pc,access)
                        found.setdefault(key,{"rva":hex(pc),"kind":access,"seed_rva":hex(seed),
                            "base_offset":hex(v),"instruction_offset":hex(off),
                            "zero_store":access=="store" and rd==31,"context":window(pc-0x20,0x50)})
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if d is not None and s in regs:new[d]=regs[s]
            if i.mnemonic in ("ret","br","blr","bl"):continue
            after=dict(regs)
            try:
                for rr in i.regs_access()[1]:after.pop(idx(i,rr),None)
            except Exception:continue
            after.update(new)
            after.pop(31,None)
            cond=i.mnemonic.startswith("b.") or i.mnemonic in ("cbz","cbnz","tbz","tbnz")
            if cond or i.mnemonic=="b":
                try:target=int(i.op_str.rsplit("#",1)[-1],0)
                except ValueError:continue
                stack.append((target,after,depth+1))
                if cond:stack.append((pc+4,after,depth+1))
            elif after or pc==seed:stack.append((pc+4,after,depth+1))
        if stack:truncated+=1
    if (0x1218260,"load") not in found:raise ValueError("known CurrentField ADD+LDR positive control absent")
    cfg_report={"schema":"acnh303-field-slot-bounded-path-v2","positive_control_rva":"0x1218260",
        "positive_control_pass":True,"seeds":len(seeds),"budget_truncated_seeds":truncated,
        "candidate_accesses":list(found.values()),"runtime_verified":False,"production_eligible":False,
        "limits":"Bounded local path exploration without condition evaluation or cross-call propagation. Direct scalar accesses only; possible infeasible paths and missing writers. No game calls or writes."}
    (out/"arrival_field_slot_paths.json").write_text(json.dumps(cfg_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_SLOT_PATHS",json.dumps({"positive_control":True,"seeds":len(seeds),
        "loads":sum(x["kind"]=="load" for x in found.values()),"stores":sum(x["kind"]=="store" for x in found.values()),
        "budget_truncated":truncated}))
    # Decode the actual state registration arguments and local callback
    # descriptor stores in the authenticated straight-line registry.
    behavior_records=[]
    behavior_regs={}
    behavior_constants={}
    behavior_callbacks={}
    behavior_name=None
    behavior_segment=[]
    terminal_callbacks={};terminal_window=[]
    for i in ins(0x2287054,0x808c):
        w=int.from_bytes(i.bytes,"little")
        if branch_target(w,i.address)==0x3dbaf40:
            state=behavior_constants.get(1)
            if state is None or behavior_name is None:
                raise ValueError("unresolved behavior registration "+hex(i.address))
            literal=read_ascii(behavior_name)
            if not literal or not all(32<=ord(ch)<127 for ch in literal):
                raise ValueError("invalid behavior literal "+hex(i.address))
            behavior_records.append({"index":state,"name":literal,"name_rva":hex(behavior_name),
                "registration_rva":hex(i.address),"callback_store_candidates":dict(behavior_callbacks),
                "window":behavior_segment+[row(i)]})
            # AAPCS64 callee-saved register constants survive direct calls.
            behavior_regs={k:v for k,v in behavior_regs.items() if 19<=k<=28}
            behavior_constants={k:v for k,v in behavior_constants.items() if 19<=k<=28}
            behavior_callbacks={};behavior_name=None;behavior_segment=[]
            continue
        behavior_segment.append(row(i))
        if i.mnemonic in ("ret","br"):break
        if i.mnemonic in ("b","bl","blr","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):
            behavior_regs={};behavior_constants={};behavior_callbacks={};behavior_name=None
            continue
        rd=w&31;new_addr={};new_const={}
        a=adr_target(w,i.address);p=adrp_target(w,i.address);ad=add_imm(w)
        if a is not None:new_addr[rd]=a
        elif p is not None:new_addr[rd]=p
        elif ad and ad["rn"] in behavior_regs:new_addr[ad["rd"]]=behavior_regs[ad["rn"]]+ad["imm"]
        if i.mnemonic=="mov" and len(i.operands)==2 and i.operands[0].type==ARM64_OP_REG:
            dest=idx(i,i.operands[0].reg)
            if dest is not None:
                if i.operands[1].type==2:new_const[dest]=i.operands[1].imm
                elif i.operands[1].type==ARM64_OP_REG:
                    source=idx(i,i.operands[1].reg)
                    if i.reg_name(i.operands[1].reg) in ("wzr","xzr"):new_const[dest]=0
                    elif source in behavior_constants:new_const[dest]=behavior_constants[source]
                    if source in behavior_regs:new_addr[dest]=behavior_regs[source]
        if i.mnemonic=="stp" and len(i.operands)==3 and i.operands[0].type==ARM64_OP_REG and i.operands[1].type==ARM64_OP_REG:
            first=idx(i,i.operands[0].reg);second=idx(i,i.operands[1].reg)
            if i.op_str.startswith("x22, ") and i.op_str.endswith(", [sp]") and second in behavior_regs:
                behavior_name=behavior_regs[second]
            for off in (0x10,0x20,0x30):
                if i.op_str.endswith(f", xzr, [x8, #{hex(off)}]") and first in behavior_regs:
                    target=behavior_regs[first]
                    if start<=target<end and target%4==0:
                        behavior_callbacks[hex(off)]={"target_rva":hex(target),"store_rva":hex(i.address)}
        try:
            for rr in i.regs_access()[1]:
                dest=idx(i,rr)
                behavior_regs.pop(dest,None);behavior_constants.pop(dest,None)
        except Exception:
            behavior_regs={};behavior_constants={}
        behavior_regs.update(new_addr);behavior_constants.update(new_const)
        if len(behavior_records)==329 and len(behavior_callbacks)==3 and not terminal_callbacks:
            terminal_callbacks=dict(behavior_callbacks);terminal_window=list(behavior_segment)
    if sorted(r["index"] for r in behavior_records)!=list(range(329)):
        raise ValueError("behavior state registration coverage drift")
    # Each registration call is followed by that state's three descriptor stores.
    # Normalize the pre-registration capture exactly once, preserving raw evidence.
    if behavior_records[0]["callback_store_candidates"]:
        raise ValueError("unexpected descriptors before first registration")
    if len(terminal_callbacks)!=3:raise ValueError("terminal state descriptors absent")
    raw_descriptors=[dict(rec["callback_store_candidates"]) for rec in behavior_records]
    for k,rec in enumerate(behavior_records):
        following=behavior_records[k+1] if k+1<len(behavior_records) else None
        rec["pre_registration_callback_candidates"]=raw_descriptors[k]
        rec["callback_store_candidates"]=raw_descriptors[k+1] if following else dict(terminal_callbacks)
        rec["descriptor_window"]=list(following["window"][:-1] if following else terminal_window)
        if len(rec["callback_store_candidates"])!=3:raise ValueError("descriptor coverage drift "+str(k))
        for desc in rec["callback_store_candidates"].values():
            if int(desc["store_rva"],16)<=int(rec["registration_rva"],16):
                raise ValueError("descriptor precedes own registration")
    # Validate both C-derived references against the SAME normalized raw records.
    import csv
    with (root/"docs/Native-Pointer-Research-3.0.3/player_behavior_states_303.csv").open(encoding="utf-8",newline="") as f:
        reference=list(csv.DictReader(f))
    registry_path=root/"docs/Native-Pointer-Research-3.0.3/PlayerBehaviorStates.json"
    expected=json.loads(registry_path.read_text("utf-8"))
    if len(reference)!=329 or len(expected["states"])!=329:raise ValueError("behavior reference row count")
    for rec,ref,jref in zip(behavior_records,reference,expected["states"]):
        if rec["index"]!=int(ref["id"]) or rec["name"]!="State::"+ref["name"] or rec["index"]!=jref["id"] or rec["name"]!=jref["name"]:
            raise ValueError("behavior reference identity drift")
        actual={slot:int(x["target_rva"],16) for slot,x in rec["callback_store_candidates"].items()}
        wanted={x["slot"]:int(x["main_rva"],16) for x in jref["callbacks"]}
        csv_wanted={slot:int(ref[col],16)-BASE for slot,col in (("0x10","slot1_va"),("0x20","slot2_va"),("0x30","slot3_va"))}
        if actual!=wanted or actual!=csv_wanted:raise ValueError("callback cross-check mismatch "+rec["name"]+" "+str(actual)+" "+str(wanted)+" "+str(csv_wanted))
    print("ARRIVAL_BEHAVIOR_CROSSCHECK",json.dumps({"states":len(reference),"callback_slots":3*len(reference),"binding":"post_registration","references":["csv","json"]}))
    behavior_report={"schema":"acnh303-player-behavior-registry-v2","records":behavior_records,
        "runtime_verified":False,"production_eligible":False,
        "limits":"State registration arguments and nearby descriptor stores are static evidence; exact receiver/callback role and input permission are not inferred."}
    (out/"arrival_player_behavior_registry.json").write_text(json.dumps(behavior_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_BEHAVIOR_REGISTRY",json.dumps({"records":len(behavior_records),
        "unique_names":len({r["name"] for r in behavior_records}),
        "three_callback_candidates":sum(len(r["callback_store_candidates"])==3 for r in behavior_records),
        "selected":[{"index":r["index"],"name":r["name"],"callback_store_candidates":r["callback_store_candidates"]} for r in behavior_records if r["name"] in ("State::cWait","State::cMove","State::cDemoWait","State::cWaitAfterWarp","State::cTurn","State::cDemoMove")]}))
    # Validate labels against registration records, not inferred callback shapes.
    role_specs=((0,"cHide",0x228f188),(2,"cWaitNoController",0x228f5b4),
        (5,"cWait",0x228fa18),(6,"cWaitAfterWarp",0x228fc4c),
        (12,"cMove",0x2290770),(13,"cTurn",0x2290928),
        (14,"cRemoteMove",0x2290ad0),(21,"cDemoWait",0x2291854),
        (22,"cDemoMove",0x22919cc),(23,"cDemoTurn",0x2291bdc),
        (25,"cMenuWait",0x2291f38))
    by_behavior_index={r["index"]:r for r in behavior_records}
    role_windows=[]
    for state_id,label,update in role_specs:
        rec=by_behavior_index[state_id]
        if rec["name"]!="State::"+label:raise ValueError("behavior name drift "+label)
        observed=rec["callback_store_candidates"].get("0x20",{}).get("target_rva")
        if observed!=(hex(update) if update is not None else None):
            raise ValueError("behavior callback drift "+label)
        methods=[]
        for slot,descriptor in sorted(rec["callback_store_candidates"].items()):
            entry=int(descriptor["target_rva"],16)
            rows=ins(entry,0x140)
            methods.append({"slot":slot,"entry_rva":hex(entry),"window":list(map(row,rows)),
                "direct_edges":[{**row(i),"target_rva":hex(branch_target(int.from_bytes(i.bytes,"little"),i.address))}
                    for i in rows if i.mnemonic in ("b","bl") and branch_target(int.from_bytes(i.bytes,"little"),i.address) is not None]})
        role_windows.append({"state_id":state_id,"name":rec["name"],"methods":methods,
                             "registration_rva":rec["registration_rva"]})
    if len(by_behavior_index[0]["callback_store_candidates"])!=3:
        raise ValueError("cHide descriptor coverage drift")
    behavior_role_report={"schema":"acnh303-behavior-role-audit-v2","records":role_windows,
        "registration_helper":window(0x3dbaf40,0x120),
        "runtime_verified":False,"production_eligible":False,
        "limits":"Names and slots are registry-proven; bounded windows not complete CFG. State name alone does not imply input permission or travel. Post-registration descriptor ownership cross-checked against all 329 C records."}
    (out/"arrival_behavior_role_audit.json").write_text(json.dumps(behavior_role_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_BEHAVIOR_ROLE_AUDIT",json.dumps({"names":len(role_windows),
        "descriptor_windows":sum(len(x["methods"]) for x in role_windows),
        "cHide_explicit_descriptor_count":len(by_behavior_index[0]["callback_store_candidates"])}))
    # Input cache producer search (bounded PlayerActor code region; candidate only).
    input_fields={"button_word_a":0xec8,"button_word_b":0xed0,"stick_x":0xeec,"stick_y":0xef0,
                  "input_source_selector":0x12f8,"additional_input_gate":0x17ac}
    input_sites=[]
    input_lo=max(start,0x2200000);input_hi=min(end,0x2400000)
    def store_span(w):
        if w&0x3b000000==0x39000000:
            opc=(w>>22)&3;vec=(w>>26)&1
            if opc==0 or (vec and opc==2):
                width=16 if vec and opc==2 else 1<<((w>>30)&3)
                return ((w>>10)&0xfff)*width,width
        if w&0x3b200c00==0x38000000:
            opc=(w>>22)&3;vec=(w>>26)&1
            if opc==0 or (vec and opc==2):
                disp=(w>>12)&0x1ff
                return (disp-512 if disp&256 else disp),16 if vec and opc==2 else 1<<((w>>30)&3)
        if w&0x3b400000==0x29000000:
            opc=(w>>30)&3;vec=(w>>26)&1
            if opc<3:
                width=(4<<opc) if vec else (8 if opc==2 else 4)
                disp=(w>>15)&0x7f
                return (disp-128 if disp&64 else disp)*width,width*2
        return None
    def record_input(pc,w,base_offset,kind,seed=None):
        span=store_span(w)
        if span is None:return
        disp,width=span;lo=base_offset+disp
        fields=[n for n,v in input_fields.items() if lo<=v<lo+width]
        if not fields:return
        input_sites.append({"rva":hex(pc),"kind":kind,"seed_rva":hex(seed) if seed is not None else None,
            "fields":fields,"effective_offset":hex(lo),"width":width,"opcode":struct.pack("<I",w).hex(),
            "context":window(pc-0x14,0x30),"owner_verified":False})
    for k,(w,) in enumerate(struct.iter_unpack("<I",code[input_lo-start:input_hi-start])):
        pc=input_lo+k*4
        record_input(pc,w,0,"direct")
        ad=add_imm(w)
        if not ad or not 0xc00<=ad["imm"]<=0x1800 or ad["rd"]==31:continue
        # Only straight-line derived-base candidates; stop on branch or register clobber.
        for j in ins(pc+4,0x40):
            if j.mnemonic in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or j.mnemonic.startswith("b."):break
            jw=int.from_bytes(j.bytes,"little")
            if ((jw>>5)&31)==ad["rd"]:
                record_input(j.address,jw,ad["imm"],"derived_add",pc)
            if any(idx(j,rr)==ad["rd"] for rr in j.regs_access()[1]):break
    input_report={"schema":"acnh303-player-input-writers-v1","range":[hex(input_lo),hex(input_hi)],
        "fields":{n:hex(v) for n,v in input_fields.items()},"sites":input_sites,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Offset overlap candidates only, scalar/SIMD immediate stores and short derived ADD; no receiver identity, missing indirect copies and cross-call paths. Not input permission."}
    (out/"arrival_player_input_writers.json").write_text(json.dumps(input_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_INPUT_WRITERS",json.dumps({"sites":len(input_sites),
        "by_field":{n:sum(n in x["fields"] for x in input_sites) for n in input_fields},"runtime_verified":False}))
    # Warp wait: exact wrapper call from audited state 6; full business windows.
    warp_call=0x228fca4
    warp_word=matched(warp_call,4)
    if warp_word is None or branch_target(int.from_bytes(warp_word,"little"),warp_call)!=0x233eb9c:
        raise ValueError("warp wait update target drift")
    warp_specs=(("warp_wait_entry",0x228fc10,0x3c),("warp_wait_update",0x228fc4c,0x9c),
        ("warp_wait_exit",0x228fce8,0xdc),("warp_wait_business",0x233eb9c,0x54c),
        ("warp_wait_enter_business",0x233e824,0x378),("warp_wait_exit_business",0x233f0e8,0x200),
        ("warp_transition_router",0x2274564,0x910),("post_warp_behavior_router",0x2274e74,0x420),
        ("normal_wait_transition",0x226a88c,0x674),("animation_track_predicate",0x3750368,0x1d0),
        ("animation_event_predicate",0x3750890,0x340),("animation_fallback",0x160a6d0,0x10))
    warp_windows=[]
    for n,a,size in warp_specs:
        rows=ins(a,size);edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({**row(i),"target_rva":hex(t)})
        warp_windows.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    warp_by_name={x["name"]:x for x in warp_windows}
    warp_edges=(("warp_wait_update",0x233eb9c),("warp_wait_entry",0x233e824),
                ("warp_wait_exit",0x233f0e8),("warp_wait_business",0x2274564),
                ("post_warp_behavior_router",0x226a88c),("normal_wait_transition",0x3dbb160))
    for n,t in warp_edges:
        if not any(int(e["target_rva"],16)==t for e in warp_by_name[n]["edges"]):
            raise ValueError("warp wait edge missing "+n)
    warp_report={"schema":"acnh303-warp-wait-transition-v1","focus":warp_windows,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in warp_edges],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded static windows and direct edges, not full CFG or universal arrival predicate. Counter threshold is update count, not elapsed time; other paths exist."}
    (out/"arrival_warp_wait_transition.json").write_text(json.dumps(warp_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_WARP_WAIT_TRANSITION",json.dumps({"windows":len(warp_windows),"edges":len(warp_edges),"runtime_verified":False}))
    # Island identity lifecycle: distinct from actual loaded field identity.
    identity_alias_specs=(("save_manager",0x4ab46b0,0x5474040),
        ("field_system",0x4ab27a8,0x509d040),("player_record_owner",0x4ab4f78,0x54021a0))
    identity_aliases=[]
    for n,got,expected in identity_alias_specs:
        observed=ptr(got)
        if observed!=expected:raise ValueError("identity root drift "+n)
        identity_aliases.append({"name":n,"got_rva":hex(got),"target_rva":hex(observed) if observed is not None else None,
            "expected_rva":hex(expected),"match":observed==expected})
    identity_specs=(("is_my_village",0xf417e8,0x134),("player_village_compare",0x2569430,0x160),
        ("explicit_village_compare",0x25692d0,0x160),("player_record_read",0x24830c0,0x294),
        ("player_record_write_resolver",0x2483354,0x294),("record_storage_mode",0x25eec4c,0x118),
        ("record_normal_storage",0x25eed64,0x200),("identity_create",0x275ec20,0x430),
        ("identity_copy_to_player",0x275f270,0x310),("identity_reset_cache",0x6f3cd8,0x6e8),
        ("identity_refresh_cache",0x6f44d0,0x100),("identity_conditional_refresh",0x6f43c0,0x110),
        ("field_init_identity",0x7210f0,0x260),("field_refresh_identity",0x721350,0x23c),
        ("identity_external_record_compare",0x1c9669c,0x1b0),("identity_rng_consumer",0x2a22450,0x270),
        ("identity_record_serialization",0x6e6230,0x240))
    identity_focus=[]
    for n,a,size in identity_specs:
        rows=ins(a,size)
        edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            target=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if target is not None:edges.append({**row(i),"target_rva":hex(target)})
        identity_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    identity_by_name={x["name"]:x for x in identity_focus}
    identity_edges=(("is_my_village",0x2569430),("player_village_compare",0x24830c0),
        ("identity_copy_to_player",0x2483354),("identity_create",0x6f3cd8),
        ("identity_create",0x6f44d0),("identity_create",0x275f270),
        ("field_init_identity",0x275ec20),("field_refresh_identity",0x275f270))
    for n,t in identity_edges:
        if not any(int(e["target_rva"],16)==t for e in identity_by_name[n]["edges"]):
            raise ValueError("identity edge missing "+n)
    identity_report={"schema":"acnh303-island-identity-lifecycle-v1","aliases":identity_aliases,
        "focus":identity_focus,"verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in identity_edges],
        "static_c_record":{"size":28,"compare_full_bytes":24,"weak_compare_bytes":4,
            "save_descriptor_offsets":[0xe7270,0xe7278,0xe7290],
            "player_descriptor_offsets":[0x17bc8,0x17bd0,0x17be8],
            "cache_candidate_rva":"0x4bcaca0","field_init_flag_offset":"0x4758"},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Identity generation/copy/compare do not establish currently rendered map or target host identity. Static C layout, no actual identifiers, no calls or writes to running game. Cache may be stale; zero/weak comparison must not prove arrival."}
    (out/"arrival_island_identity_lifecycle.json").write_text(json.dumps(identity_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ISLAND_IDENTITY_LIFECYCLE",json.dumps({"windows":len(identity_focus),
        "edges":len(identity_edges),"aliases":identity_aliases,"runtime_verified":False}))
    # Separate account-associated slot selection from island identity and audit cache provenance.
    cache_targets={0x6f3cd8:"cache_reset",0x6f43c0:"cache_conditional_refresh",0x6f44d0:"cache_refresh",
        0x275ec20:"identity_init",0x275f270:"identity_copy",0x2569430:"player_village_compare",
        0x25692d0:"explicit_village_compare"}
    cache_calls={n:[] for n in cache_targets.values()}
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        pc=start+k*4;t=branch_target(w,pc)
        if t in cache_targets:
            cache_calls[cache_targets[t]].append({"rva":hex(pc),"opcode":struct.pack("<I",w).hex(),
                "kind":"bl" if w&0x80000000 else "b","context":window(pc-0x10,0x24)})
    cache_provenance_specs=(("calendar_refresh",0x266aab0,0x2200),
        ("field_lifecycle_enter",0x1263380,0x200),("field_lifecycle_exit",0x1263950,0x1c0),
        ("field_flag_consumer_a",0x115c8c0,0x400),("field_flag_consumer_b",0x120c3e0,0x250),
        ("slot_identity_compare",0x2569a80,0x160),("contextual_slot_resolve",0x242d29c,0x220),
        ("account_nickname_consumer",0x1cc5a68,0xa0),("save_slot_check_a",0x720f90,0xac),
        ("save_slot_check_b",0x72103c,0xb4),("field_config_writeback",0x11df8d8,0x200))
    cache_focus=[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in cache_provenance_specs]
    cache_edge_checks=(("cache_conditional_refresh",0x266aab0,0x2200),
        ("cache_refresh",0x275ec20,0x430),("identity_copy",0x721350,0x23c))
    for n,a,size in cache_edge_checks:
        if not any(a<=int(q["rva"],16)<a+size for q in cache_calls[n]):
            raise ValueError("cache provenance direct call absent "+n)
    cache_report={"schema":"acnh303-island-cache-provenance-v1","direct_calls":cache_calls,
        "focus":cache_focus,"runtime_verified":False,"production_eligible":False,
        "limits":"Direct B/BL only, not indirect calls or all memory writers; static account-associated slot checks are not target island identity. No account or island identifier values recorded."}
    (out/"arrival_island_cache_provenance.json").write_text(json.dumps(cache_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ISLAND_CACHE_PROVENANCE",json.dumps({"focus":len(cache_focus),
        "direct_calls":{n:len(v) for n,v in cache_calls.items()},"runtime_verified":False}))
    # Join-flow save backend lifecycle: authenticated callback entry windows.
    join_backend_specs=(("alternate_step4_start",0x1c635a0,0x98),
        ("alternate_step4_poll",0x1c63638,0x164),("shared_step6_start",0x1c5886c,0x4c),
        ("shared_step6_poll",0x1c588b8,0x38),("normal_step8_poll",0x1c5ec00,0x138),
        ("alternate_step8_poll",0x1c63598,8),("shared_step10_start",0x1c589e4,0x4c),
        ("shared_step10_poll",0x1c58a30,8),("normal12_alternate14_start",0x1c58ff4,0x7d0),
        ("normal12_alternate14_poll",0x1c597c4,0x34),("backend_copy_activate",0x25f5030,0x190),
        ("save_lock_begin",0x25f5ecc,0xf0),("save_lock_end",0x25f5fbc,0xe0),
        ("backend_mask5",0x2602de4,0xb8),("backend_mask6",0x2602e9c,0xbc),
        ("backend_request",0x2602f58,0x100),("backend_slot_select",0x2603058,0xb8),
        ("backend_request_context",0x1b744c4,0x240))
    join_backend_focus=[{"name":n,"rva":hex(a),"window":window(a,size)}
        for n,a,size in join_backend_specs]
    join_backend_calls=((0x1c636b8,0x2602de4),(0x1c636c8,0x2603058),
        (0x1c63704,0x1b744c4),(0x1c63718,0x2602f58),(0x1c6374c,0x2602e9c),
        (0x1c58888,0x25f5ecc),(0x1c58a08,0x25f5fbc),(0x1c59094,0x25f5030))
    for a,t in join_backend_calls:
        w=matched(a,4)
        if w is None or branch_target(int.from_bytes(w,"little"),a)!=t:
            raise ValueError("join backend edge drift "+hex(a))
    join_backend_checks=((0x1c5907c,"ldr w8, [x19, #0xaa0]"),
        (0x1c5909c,"strb w8, [x19, #0xab7]"),
        (0x1c58898,"strb w8, [x19, #0xab6]"),
        (0x1c58a14,"strb wzr, [x19, #0xab6]"),
        (0x1c63598,"ldrb w0, [x0, #0x48d]"),
        (0x1c5ec00,"ldrb w8, [x0, #0x40d]"))
    for a,expected in join_backend_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:
            raise ValueError("join backend instruction drift "+hex(a))
    join_backend_report={"schema":"acnh303-join-backend-lifecycle-v1","focus":join_backend_focus,
        "verified_edges":[{"site_rva":hex(a),"target_rva":hex(t)} for a,t in join_backend_calls],
        "verified_instructions":[{"rva":hex(a),"instruction":v} for a,v in join_backend_checks],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Zero-based join table positions. Save storage copy and selection do not prove live scene activation or host identity. Bounded helper windows are not full CFG. No game invocation or writes."}
    (out/"arrival_join_backend_lifecycle.json").write_text(json.dumps(join_backend_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_JOIN_BACKEND_LIFECYCLE",json.dumps({"windows":len(join_backend_focus),
        "edges":len(join_backend_calls),"instruction_checks":len(join_backend_checks),"runtime_verified":False}))
    # Reuse authenticated R100 historical backend vtables, then extend copy descriptor.
    storage_tables=(("ordinary",0x4989728,0x260bca8,0x260bcb8,0x260bd28),
        ("replacement",0x498a730,0x2625b98,0x2625ba8,0x2625c18))
    storage_evidence=[]
    for n,ap,dtor,delete,getter in storage_tables:
        targets=[dtor,delete]+[getter+i*8 for i in range(8)]
        rows=[]
        for k,t in enumerate(targets):
            a=ap+k*8
            if ptr(a)!=t:raise ValueError("storage vtable drift "+n+" "+hex(k*8))
            q={"offset":hex(k*8),"target_rva":hex(t)}
            if k>=2:
                off=(0x10,0x18,0x20,0x38)[(k-2)//2]
                expected=struct.pack("<II",0xf9400000|((off//8)<<10),0xd65f03c0)
                if matched(t,8)!=expected:raise ValueError("storage getter drift "+n+" "+hex(k*8))
                q.update({"return_member_offset":hex(off),"window":window(t,8)})
            rows.append(q)
        storage_evidence.append({"name":n,"vtable_rva":hex(ap),"slots":rows})
    descriptor_ap=0x498a790
    descriptor_targets=(0x2625d7c,0x2625ed4,0x2625f30,0x2625f50,0x26b7d08,0x2625fd0,0x2625fdc,0x2625fe4)
    descriptor_slots=[]
    for k,t in enumerate(descriptor_targets):
        if ptr(descriptor_ap+k*8)!=t:raise ValueError("copy descriptor vtable drift "+hex(k*8))
        descriptor_slots.append({"offset":hex(k*8),"target_rva":hex(t),
            "window":window(t,12 if k in (5,6,7) else 0x80)})
    descriptor_checks=((0x25fda30,"adrp x9, #0x498a000"),(0x25fda34,"add x9, x9, #0x790"),
        (0x25fda3c,"str x9, [x0]"),(0x25fda94,"ldp x8, x9, [x20, #0x10]"),
        (0x25fda98,"str x0, [x20, #0x38]"),(0x25fda9c,"stp x8, x9, [x0, #8]"))
    for a,expected in descriptor_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:raise ValueError("descriptor construction drift "+hex(a))
    storage_report={"schema":"acnh303-save-backend-vtables-v1","backends":storage_evidence,
        "replacement_copy_descriptor":{"vtable_rva":hex(descriptor_ap),"slots":descriptor_slots,
            "construction_checks":[{"rva":hex(a),"instruction":v} for a,v in descriptor_checks],
            "source_member_offset":"0x8","destination_member_offset":"0x10",
            "owner_member_offset":"0x38","size_slot":"0x28","list_slot":"0x30"},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("replacement_ctor",0x25fd710,0x460),("replacement_ctor_copy_descriptor",0x25fda00,0x150),
            ("replacement_copy",0x25f5030,0x190),("replacement_dtor",0x2625b98,0x80),
            ("replacement_cleanup",0x2625c58,0x124),("descriptor_cleanup",0x2625d7c,0x158),
            ("common_descriptor_init",0x260c0d4,0x280),("descriptor_bind_buffer",0x2540070,0x90))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Vtable and getter parity are static. Descriptor size/list target windows not full CFG; no claim of target host identity or live map."}
    (out/"arrival_save_backend_vtables.json").write_text(json.dumps(storage_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SAVE_BACKEND_VTABLES",json.dumps({"backends":len(storage_evidence),"storage_slots":20,
        "getter_checks":16,"descriptor_slots":len(descriptor_slots),"constructor_checks":len(descriptor_checks),
        "runtime_verified":False}))
    # CloudIsland auxiliary backends: distinguish from ordinary remote main-island field.
    cloud_specs=(("auxiliary_raw_buffer_selector",0x25ef2cc,0x1d0),
        ("auxiliary_view_selector_38",0x2542bc0,0x170),("auxiliary_view_selector_30",0x2542d30,0x170),
        ("auxiliary_subdescriptor_a",0x2542ea0,0x180),("auxiliary_subdescriptor_b",0x2543020,0x180),
        ("cloud_setup",0x25e3250,0x2e0),("cloud_refresh",0x25e36d0,0x220),
        ("cloud_preset_name",0x1227870,0x210),("cloud_preset_placement",0x1227a80,0x8c0),
        ("cloud_preset_geometry",0x1228340,0x270),("cloud_preset_extra",0x12285b0,0x2d0),
        ("field_index_consumer",0x1227770,0x100),("contextual_dual_backend_consumer",0x289bdb0,0x220),
        ("cloud_header_consumer",0x82ddf4,0xd8),("auxiliary_cleanup",0x26052b0,0x298),
        ("mode3_allocation_and_registration",0x26046a0,0xa90),("mode3_payload_constructor",0x25d8dc0,0x400))
    cloud_focus=[]
    for n,a,size in cloud_specs:
        rows=ins(a,size);edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        cloud_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    cloud_by_name={v["name"]:v for v in cloud_focus}
    cloud_edges=(("cloud_setup",0x2542d30),("cloud_setup",0x1227870),("cloud_setup",0x1227a80),
        ("cloud_setup",0x1228340),("cloud_setup",0x12285b0),("cloud_setup",0x1227770),
        ("cloud_refresh",0x2542d30),("cloud_refresh",0x1227770),
        ("contextual_dual_backend_consumer",0x2542d30),("cloud_header_consumer",0x2542bc0))
    for n,t in cloud_edges:
        if not any(int(e["target_rva"],16)==t for e in cloud_by_name[n]["edges"]):
            raise ValueError("cloud auxiliary edge drift "+n+" "+hex(t))
    cloud_dispatch=[]
    for n,ap in (("setup",0x49893b0),("refresh",0x49893d0),("header",0x4988310),("dual_backend",0x4988330)):
        entries=[]
        for k in range(4):
            q=ap+k*8;t=ptr(q);raw_slot=matched(q,8)
            entries.append({"index":k,"slot_rva":hex(q),"target_rva":hex(t) if t is not None else None,
                "raw":raw_slot.hex() if raw_slot is not None else None,"relocation":rel.get(q),
                "window":window(t,0x80) if t is not None and start<=t<end and t%4==0 else []})
        cloud_dispatch.append({"name":n,"table_rva":hex(ap),"entries":entries})
    mode3_ap=0x498bfb0
    cloud_getters=[]
    for slot,t,off in ((0x30,0x262b5ec,0x20),(0x40,0x262b5fc,0x38),(0x48,0x262b604,0x38)):
        expected=struct.pack("<II",0xf9400000|((off//8)<<10),0xd65f03c0)
        if ptr(mode3_ap+slot)!=t or matched(t,8)!=expected:
            raise ValueError("mode3 getter drift "+hex(slot))
        cloud_getters.append({"slot":hex(slot),"target_rva":hex(t),"member":hex(off),"window":window(t,8)})
    cloud_report={"schema":"acnh303-cloud-auxiliary-backend-v1","focus":cloud_focus,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in cloud_edges],
        "dispatch_tables":cloud_dispatch,"mode3_getters":cloud_getters,
        "static_c_presets":[{"index":0,"slot":0x190,"flag":0x50e,"bytes":0xa2458,"name":"CloudIslandPresetSmall"},
            {"index":1,"slot":0x198,"flag":0x50f,"bytes":0xc6788,"name":"CloudIslandPresetMedium"},
            {"index":2,"slot":0x1a0,"flag":0x510,"bytes":0x14c618,"name":"CloudIslandPresetLarge"}],
        "runtime_verified":False,"production_eligible":False,
        "limits":"CloudIsland preset consumer association is not exclusivity proof. No ordinary remote island map owner, no cross-backend copy proof. Bounded windows; dispatch entries may be unresolved."}
    (out/"arrival_cloud_auxiliary_backend.json").write_text(json.dumps(cloud_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CLOUD_AUXILIARY_BACKEND",json.dumps({"windows":len(cloud_focus),"edges":len(cloud_edges),
        "getters":len(cloud_getters),"dispatch_entries":sum(len(d["entries"]) for d in cloud_dispatch),
        "resolved_dispatch_entries":sum(bool(e["window"]) for d in cloud_dispatch for e in d["entries"]),
        "runtime_verified":False}))
    # MainField structure consumers and the independent storage+188 backend.
    main_field_specs=(("field_structure_refresh",0x1267c60,0x150),
        ("field_structure_source_switch",0x12661b0,0x2d0),
        ("field_structure_rebuild",0x1267790,0x4d0),
        ("field_structure_setup",0x1264c00,0x15b0),
        ("structure_context_resolver",0x3676f00,0x340),
        ("backend188_constructor_head",0x25fe430,0x380),
        ("backend188_constructor_tail",0x26006a0,0x2d0),
        ("grid_dispatch",0x1950970,0x164),("grid_write",0x11e5870,0x284))
    main_field_focus=[]
    for n,a,size in main_field_specs:
        rows=ins(a,size)
        edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        main_field_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    main_field_by_name={v["name"]:v for v in main_field_focus}
    main_field_edges=(("field_structure_refresh",0x12661b0),
        ("field_structure_source_switch",0x3676f00),
        ("field_structure_rebuild",0x267d4ac),
        ("field_structure_rebuild",0x11e6150),
        ("backend188_constructor_tail",0x2540070),
        ("backend188_constructor_tail",0x2540130))
    for n,t in main_field_edges:
        if not any(int(e["target_rva"],16)==t for e in main_field_by_name[n]["edges"]):
            raise ValueError("main field structure edge drift "+n+" "+hex(t))
    backend188_tables=[]
    for n,ap,count in (("backend188",0x498a7e0,10),("data_descriptor",0x498a870,8),
                       ("copy_descriptor",0x498b738,8)):
        slots=[]
        for k in range(count):
            a=ap+k*8;t=ptr(a);raw_slot=matched(a,8)
            slots.append({"slot":hex(k*8),"target_rva":hex(t) if t is not None else None,
                "raw":raw_slot.hex() if raw_slot is not None else None,
                "relocation":rel.get(a),"window":window(t,0x30) if t is not None and start<=t<end and t%4==0 else []})
        backend188_tables.append({"name":n,"vtable_rva":hex(ap),"slots":slots})
    # Confirm +30/+38 are plain member reads before treating descriptor view as a pointer.
    for slot in (0x30,0x38):
        t=ptr(0x498a7e0+slot)
        if t is None or matched(t,8)!=struct.pack("<II",0xf9401000,0xd65f03c0):
            raise ValueError("backend188 getter drift "+hex(slot))
    main_field_report={"schema":"acnh303-main-field-structure-backend-v1","focus":main_field_focus,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in main_field_edges],
        "tables":backend188_tables,"static_c_layout":{"manager_flag":0x50d,"table_slot":0x188,
        "buffer_size":0xb8a4e0,"descriptor_size":0x5dac08,"copy_descriptor_size":0x1050,
        "field_slot":0x1f8,"record_groups":[{"descriptor":0x5d3f18,"size":0xe10,"record_stride":12},
            {"descriptor":0x5d3f88,"size":0x708,"record_stride_candidate":6}]},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Structure-list consumer association only. Not evidence for complete island terrain/item buffer or remote host identity. No live reads/writes. Table slots outside known getters are candidates."}
    (out/"arrival_main_field_structure_backend.json").write_text(json.dumps(main_field_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAIN_FIELD_STRUCTURE_BACKEND",json.dumps({"windows":len(main_field_focus),
        "edges":len(main_field_edges),"tables":len(backend188_tables),
        "resolved_entries":sum(bool(q["window"]) for t in backend188_tables for q in t["slots"]),
        "runtime_verified":False}))
    # Runtime item grid wrappers, work snapshots and terrain record consumers.
    grid_specs=(("item_layer_work_init",0x11e4640,0x4c0),("item_snapshot",0x11e4b00,0x458),
        ("item_read",0x11e4f58,0x338),("item_traverse",0x11e6150,0x320),
        ("item_layer_small_ctor",0x11ca2c4,0x490),("item_layer_medium_ctor",0x11c7220,0x540),
        ("item_layer_large_ctor",0x11cf530,0x920),("small_layer_factory",0x144880c,0x574),
        ("medium_layer_factory",0x1448d80,0x200),("field_snapshot_all_layers",0x1159024,0x328),
        ("field_layer_refresh",0x115934c,0x200),("field_rebuild_context",0x1284940,0x500),
        ("terrain_record_lookup",0x1281bbc,0x120),("terrain_property_bit",0x1218220,0xf0),
        ("terrain_height_compare",0x1218f40,0x260),("terrain_property_pair",0x1285040,0x220))
    grid_focus=[]
    for n,a,size in grid_specs:
        rows=ins(a,size);edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        grid_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    grid_by_name={v["name"]:v for v in grid_focus}
    grid_edges=(("item_traverse",0x11e4b00),("item_layer_small_ctor",0x11e4640),
        ("item_layer_medium_ctor",0x11e4640),("item_layer_large_ctor",0x11e4640),
        ("small_layer_factory",0x11ca2c4),("medium_layer_factory",0x11c7220),
        ("field_snapshot_all_layers",0x11e4b00),("field_rebuild_context",0x1159024),
        ("field_rebuild_context",0x115934c))
    for n,t in grid_edges:
        if not any(int(e["target_rva"],16)==t for e in grid_by_name[n]["edges"]):
            raise ValueError("item grid edge drift "+n+" "+hex(t))
    # Sparse R100 historical RELR entries: assert only observed relocations.
    # Ghidra VA 0498xxxx uses ELF RVA 0488xxxx, not 0498xxxx.
    grid_table_specs=(("medium_wrapper",0x488c160,3,((0,0x11c8008),(8,0x11c8018),(0x10,0x11ac290))),
        ("small_wrapper",0x488c470,3,((0,0x11caf84),(8,0x11caf90),(0x10,0x11ac290))),
        ("large_wrapper",0x488c8e8,3,((0,0x11d05a4),(8,0x11d05b4),(0x10,0x11ac290))),
        ("medium_descriptor",0x488c020,4,((0,0x11c7d50),(8,0x11c7d54),(0x10,0x25402c8),(0x18,0x11c7db4))),
        ("small_descriptor",0x488c330,4,((0,0x11ca910),(8,0x11ca914),(0x10,0x25402c8),(0x18,0x11ca974))),
        ("large_descriptor",0x488c7a8,4,((0,0x11d02e8),(8,0x11d02ec),(0x10,0x25402c8),(0x18,0x11d034c))))
    grid_tables=[]
    for n,ap,count,known in grid_table_specs:
        for off,t in known:
            if ptr(ap+off)!=t:raise ValueError("item grid table historical relocation drift "+n+" "+hex(off))
        slots=[]
        for k in range(count):
            a=ap+k*8;t=ptr(a);raw_slot=matched(a,8)
            slots.append({"offset":hex(k*8),"target_rva":hex(t) if t is not None else None,
                "raw":raw_slot.hex() if raw_slot is not None else None,"relocation":rel.get(a),
                "window":window(t,0x48) if t is not None and start<=t<end and t%4==0 else []})
        grid_tables.append({"name":n,"table_rva":hex(ap),"known_relocations":len(known),"slots":slots})
    grid_report={"schema":"acnh303-native-field-grid-v1","focus":grid_focus,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in grid_edges],"tables":grid_tables,
        "static_c_layout":{"field_slot":0x1f8,"terrain_object":0xb0,"terrain_stride":0x68,
            "terrain_dimensions":[0x18,0x1c],"terrain_origin":[0x28,0x2c],
            "terrain_count":0x30,"terrain_array":0x38,"secondary_region":[0x88,0x8c,0x98,0x9c,0xa0,0xa4],
            "item_layer_slots":[0xd0+0x10*i for i in range(8)],"item_record_size":8,
            "item_wrapper":0x28,"item_work_array":0xf0,"item_work_count":0xe8,
            "item_work_dimensions":[0xe0,0xe4],"item_mask":[0x1b8,0x1c0,0x1c8,0x1cc]},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static consumers and cache copies only. Layer factory tables sparse; no complete target resolution or live pointer equality. Terrain 0x68 records not 14-byte serialized terrain. No game invocation or writes."}
    (out/"arrival_native_field_grid.json").write_text(json.dumps(grid_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_NATIVE_FIELD_GRID",json.dumps({"windows":len(grid_focus),"edges":len(grid_edges),
        "tables":len(grid_tables),"historical_relocations":sum(t["known_relocations"] for t in grid_tables),
        "resolved_entries":sum(bool(q["window"]) for t in grid_tables for q in t["slots"]),"runtime_verified":False}))
    # Field selector publication through embedded receiver and derived terrain lifecycle.
    terrain_specs=(("field_publish_caller",0x1263380,0x1d0),("field_publish",0x121daa0,0x388),
        ("field_clear_caller",0x1263abc,0x148),("field_clear",0x121de28,0x2f8),
        ("field_factory_dispatch",0x11aa334,0x2b4),("field_factory",0x11aa5e8,0x450),
        ("field_bind",0x1158ab0,0x1bc),("field_release",0x1158c6c,0x3b8),
        ("terrain_factory",0x11cfbb0,0x1d0),("terrain_allocate",0x12817c0,0x2c0),
        ("terrain_init_cell",0x127d9f4,0x1cc),("terrain_secondary_init",0x1283030,0x1e0),
        ("terrain_destroy",0x1281a80,0x13c),("terrain_update_cell",0x127dbc0,0x3c00),
        ("terrain_refresh_dirty",0x1281db0,0x1f0),("terrain_refresh_all",0x1281fa0,0x300),
        ("terrain_worker_entry",0x12822a0,0x140),("terrain_quadrant_lookup",0x1281c54,0x15c))
    terrain_focus=[]
    for n,a,size in terrain_specs:
        rows=ins(a,size);edges=[]
        for i in rows:
            if i.mnemonic not in ("b","bl"):continue
            t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
            if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        terrain_focus.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    terrain_by_name={v["name"]:v for v in terrain_focus}
    terrain_edges=(("field_publish_caller",0x121daa0),("field_publish",0x11aa334),
        ("field_publish",0x1264c00),("field_clear_caller",0x121de28),
        ("field_clear",0x1158c6c),("field_factory_dispatch",0x11aa5e8),
        ("terrain_factory",0x12817c0),("terrain_allocate",0x127d9f4),
        ("terrain_allocate",0x1283030),("terrain_secondary_init",0x127d9f4),
        ("terrain_refresh_dirty",0x127dbc0),("terrain_refresh_all",0x127dbc0))
    for n,t in terrain_edges:
        if not any(int(e["target_rva"],16)==t for e in terrain_by_name[n]["edges"]):
            raise ValueError("terrain lifecycle edge drift "+n+" "+hex(t))
    def terrain_member_stores(name,offset):
        a,size=next((a,size) for n,a,size in terrain_specs if n==name)
        hits=[]
        for i in ins(a,size):
            w=int.from_bytes(i.bytes,"little")
            if w&0xffc00000==0xf9000000 and ((w>>10)&0xfff)*8==offset:
                hits.append({"site_rva":hex(i.address),"instruction":i.mnemonic+" "+i.op_str,
                    "base_reg":(w>>5)&31,"source_reg":w&31,"window":window(i.address-0x10,0x24)})
        return hits
    selector_stores=terrain_member_stores("field_publish",0x1d0)
    selector_clears=[q for q in terrain_member_stores("field_clear",0x1d0) if q["source_reg"]==31]
    if len(selector_stores)<1 or len(selector_clears)<1:raise ValueError("field selector store/clear missing")
    terrain_vtable_candidates=[]
    for k in range(14):
        a=0x488df78+8*k;t=ptr(a);raw_slot=matched(a,8)
        terrain_vtable_candidates.append({"index":k,"rva":hex(a),"target":hex(t) if t is not None else None,
            "raw":raw_slot.hex() if raw_slot is not None else None,"relocation":rel.get(a)})
    terrain_report={"schema":"acnh303-terrain-field-lifecycle-v1","focus":terrain_focus,
        "verified_edges":[{"source":n,"target_rva":hex(t)} for n,t in terrain_edges],
        "selector_publication":{"embedded_receiver":0x28,"member":0x1d0,"absolute_member":0x1f8,
            "stores":selector_stores,"clears":selector_clears,"factory_entries":terrain_vtable_candidates},
        "static_c_layout":{"field_object_size":0x2e0,"terrain_object_size":0xe0,"terrain_record_size":0x68,
            "terrain_array_header_size":8,"terrain_array_pointer":0x38,"terrain_count":0x30,
            "coordinate_offsets":[8,10],"quadrant_subrecords":[0x28,0x38,0x48,0x58],
            "quadrant_coordinate_offsets":[0x34,0x36,0x44,0x46,0x54,0x56,0x64,0x66],
            "dirty_primary":[0x50,0x58,0x60,0x68,0x6c,0x70],"parallel_index":0x78},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Selector may alias indexed scene; not immutable MainField or target island identity. Stores are function-local candidates; call-site receiver proof requires disassembly review. Terrain records derived; no full bit semantic reconstruction or remote host binding."}
    (out/"arrival_terrain_field_lifecycle.json").write_text(json.dumps(terrain_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_TERRAIN_FIELD_LIFECYCLE",json.dumps({"windows":len(terrain_focus),"edges":len(terrain_edges),
        "selector_stores":len(selector_stores),"selector_clears":len(selector_clears),
        "factory_entries":len(terrain_vtable_candidates),"runtime_verified":False}))
    # Actual field descriptor objects, authenticated by R100 relocations and original init.
    field_factory_specs=(
        (0x508bd30,0x4abc090,0x488bfa0,(0x11c70a8,0x11c70ac,0x11c710c,0x11c7148,0x11c7184,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd38,0x4abc0c0,0x488c560,(0x11cc1f8,0x11cc1fc,0x11cc25c,0x11cc298,0x11cc2d4,0x11cc670,0x11cc524,0x11cd550,0x11cd768,0x11cd844)),
        (0x508bd40,0x4abc118,0x488cf68,(0x11d6a40,0x11d6a44,0x11d6aa4,0x11d6ae0,0x11d6b1c,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd60,0x4abc0e8,0x488c9d8,(0x11d1850,0x11d1854,0x11d18b4,0x11d18f0,0x11d192c,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd48,0x4abc0d8,0x488c728,(0x11cf3ac,0x11cf3b0,0x11cf410,0x11cf44c,0x11cf488,0x11cfbb0,0x11cf9f4,0x11cfcc4,0x11aaae4,0x11aaaec)),
        (0x508bd50,0x4abc108,0x488cc28,(0x11d43b8,0x11d43bc,0x11d441c,0x11d44e0,0x11d45b0,0x11d4afc,0x11d4c70,0x11d5030,0x11aaae4,0x11d50f0)),
        (0x508bd58,0x4abc0f8,0x488cad8,(0x11d2bcc,0x11d2bd0,0x11d2c30,0x11d2c6c,0x11d2ca8,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd68,0x4abc138,0x488d118,(0x11d9250,0x11d9254,0x11d92b4,0x11d92f0,0x11d932c,0x11d97a8,0x11d9570,0x11d98c0,0x11aaae4,0x11d9980)),
        (0x508bd70,0x4abc148,0x488d3c0,(0x11db8a0,0x11db8a4,0x11db904,0x11db940,0x11db97c,0x11dbbdc,0x11dba20,0x11dbcf0,0x11dbdb0,0x11dbf60)),
        (0x508bd78,0x4abc160,0x488d420,(0x11dcbe0,0x11dcbe4,0x11dcc44,0x11dcc80,0x11dccbc,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd80,0x4abc128,0x488d0b8,(0x11d8398,0x11d839c,0x11d83fc,0x11d8438,0x11aaac4,0x11d8474,0x11aaad4,0x11d8590,0x11aaae4,0x11aaaec)),
        (0x508bd88,0x4abc0a8,0x488c2b0,(0x11aa330,0x11ca628,0x11ca1a8,0x11ca1e4,0x11ca220,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)),
        (0x508bd90,0x4abbff0,0x488b810,(0x11aa330,0x11ac188,0x11ab634,0x11ab638,0x11ab63c,0x11abaa0,0x11ab8f8,0x11abcf0,0x11abf0c,0x11ac08c)),
        (0x508bd98,0x4abc080,0x488be50,(0x11c4eb8,0x11c4ebc,0x11c4f1c,0x11c4f58,0x11c4f94,0x11aaacc,0x11aaad4,0x11aaadc,0x11aaae4,0x11aaaec)))
    factory_rows=[]
    for k,(obj,got,ap,targets) in enumerate(field_factory_specs):
        slot=0x488df78+k*8
        if ptr(slot)!=obj or ptr(got)!=ap-0x10:
            raise ValueError("field factory object relocation drift "+str(k))
        methods=[]
        for i,t in enumerate(targets):
            if ptr(ap+i*8)!=t:raise ValueError("field factory method relocation drift "+str(k)+" "+hex(i*8))
            methods.append({"offset":hex(i*8),"target_rva":hex(t),"window":window(t,0x100)})
        factory_rows.append({"index":k,"table_slot_rva":hex(slot),"object_rva":hex(obj),
            "init_got_rva":hex(got),"vtable_address_point_rva":hex(ap),"methods":methods})
    factory_anchor_checks=((0x121dddc,"adrp x9, #0x488d000"),(0x121dde0,"add x9, x9, #0xf78"),
        (0x121ddf8,"ldr x0, [x9, w8, sxtw #3]"),(0x12633a0,"add x0, x0, #0x28"),
        (0x1263b28,"add x0, x19, #0x28"),(0x121dc08,"str x8, [x19, #0x1d0]"),
        (0x121dc30,"str x8, [x19, #0x1d0]"),(0x121de08,"str x0, [x19, #0x1d0]"),
        (0x121e10c,"str xzr, [x19, #0x1d0]"))
    for a,expected in factory_anchor_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:raise ValueError("field factory anchor drift "+hex(a))
    factory_report={"schema":"acnh303-field-factory-v1","table_rva":"0x488df78",
        "factories":factory_rows,"anchors":[{"rva":hex(a),"instruction":t} for a,t in factory_anchor_checks],
        "initializer":{"rva":"0x121e2f0","evidence":"Ghidra _INIT_4465 assigns static object vtable from GOT plus 0x10",
            "window":window(0x121e2f0,0x100)},
        "runtime_verified":False,"production_eligible":False,
        "limits":"14 descriptor objects, 140 method relocations; windows may cross function boundaries. Init linkage from C plus relocations, not runtime observation. Stage type mapping and target host binding unresolved."}
    (out/"arrival_field_factory.json").write_text(json.dumps(factory_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_FACTORY",json.dumps({"objects":len(factory_rows),"object_relocations":28,
        "method_relocations":sum(len(v["methods"]) for v in factory_rows),"anchor_checks":len(factory_anchor_checks),
        "runtime_verified":False}))
    # FieldCreateParam enum-to-factory mapping from the two actual CRC32 name tables.
    import csv
    from acnh303_r95_native_eventflags import murmur3
    field_enum_tables=[]
    for table,expected_targets in ((0x488ab20,(0x488aa58,0x488aa60,0x488aa6a,0x488aa76,0x488aa7f,0x488aa91,0x488aaa3,0x488aab4,0x488aac8,0x488aadb,0x488aae9,0x488aaf1,0x488aafb,0x488ab07)),
            (0x488a9e8,(0x488a920,0x488a928,0x488a932,0x488a93e,0x488a947,0x488a959,0x488a96b,0x488a97c,0x488a990,0x488a9a3,0x488a9b1,0x488a9b9,0x488a9c3,0x488a9cf))):
        names=[]
        for i,t in enumerate(expected_targets):
            slot=table+8*i
            if ptr(slot)!=t:raise ValueError("field enum relocation drift "+hex(slot))
            data=bytearray()
            for k in range(256):
                v=matched(t+k,1)
                if v is None:raise ValueError("field enum unmapped byte "+hex(t+k))
                if v==bytes(1):break
                data.extend(v)
            else:raise ValueError("field enum unterminated string "+hex(t))
            name=data.decode("ascii")
            if not name:raise ValueError("empty field enum")
            names.append({"index":i,"slot_rva":hex(slot),"string_rva":hex(t),"name":name,
                "crc32":zlib.crc32(data)&0xffffffff})
        if len({v["crc32"] for v in names})!=14:raise ValueError("field enum hash collision")
        field_enum_tables.append({"rva":hex(table),"entries":names})
    if [(v["name"],v["crc32"]) for v in field_enum_tables[0]["entries"]]!=[(v["name"],v["crc32"]) for v in field_enum_tables[1]["entries"]]:
        raise ValueError("field create enum table mismatch")
    enum_by_hash={v["crc32"]:v for v in field_enum_tables[0]["entries"]}
    resource_path=root/"UnPack/1/Bcsv/FieldCreateParam.csv"
    resource_bytes=resource_path.read_bytes()
    if sha(resource_bytes)!="9a2aca415ed88c4c2e596d013b908f3cfd46fa96daf617cdcb54ec01bc5972bd":
        raise ValueError("FieldCreateParam CSV provenance drift")
    stage_rows=[]
    for r in csv.DictReader(resource_bytes.decode("utf-8-sig").splitlines()):
        h=int(r["hash_6654378D"]);e=enum_by_hash.get(h)
        if e is None:raise ValueError("unmapped field factory hash "+hex(h))
        name=r["hash_D069F90C"]
        stage_rows.append({"ordinal":int(r["_row_index"]),"raw_row_offset":int(r["_row_offset_raw"]),
            "stage":name,"stage_hash_murmur3":hex(murmur3(name)),"factory_type_crc32":hex(h),
            "factory_index":e["index"],"factory_type":e["name"],
            "factory_object":factory_rows[e["index"]]["object_rva"],"factory_vtable":factory_rows[e["index"]]["vtable_address_point_rva"],
            "layer_mask":int(r["hash_AF3BECA5"]),"raw_other_columns":{"65D009E1":int(r["hash_65D009E1"]),
            "897261E3":int(r["hash_897261E3"]),"46E8C73E":r["hash_46E8C73E"]}})
    if len(stage_rows)!=139 or {r["factory_index"] for r in stage_rows}!=set(range(14)):
        raise ValueError("field create rows or coverage drift")
    if len({r["stage"] for r in stage_rows})!=139:raise ValueError("duplicate stage names")
    by_stage={r["stage"]:r for r in stage_rows}
    for name,h in (("MainField",0x6622bd46),("CloudIsland",0xdb5d97b8)):
        if int(by_stage[name]["stage_hash_murmur3"],16)!=h:
            raise ValueError("original stage hash mismatch "+name)
    loader_window=window(0x1196e50,0xb00)
    field_resource_report={"schema":"acnh303-field-resource-factory-v1","source":str(resource_path.relative_to(root)),
        "csv_sha256":sha(resource_bytes),"enum_tables":field_enum_tables,"stages":stage_rows,
        "loader_rva":"0x1196e50","loader_window":loader_window,
        "selected_stages":{n:by_stage[n] for n in ("MainField","CloudIsland","IdrAirPort","MysteryTourIsland","KappeiIsland","WherearenMainIsland")},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Original string dictionary and converted CSV mapping; loader C semantics are static. No live resource ordinal or network owner binding. Unnamed columns kept hashed; layer mask is candidate based on factory consumer."}
    (out/"arrival_field_resource_factory.json").write_text(json.dumps(field_resource_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_RESOURCE_FACTORY",json.dumps({"enum_tables":2,"string_relocations":28,
        "rows":len(stage_rows),"factory_types":14,"selected":{n:{"index":v["factory_index"],"type":v["factory_type"]} for n,v in field_resource_report["selected_stages"].items()},
        "runtime_verified":False}))
    # Narrow next-stage investigation to the authenticated MainField factory.
    main_row=by_stage["MainField"]
    if main_row["factory_index"]!=1:
        raise ValueError("MainField candidate index1 disproved; review factory mapping")
    main_factory=next(v for v in factory_rows if v["index"]==main_row["factory_index"])
    main_methods=((0x10,0x11cc25c,0x3c),(0x18,0x11cc298,0x3c),
        (0x20,0x11cc2d4,0x250),(0x28,0x11cc670,0xee0),(0x30,0x11cc524,0x14c),
        (0x38,0x11cd550,0x218),(0x40,0x11cd768,0xdc),(0x48,0x11cd844,0xfc))
    main_checks=((0x11cc30c,"mov w1, #0x1f8"),(0x11cc6a4,"mov w1, #0xe0"),
        (0x11cc578,"mov w1, #0x60"),(0x11cd5b0,"mov w8, #0x6d8"),
        (0x11cd604,"add x8, x8, #0x40"),(0x11cd610,"ldrb w9, [x8, #0x453]"),
        (0x11cd618,"tbnz w9, #0, #0x11cd63c"),(0x11cd624,"ldr x8, [x8, #0x38]"),
        (0x11cd62c,"add x8, x0, #0x70"),(0x11cd640,"ldr x0, [x8, #0x130]"),
        (0x11cd64c,"ldr x8, [x8, #0x38]"),(0x11cd920,"bl #0x1260270"))
    for a,expected in main_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:raise ValueError("MainField factory instruction drift "+hex(a))
    main_windows=[]
    for slot,t,size in main_methods:
        if ptr(int(main_factory["vtable_address_point_rva"],16)+slot)!=t:
            raise ValueError("MainField factory slot drift "+hex(slot))
        rows=ins(t,size);edges=[];memory_operands=[]
        for i in rows:
            if i.mnemonic in ("b","bl"):
                dst=branch_target(int.from_bytes(i.bytes,"little"),i.address)
                if dst is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(dst),"kind":i.mnemonic})
            if any(o.type==ARM64_OP_MEM for o in i.operands):
                memory_operands.append(row(i))
        main_windows.append({"slot":hex(slot),"rva":hex(t),"bytes":size,
            "window":list(map(row,rows)),"direct_edges":edges,"memory_operands":memory_operands})
    main_report={"schema":"acnh303-mainfield-factory-backend-v1","factory":main_row,
        "methods":main_windows,"checks":[{"rva":hex(a),"instruction":v} for a,v in main_checks],
        "observed_backend_selector":{"slot":"0x38","root_rva":"0x5474040","mode_offset":"0x453",
            "ordinary_vslot":"0x38","ordinary_adjustment":"0x70","replacement_storage_slot":"0x130",
            "replacement_vslot":"0x38"},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded method windows include branch paths but are not full CFG; no semantic field names inferred merely from loads. Save backend consumer does not establish remote map receive or live target identity."}
    (out/"arrival_mainfield_factory_backend.json").write_text(json.dumps(main_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAINFIELD_FACTORY_BACKEND",json.dumps({"factory_index":main_row["factory_index"],
        "methods":len(main_windows),"instruction_checks":len(main_checks),"runtime_verified":False}))
    # MainField two item-layer bindings and preset/terrain descriptor consumers.
    layer_bindings=[]
    layer_specs=((0,0x4ab4cc0,0x1267360,(0x488c5c0,0x488c5e8,0x488c610,0x488c638),
                  ((0x11cd940,0x11cda3c,0x11ac5e0),(0x11cdac0,0x11cdc20,0x11ac8e4),
                   (0x11cdca4,0x11cdd28,0x11accfc),(0x11cdf30,0x11ce078,0x5cafb8))),
                 (1,0x4ab4cc8,0x12673e0,(0x488c660,0x488c688,0x488c6b0,0x488c6d8),
                  ((0x11ce0fc,0x11ce1f8,0x11ac5e0),(0x11ce27c,0x11ce3dc,0x11ac8e4),
                   (0x11ce460,0x11ce4e4,0x11accfc),(0x11ce570,0x11ce6b8,0x5cafb8))))
    if ptr(0x4abbff8)!=0x488b860:raise ValueError("MainField layer common wrapper relocation drift")
    for layer,got,resolver,tables,targets in layer_specs:
        if ptr(got)!=resolver:raise ValueError("MainField layer resolver GOT drift")
        views=[]
        for member,ap,methods in zip((0x50,0x70,0x90,0xb0),tables,targets):
            slots=[]
            for i,t in enumerate(methods):
                if ptr(ap+8*i)!=t:raise ValueError("MainField layer view relocation drift "+hex(ap+8*i))
                slots.append({"offset":hex(i*8),"target_rva":hex(t),"window":window(t,0x100)})
            views.append({"member":hex(member),"address_point":hex(ap),"slots":slots})
        layer_bindings.append({"layer":layer,"resolver_got":hex(got),"resolver_rva":hex(resolver),
            "resolver_window":window(resolver,0x80),"views":views})
    layer_checks=((0x11cc45c,"cbz w21, #0x11cc494"),(0x11cc460,"cmp w21, #1"),
        (0x11cc474,"ldr x12, [x12, #0xcc8]"),(0x11cc4a0,"ldr x12, [x12, #0xcc0]"),
        (0x11cc4bc,"str x13, [x20, #0x50]"),(0x11cc4c8,"str x11, [x20, #0x70]"),
        (0x11cc4d0,"str x10, [x20, #0x90]"),(0x11cc4d4,"str x9, [x20, #0xb0]"),
        (0x11cc4d8,"stp x13, x12, [x20, #0x28]"),(0x11cc508,"bl #0x11e4640"),
        (0x11cd65c,"add x8, x0, #0x116, lsl #12"),(0x11cd660,"add x22, x8, #0xd00"),
        (0x11cd68c,"ldp x11, x15, [x22]"),(0x11cd6b0,"add x11, x15, x11"),
        (0x11cd704,"cmp w13, #0x48"),(0x11cd710,"ldrh w15, [x11, x15, lsl #1]"),
        (0x11cd718,"stp w14, w10, [x13, #0xc]"),(0x11cd71c,"strh w15, [x13, #8]"))
    for a,expected in layer_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:raise ValueError("MainField binding instruction drift "+hex(a))
    preset_windows=[]
    for n,a,size in (("preset_dispatch",0x1266410,0x1040),("landmaking_descriptor_getter",0x1267460,0x80),
        ("outside_parts_preset",0x123bcb0,0x180),("landmaking_preset",0x1238160,0xa48),
        ("event_plaza_preset",0x1238ba8,0x37c),("landmaking_finalizer",0x1238f24,0x1bc),
        ("indexed_structure_init",0x1260270,0x220),("indexed_structure_decode",0x1260490,0x220),
        ("indexed_structure_map",0x12606b0,0x490)):
        rows=ins(a,size)
        edges=[]
        for i in rows:
            if i.mnemonic in ("b","bl"):
                t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
                if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        preset_windows.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    layer_report={"schema":"acnh303-mainfield-layer-preset-v1","layer_bindings":layer_bindings,
        "common_wrapper":{"got":"0x4abbff8","vtable_address_point":"0x488b870"},
        "instruction_checks":[{"rva":hex(a),"instruction":v} for a,v in layer_checks],
        "outside_parts":{"common_descriptor_offset":"0x116d00","base_components":[0,8],
            "guard_offset":"0x20","rows":8,"columns":9,"record_bytes":2,
            "runtime_record_bytes":24,"runtime_record_base":"0x10"},
        "landmaking_descriptor_offset":"0x116c50","preset_windows":preset_windows,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Exact layer bindings and outside-parts load loop; resolver bodies not yet decoded semantically. Preset processing is not a network-receive proof. Bounded windows may include adjacent functions; no live map owner or host identity."}
    (out/"arrival_mainfield_layer_preset.json").write_text(json.dumps(layer_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAINFIELD_LAYER_PRESET",json.dumps({"layers":len(layer_bindings),"view_tables":8,
        "view_relocations":24,"got_checks":3,"instruction_checks":len(layer_checks),
        "preset_windows":len(preset_windows),"runtime_verified":False}))
    # MainField actual layer data descriptor, constructor provenance, and sibling bitmap.
    grid_backend_checks=((0x1267360,"adrp x8, #0x5474000"),(0x1267364,"add x8, x8, #0x40"),
        (0x1267378,"ldrb w9, [x8, #0x453]"),(0x1267384,"ldr x0, [x8]"),
        (0x126738c,"ldr x8, [x8, #0x38]"),(0x1267394,"add x8, x0, #0x70"),
        (0x12673b0,"ldr x0, [x8, #0x130]"),(0x12673bc,"ldr x8, [x8, #0x38]"),
        (0x12673d0,"add x8, x0, #0xe7, lsl #12"),(0x12673d4,"add x0, x8, #0x690"),
        (0x12673f8,"ldrb w9, [x8, #0x453]"),(0x1267414,"add x8, x0, #0x70"),
        (0x1267430,"ldr x0, [x8, #0x130]"),(0x1267450,"add x8, x0, #0xe7, lsl #12"),
        (0x1267454,"add x0, x8, #0x700"),(0x11cd9b0,"add x20, x8, #0x740"),
        (0x11cd9f4,"ldp x10, x9, [x20]"),(0x11cda00,"ldr w9, [x9, w10, uxtw #2]"),
        (0x11cdb8c,"mov w9, #0x1b00"),(0x11cdd1c,"add x0, x8, #0x738"),
        (0x11ce16c,"add x20, x8, #0x1b0"),(0x11ce1b0,"ldp x10, x9, [x20]"),
        (0x11ce1bc,"ldr w9, [x9, w10, uxtw #2]"),(0x11ce348,"mov w9, #0x1b00"),
        (0x11ce4d8,"add x0, x8, #0x1a8"))
    for a,expected in grid_backend_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:raise ValueError("MainField grid backend drift "+hex(a))
    grid_backend_tables=[]
    # Only known exact historical RELR entries; +30/+38 not asserted as valid slots.
    for n,ap,known in (("resolver_wrapper",0x488b870,((0,0x11ac1e8),(8,0x11ac1f8),(0x10,0x11ac290))),
        ("grid_data_descriptor",0x498cbc0,((0,0x6e9b64),(8,0x261151c),(0x10,0x11c7e1c),
        (0x18,0x261157c),(0x20,0x2611584),(0x28,0x261158c)))):
        methods=[]
        for off,t in known:
            if ptr(ap+off)!=t:raise ValueError("MainField descriptor relocation drift "+hex(ap+off))
            methods.append({"slot":hex(off),"target_rva":hex(t),"window":window(t,0x100)})
        grid_backend_tables.append({"name":n,"address_point":hex(ap),"methods":methods})
    grid_backend_ctor=[]
    for n,a,size in (("replacement_common_descriptor",0x260c0d4,0x1000),
        ("island_data_child",0x26108d0,0x600),("recursive_bind",0x2540070,0x70),
        ("relative_offset_propagate",0x25400e0,0x50),("snapshot_consumer",0x11e4b00,0x458)):
        rows=ins(a,size)
        edges=[]
        for i in rows:
            if i.mnemonic in ("b","bl"):
                t=branch_target(int.from_bytes(i.bytes,"little"),i.address)
                if t is not None:edges.append({"site_rva":hex(i.address),"target_rva":hex(t)})
        grid_backend_ctor.append({"name":n,"rva":hex(a),"window":list(map(row,rows)),"edges":edges})
    if not any(e["target_rva"]=="0x26108d0" for e in grid_backend_ctor[0]["edges"]):
        raise ValueError("replacement island child constructor call missing in bounded window")
    grid_backend_report={"schema":"acnh303-mainfield-grid-backend-v1","tables":grid_backend_tables,
        "constructor_windows":grid_backend_ctor,"checks":[{"rva":hex(a),"instruction":v} for a,v in grid_backend_checks],
        "static_c_layout":{"island_child_descriptor":0xe7620,"island_child_raw_offset":0x22f3f0,
            "layer0":{"descriptor":0xe7690,"raw_offset":0x22f3f0,"bitmap_descriptor":0xe7740},
            "layer1":{"descriptor":0xe7700,"raw_offset":0x29b3f0,"bitmap_descriptor":0xff1b0},
            "descriptor_base_member":8,"descriptor_offset_member":16,"protection_member":0x28,
            "layer_bytes_candidate":0x6c000,"bitmap_bytes":0x1b00,"item_bytes":8},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Constructor-relative raw offsets refer to replacement descriptor creation; not a validated live pointer formula. Grid dimensions/index vmethods captured for next review, not assumed. Null root may return offset-only value. No network arrival or host identity proof."}
    (out/"arrival_mainfield_grid_backend.json").write_text(json.dumps(grid_backend_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAINFIELD_GRID_BACKEND",json.dumps({"layers":2,"instruction_checks":len(grid_backend_checks),
        "table_relocations":sum(len(v["methods"]) for v in grid_backend_tables),
        "constructor_windows":len(grid_backend_ctor),"runtime_verified":False}))
    # Exact grid dimensions and address arithmetic, plus common constructor reuse.
    geometry_specs=((0x261157c,"00248052c0035fd6"),(0x2611584,"00188052c0035fd6"),
        (0x261158c,"080840f9091880522908091b00cd298bc0035fd6"))
    geometry_methods=[]
    for a,h in geometry_specs:
        if matched(a,len(bytes.fromhex(h)))!=bytes.fromhex(h):
            raise ValueError("MainField geometry opcode drift "+hex(a))
        geometry_methods.append({"rva":hex(a),"bytes":h,"instructions":window(a,len(bytes.fromhex(h)))})
    # Enumerate the bounded domain rather than extrapolating from storage capacity.
    width,height,stride=0x120,0xc0,8
    offsets={stride*(x*height+y) for x in range(width) for y in range(height)}
    if len(offsets)!=width*height or min(offsets)!=0 or max(offsets)!=0x6bff8 or len(offsets)*stride!=0x6c000:
        raise ValueError("MainField grid geometry inconsistent")
    common_constructor_calls=[]
    for n,a,size in (("ordinary_storage_constructor",0x25f9460,0x42b0),
                     ("replacement_storage_constructor",0x25fd710,0x980)):
        edges=[]
        for i in ins(a,size):
            if i.mnemonic!="bl":continue
            if branch_target(int.from_bytes(i.bytes,"little"),i.address)==0x260c0d4:
                edges.append({"site_rva":hex(i.address),"window":window(i.address-0x34,0x50)})
        if not edges:raise ValueError("common constructor call missing "+n)
        common_constructor_calls.append({"name":n,"edges":edges})
    geometry_report={"schema":"acnh303-mainfield-grid-geometry-v1","methods":geometry_methods,
        "width":width,"height":height,"record_size":stride,"cells_per_layer":len(offsets),
        "bytes_per_layer":len(offsets)*stride,"index_order":"x*height+y",
        "offset_expression":"descriptor relative member + signed32(x*192+y)*8",
        "sample_offsets":[{"x":x,"y":y,"byte_offset":stride*(x*height+y)}
            for x,y in ((0,0),(0,1),(1,0),(287,0),(287,191))],
        "common_constructor_calls":common_constructor_calls,
        "static_c_constructor_layout":{"ordinary":{"common_child_offset":0x70,"raw_child_bias":0x110,
            "raw_layer_offsets":[0x22f500,0x29b500],"allocation_size":0x9b0e90},
            "replacement":{"common_child_offset":0,"raw_child_bias":0,
            "raw_layer_offsets":[0x22f3f0,0x29b3f0],"allocation_size":0x5b3c40}},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Exact geometry opcodes and bounded domain bijection. Ordinary constructor bias and raw offsets derived from decompiled constructor; call-site instruction windows require review for argument provenance. No live pointer use, no remote receive or target identity proof."}
    (out/"arrival_mainfield_grid_geometry.json").write_text(json.dumps(geometry_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAINFIELD_GRID_GEOMETRY",json.dumps({"methods":len(geometry_methods),
        "cells":len(offsets),"bytes_per_layer":len(offsets)*stride,
        "constructor_paths":len(common_constructor_calls),"runtime_verified":False}))
    # Join lifecycle: preparation, copy, peer synchronization and activation are distinct.
    replacement_lifecycle_opcodes=((0x2625fd0,"00888752600ba072c0035fd6"),
        (0x2625fdc,"00800091c0035fd6"),(0x2625fe4,"00800091c0035fd6"))
    for a,h in replacement_lifecycle_opcodes:
        if matched(a,len(bytes.fromhex(h)))!=bytes.fromhex(h):
            raise ValueError("replacement copy descriptor drift "+hex(a))
    lifecycle_checks=((0x1c61548,"ldrb w8, [x8, x9]"),
        (0x1c6154c,"mov w9, #6"),(0x1c61550,"bics wzr, w9, w8"),
        (0x1c6156c,"str wzr, [x19, #0x3d0]"),(0x1c61668,"mov w8, #0x2d"),
        (0x1c6166c,"mov w0, #2"),(0x1c61670,"str x8, [x19, #0x3e8]"),
        (0x1c618ac,"strb w8, [x20, #0x50c]"),(0x1c618e0,"mov w8, #1"),
        (0x1c618e4,"str w8, [x20, #0x508]"),(0x1c5ff08,"bl #0x1c507dc"),
        (0x1c601f4,"ldrb w13, [x13, #0x40]"),(0x1c60a78,"bl #0x1cb1df0"),
        (0x1c60aa8,"ldr w8, [x8, #0xf08]"),(0x1c60aec,"bl #0x1c50b20"),
        (0x1c637b8,"orr w9, w9, #2"),(0x1c637bc,"strb w9, [x8, #0x453]"),
        (0x1c59094,"bl #0x25f5030"),(0x1c5909c,"strb w8, [x19, #0xab7]"),
        (0x25f5058,"ldp x21, x22, [x0, #8]"),(0x25f5064,"b.eq #0x25f50b8"),
        (0x25f5084,"bl #0x3f04470"),(0x25f50bc,"orr w8, w8, #1"),
        (0x25f50c0,"strb w8, [x19, #0x453]"),(0x1c597d0,"ldr x8, [x8, #0x20]"))
    for a,expected in lifecycle_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:
            raise ValueError("replacement lifecycle instruction drift "+hex(a))
    lifecycle_targets={0x25f5030:"copy_activate",0x2603290:"allocation_dispatch",
        0x25fd710:"replacement_allocate",0x25fdf90:"replacement_destroy",
        0x26052b0:"all_backend_cleanup",0x1c507dc:"player_transfer_registration",
        0x1c50b20:"peer_ack_check"}
    lifecycle_xrefs={name:[] for name in lifecycle_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in lifecycle_targets:
            lifecycle_xrefs[lifecycle_targets[t]].append({"site_rva":hex(a),"target_rva":hex(t),
                "window":window(a-0x10,0x24)})
    for n,a in (("copy_activate",0x1c59094),("player_transfer_registration",0x1c5ff08),("peer_ack_check",0x1c60aec)):
        if not any(q["site_rva"]==hex(a) for q in lifecycle_xrefs[n]):
            raise ValueError("replacement xref positive control missing "+n)
    lifecycle_focus=[]
    for n,a,size in (("normal_prepare_poll",0x1c614b8,0x434),("prepare_thread_gate",0x2603140,0x150),
        ("allocation_dispatch_head",0x2603290,0x120),("allocation_dispatch_tail",0x2605218,0x98),
        ("cleanup",0x26052b0,0x290),("shared_player_transfer_start",0x1c5fe94,0x2d0),
        ("shared_player_transfer_poll",0x1c60164,0x3c0),("register_player_buffer",0x1c507dc,0x18c),
        ("ack_start",0x1c60a20,0x68),("ack_poll",0x1c60a88,0x80),("ack_predicate",0x1c50b20,0x108),
        ("alternate_bit1",0x1c6379c,0x2c),("copy_activate",0x25f5030,0xf0),
        ("join_copy_start",0x1c58ff4,0xac),("join_copy_poll",0x1c597c4,0x34)):
        lifecycle_focus.append({"name":n,"rva":hex(a),"window":window(a,size)})
    lifecycle_report={"schema":"acnh303-replacement-lifecycle-v1","copy_size":0x5b3c40,
        "copy_list_offset":0x20,"copy_descriptor_opcodes":[{"rva":hex(a),"bytes":h} for a,h in replacement_lifecycle_opcodes],
        "instruction_checks":[{"rva":hex(a),"instruction":v} for a,v in lifecycle_checks],
        "direct_xrefs":lifecycle_xrefs,"focus":lifecycle_focus,
        "semantics":{"request_mask_offset":0x508,"allocation_status_offset":0x50c,
            "allocation_success_mask":2,"allocation_failure_mask":1,"request_completion_mask":4,
            "active_selector_bit":0,"alternate_mode_bit":1,"copy_step_marker":0xab7,
            "player_transfer_length":0x37ad0},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Allocation/ack/copy stages do not prove full map network receive. Direct B/BL xrefs are not indirect dispatch coverage. Copy activation bit is set even if copying is skipped. Status masks inferred from native allocation code; no runtime owner or freshness proof."}
    (out/"arrival_replacement_lifecycle.json").write_text(json.dumps(lifecycle_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_REPLACEMENT_LIFECYCLE",json.dumps({"opcodes":len(replacement_lifecycle_opcodes),
        "instruction_checks":len(lifecycle_checks),"direct_calls":{k:len(v) for k,v in lifecycle_xrefs.items()},
        "windows":len(lifecycle_focus),"runtime_verified":False}))
    # Distinguish common-map payload candidates from player transfer registration.
    payload_copy_sites=((0x1c59094,"e76f2694"),(0x1c5d73c,"3d5e2694"),(0x1c94d3c,"bd802594"))
    for a,h in payload_copy_sites:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("replacement copy caller drift "+hex(a))
    for a,h in ((0x1c5909c,"68de2a39"),(0x1c5d744,"68de2a39"),(0x1c94d4c,"68b20439")):
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("copy marker drift "+hex(a))
    payload_targets={0x1c50650:"player_register_ff00",0x1c507dc:"player_register_ff06",
        0x1c50968:"player_register_04",0x25eef60:"player_storage_lookup",
        0x1c4f530:"selected_player_metadata",0x1c97670:"resident_metadata",
        0x1cb1df0:"message_send",0x25f5030:"replacement_copy"}
    payload_calls={v:[] for v in payload_targets.values()}
    # Recover exact adjacent MOVZ/MOVK constants; nonadjacent and data-loaded values remain outside coverage.
    payload_sizes={0x5b3c40:"common_map",0x37ad0:"player",0x9b0e90:"ordinary",
                   0x6c000:"item_layer",0x14c618:"cloud_large"}
    size_hits={v:[] for v in payload_sizes.values()}
    previous=None
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+off*4
        if w&0x7c000000==0x14000000:
            t=branch_target(w,a)
            if t in payload_targets:payload_calls[payload_targets[t]].append(hex(a))
        # sf-independent move-wide forms; MOVZ establishes all bits, MOVK overwrites one halfword.
        op=w&0x7f800000
        rd=w&31;hw=(w>>21)&3;imm=(w>>5)&0xffff;sf=(w>>31)&1
        current=None
        if op==0x52800000 and (sf or hw<2):
            current=(rd,sf,imm<<(16*hw),a)
        elif op==0x72800000 and previous is not None and previous[:2]==(rd,sf) and (sf or hw<2):
            old=previous[2];mask=0xffff<<(16*hw)
            current=(rd,sf,(old&~mask)|(imm<<(16*hw)),previous[3])
        if current is not None and current[2] in payload_sizes:
            size_hits[payload_sizes[current[2]]].append({"start_rva":hex(current[3]),"end_rva":hex(a),
                "register":("x" if sf else "w")+str(rd),"value":hex(current[2]),
                "window":window(current[3]-0x18,a-current[3]+0x44)})
        previous=current
    if set(payload_calls["replacement_copy"])!={hex(a) for a,_ in payload_copy_sites}:
        raise ValueError("replacement copy caller set drift")
    if not any(q["start_rva"]=="0x2625fd0" for q in size_hits["common_map"]):
        raise ValueError("payload size scan positive control missing")
    payload_focus=[]
    for n,a,size in (("copy_site_join",0x1c59070,0x80),("copy_site_other_flow",0x1c5d6e0,0x1c0),
        ("copy_site_other_context",0x1c94ce0,0x200),("resident_metadata",0x1c97670,0x200),
        ("player_register_ff00",0x1c50650,0x18c),("player_register_ff06",0x1c507dc,0x18c),
        ("player_register_04",0x1c50968,0x1b8),("selected_player_metadata",0x1c4f530,0x520),
        ("player_transfer_init",0x1c407f0,0x1200),("player_storage_lookup",0x25eef60,0x110),
        ("join_step5_start",0x1c58628,0x34),("join_step5_poll",0x1c5865c,8)):
        payload_focus.append({"name":n,"rva":hex(a),"window":window(a,size)})
    payload_report={"schema":"acnh303-network-payload-candidates-v1","copy_sites":[hex(a) for a,_ in payload_copy_sites],
        "direct_calls":payload_calls,"size_candidates":size_hits,"focus":payload_focus,
        "static_c_registration":{"record_rva":0x526d3b8,"record_stride":0x68,"length":0x37ad0,
            "variants":["ff00","ff06","04+argument"],"buffer_member":8,"length_member":16,
            "registration_flag":0x38},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Adjacent move-wide constant scan only; no register-use, CFG or receiver proof. Candidate size occurrences are not network writers. Player registration source/destination direction and full-map receive remain unresolved. No game invocation or live data collection."}
    (out/"arrival_network_payload_candidates.json").write_text(json.dumps(payload_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_NETWORK_PAYLOAD_CANDIDATES",json.dumps({"copy_sites":len(payload_copy_sites),
        "direct_calls":{k:len(v) for k,v in payload_calls.items()},
        "size_candidates":{k:len(v) for k,v in size_hits.items()},"windows":len(payload_focus),"runtime_verified":False}))
    # Common-map transfer callback tables registered by the network-session constructor.
    map_callback_specs=((0x4959618,0x3f8,8,(0x1c80574,0x1c50c38,0x1b84eb8,0x1c807cc,
        0x1b84ec8,0x1c80838,0x1c8086c,0x1c808b8,0x1c808bc,0x1c808ec,
        0x1c50308,0x1c50cdc,0x1c5033c,0x1c5036c,0x1c50378,0x1c503a0,0x1c50ce8,0x1c50cec)),
        (0x49596b8,0x478,0xa8,(0x1c80574,0x1c50cf0,0x1b84eb8,0x1c807cc,
        0x1b84ec8,0x1c80838,0x1c8086c,0x1c808b8,0x1c808bc,0x1c808ec,
        0x1c5042c,0x1c50cdc,0x1c50468,0x1c504a8,0x1c5052c,0x1c50554,0x1c50ce8,0x1c50cec)))
    callback_tables=[]
    for ap,member,regslot,targets in map_callback_specs:
        entries=[]
        for i,t in enumerate(targets):
            if ptr(ap+8*i)!=t:raise ValueError("map callback relocation drift "+hex(ap+8*i))
            entries.append({"offset":hex(i*8),"target_rva":hex(t),"window":window(t,0x100)})
        callback_tables.append({"address_point":hex(ap),"session_member":hex(member),"registry_member":hex(regslot),"entries":entries})
    if ptr(0x4ac1060)!=0x5253640:raise ValueError("transfer registry GOT drift")
    if matched(0x1c5036c,12)!=bytes.fromhex("00888752600ba072c0035fd6"):
        raise ValueError("common map size callback opcode drift")
    map_candidate_groups={
        "descriptor_range_notifications":[0x990964,0xbb59d4,0xcc3dd0,0x1c61f2c,0x271a05c,0x271a4cc,0x29dd4f0],
        "network_context_needs_argument_trace":[0x1c45ca0],
        "size_getters":[0x1c5036c,0x260cd18,0x2625fd0],
        "copy_calls":[0x1c8ea64,0x1c91928,0x2635b38],
        "allocation_candidates":[0x25be8a8,0x25bebbc,0x25fd7c8],
        "hash_or_init_context_candidates":[0x25bea38,0x25bed48],
        "initialization_candidates":[0x25f8a20,0x25f8b18,0x25f9f70,0x25fa094,0x2737ba8,0x2737fc8],
        "murmur3_hash_calls":[0x266b2e0,0x266b990,0x2735590,0x27359b4],
        "loop_context_candidates":[0x271a4f4,0x271b92c]}
    classified=[a for group in map_candidate_groups.values() for a in group]
    actual_candidates={int(q["start_rva"],16) for q in size_hits["common_map"]}
    if len(classified)!=31 or set(classified)!=actual_candidates:raise ValueError("map candidate classification drift")
    map_copy_checks=((0x1c8ea74,"7fd68994"),(0x1c91934,"cfca8994"),(0x2635b54,"473a6394"),
        (0x1c61f40,"00013fd6"),(0x1c50390,"60a201a9"))
    for a,h in map_copy_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("map transfer anchor drift "+hex(a))
    map_callback_focus=[]
    for n,a,size in (("session_constructor",0x1c41828,0x1100),
        ("network_manager_constructor",0x1cbc4e8,0x230),
        ("ordinary_callback_methods",0x1c50308,0x124),
        ("alternate_callback_methods",0x1c5042c,0x224),
        ("registry_unregister",0x1b82cb0,0x200),
        ("callback_size_check",0x1c807cc,0x6c),
        ("callback_buffer_dispatch",0x1c80838,0x34),
        ("callback_finish_dispatch",0x1c8086c,0x4c),
        ("network_size_candidate",0x1c45c60,0x260),
        ("join_range_notification",0x1c61e80,0x240),
        ("full_copy_candidate_a",0x1c8e9e0,0x180),
        ("full_copy_candidate_b",0x1c91880,0x200),
        ("full_copy_candidate_c",0x2635a80,0x240),
        ("hash_function",0x5f6900,0x180)):
        map_callback_focus.append({"name":n,"rva":hex(a),"window":window(a,size)})
    map_callback_report={"schema":"acnh303-map-transfer-callback-v1","tables":callback_tables,
        "registry_got":"0x4ac1060","registry_root":"0x5253640",
        "map_size_callback":{"rva":"0x1c5036c","size":0x5b3c40},
        "size_candidate_groups":{k:[hex(a) for a in v] for k,v in map_candidate_groups.items()},
        "anchor_checks":[{"rva":hex(a),"bytes":h} for a,h in map_copy_checks],
        "focus":map_callback_focus,"runtime_verified":False,"production_eligible":False,
        "limits":"Classifications are window-local candidates, not distinct functions. Constructor C proves registry membership; full callback dataflow and peer/epoch binding remain unproven. Do not interpret a completion byte as arrival by itself."}
    (out/"arrival_map_transfer_callback.json").write_text(json.dumps(map_callback_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAP_TRANSFER_CALLBACK",json.dumps({"tables":len(callback_tables),
        "relocations":sum(len(v["entries"]) for v in callback_tables),"size_candidates":len(classified),
        "anchor_checks":len(map_copy_checks),"windows":len(map_callback_focus),"runtime_verified":False}))
    # Prove the static receive-buffer / replacement-copy-source relationship.
    receive_binding_checks=((0x1c5033c,"adrp x8, #0x5474000"),(0x1c50340,"add x8, x8, #0x40"),
        (0x1c50344,"ldr x8, [x8]"),(0x1c50348,"ldr x8, [x8, #0x10]"),
        (0x1c5034c,"cbz x8, #0x1c50364"),(0x1c50350,"ldr x0, [x8, #0x130]"),
        (0x1c50354,"cbz x0, #0x1c50364"),(0x1c50358,"ldr x8, [x0]"),
        (0x1c5035c,"ldr x1, [x8, #0x10]"),(0x1c50360,"br x1"),
        (0x1c50364,"mov x0, xzr"),(0x2625c18,"ldr x0, [x0, #0x10]"),
        (0x25fda94,"ldp x8, x9, [x20, #0x10]"),(0x25fda98,"str x0, [x20, #0x38]"),
        (0x25fda9c,"stp x8, x9, [x0, #8]"),(0x25f5058,"ldp x21, x22, [x0, #8]"),
        (0x25f507c,"mov x0, x22"),(0x25f5080,"mov x1, x21"),
        (0x25f5084,"bl #0x3f04470"),(0x1c50390,"stp x0, x8, [x19, #0x18]"),
        (0x1c503b0,"bl #0x3f030c0"),(0x1c503d8,"sub x8, x0, x8"),
        (0x1c5041c,"str x8, [x19, #0x20]"),
        (0x1c50448,"bl #0x25ef2cc"),(0x1c50484,"bl #0x25ef2cc"),
        (0x1c45cfc,"csel w20, w9, w20, ne"),(0x1c45e58,"add w8, w20, w9"),
        (0x1c45e5c,"ucvtf s0, w8"),(0x1c45e7c,"str s1, [x19, #0x778]"),
        (0x1c45e8c,"str s0, [x19, #0x780]"),(0x1c45e94,"str s0, [x19, #0x77c]"))
    for a,expected in receive_binding_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"]!=expected:
            raise ValueError("receive binding instruction drift "+hex(a))
    receive_relocations=((0x4959678,0x1c5033c),(0x4959690,0x1c503a0),(0x4959698,0x1c50ce8),
        (0x498a740,0x2625c18),(0x498a770,0x2625c48))
    for a,t in receive_relocations:
        if ptr(a)!=t:raise ValueError("receive binding relocation drift "+hex(a))
    receive_focus=[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
        ("ordinary_send_buffer",0x1c50308,0x34),("replacement_receive_buffer",0x1c5033c,0x30),
        ("transfer_start_timer",0x1c50378,0x28),("transfer_finish_timer",0x1c503a0,0x8c),
        ("replacement_getter",0x2625c18,8),("copy_descriptor_constructor_binding",0x25fda94,0xc),
        ("replacement_copy",0x25f5030,0xcc),("alternate_backend_callbacks",0x1c5042c,0x100),
        ("weighted_progress_calculation",0x1c45ca0,0x204),("join_completion_poll",0x1c5ec00,0x180))]
    receive_report={"schema":"acnh303-map-receive-binding-v1",
        "checks":[{"rva":hex(a),"instruction":v} for a,v in receive_binding_checks],
        "relocations":[{"slot":hex(a),"target":hex(t)} for a,t in receive_relocations],
        "focus":receive_focus,"static_relation":{"callback_buffer_member":0x10,
            "backend_storage_slot":0x130,"copy_descriptor_member":0x38,
            "copy_source_member":8,"copy_destination_member":16,
            "constructor_source_backend_member":0x10,"constructor_destination_backend_member":0x18,
            "copy_size":0x5b3c40,"timer_start_member":0x18,"timer_elapsed_member":0x20},
        "runtime_verified":False,"production_eligible":False,
        "limits":"At construction receive buffer and copy source share the primary allocation; equality over live lifetime is not proven. Send completion callback measures elapsed time; receive completion hook is RET, not an integrity check. Exact-size validation and success notification are separate from writer/dispatcher, remote owner, and session freshness. No live network or memory actions."}
    (out/"arrival_map_receive_binding.json").write_text(json.dumps(receive_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAP_RECEIVE_BINDING",json.dumps({"instruction_checks":len(receive_binding_checks),
        "relocations":len(receive_relocations),"windows":len(receive_focus),"runtime_verified":False}))
    # Separate send and receive notification, and inventory direct reset callers.
    transfer_lifecycle_checks=((0x1c419cc,"7f361039"),(0x1c41aac,"7f361239"),
        (0x1c61c54,"084540f9"),(0x1c61c60,"7f0604b9"),(0x1c61c64,"7f361039"),
        (0x1c61d38,"7fde2a39"),(0x1c61d18,"094d1139"),
        (0x1c8089c,"084140f9"),(0x1c808a8,"68560039"),
        (0x1c808d0,"083940f9"),(0x1c808dc,"684e0039"),
        (0x1c8091c,"083d40f9"),(0x1c80928,"68520039"),(0x1c8092c,"7f260079"),
        (0x1c5e150,"1f301039"),(0x1c5e1a8,"dc99fc97"),(0x1c5e1b4,"68160879"),
        (0x1c634b0,"1f301239"),(0x1c6350c,"0385fc97"),(0x1c63518,"68160979"),
        (0x1c50ce8,"c0035fd6"),(0x1c50cec,"c0035fd6"))
    for a,h in transfer_lifecycle_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("transfer lifecycle opcode drift "+hex(a))
    transfer_targets={0x1c61c38:"ordinary_reset",0x1c805dc:"send_schedule",
        0x1b84918:"registry_send_request",0x1c8086c:"receive_finish",0x1c808ec:"send_finish"}
    transfer_calls={v:[] for v in transfer_targets.values()}
    reset_store_candidates=[]
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+4*off
        if w&0x7c000000==0x14000000:
            t=branch_target(w,a)
            if t in transfer_targets:transfer_calls[transfer_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
        if w&0xffc00000==0x39000000 and ((w>>10)&0xfff) in (0x40d,0x48d):
            reset_store_candidates.append({"rva":hex(a),"member":hex((w>>10)&0xfff),
                "source_register":w&31,"base_register":(w>>5)&31,"window":window(a-0x10,0x24)})
    for a in (0x1c419cc,0x1c41aac,0x1c61c64):
        if not any(q["rva"]==hex(a) and q["source_register"]==31 for q in reset_store_candidates):
            raise ValueError("reset scan positive control missing "+hex(a))
    transfer_focus=[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
        ("ordinary_reset",0x1c61c38,0x300),("send_start_ordinary",0x1c5e12c,0x90),
        ("send_start_auxiliary",0x1c63498,0x94),("send_schedule",0x1c805dc,0x1f0),
        ("registry_send_request",0x1b84918,0x340),("registry_constructor",0x1b8311c,0xd8),
        ("receive_finish",0x1c8086c,0x4c),("send_begin",0x1c808bc,0x30),
        ("send_finish",0x1c808ec,0x50),("ordinary_join_receive_poll",0x1c5ec00,0x180))]
    transfer_lifecycle_report={"schema":"acnh303-map-transfer-lifecycle-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in transfer_lifecycle_checks],
        "direct_calls":transfer_calls,"reset_store_candidates":reset_store_candidates,"focus":transfer_focus,
        "corrected_callback_slots":{"send_start":0x70,"send_finish":0x78,"receive_finish":0x80,"reset_hook":0x88},
        "flags":{"send_request_pending":0x12,"send_started":0x13,"send_done":0x14,"receive_done":0x15},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Reset confirmed in constructor and one cleanup path, not yet every new join. Offset stores include unrelated types. Send and receive finish directions inferred from send request and buffer methods; no actual chunk dispatcher or epoch proof."}
    (out/"arrival_map_transfer_lifecycle.json").write_text(json.dumps(transfer_lifecycle_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAP_TRANSFER_LIFECYCLE",json.dumps({"checks":len(transfer_lifecycle_checks),
        "direct_calls":{k:len(v) for k,v in transfer_calls.items()},"reset_candidates":len(reset_store_candidates),
        "windows":len(transfer_focus),"runtime_verified":False}))
    # Cross-check reset ownership against the original step tables, not direct-call counts.
    reset_flow_specs=(("ordinary_leave",0x4956a28,12,0x1c61c38,0x1c61dd8),
        ("ordinary_rollback",0x49584a8,7,0x1c5d5a4,0x1c5d668),
        ("mode3_rollback",0x49586c8,5,0x1c5d5a4,0x1c5d668),
        ("ordinary_join_receive_poll",0x49559c8,8,0x1c5ebfc,0x1c5ec00),
        ("ordinary_rollback_receive_poll",0x49584a8,9,0x1c5ebfc,0x1c5ec00))
    reset_flows=[]
    for name,base,index,first,second in reset_flow_specs:
        a=base+index*32
        if ptr(a)!=first or ptr(a+16)!=second or matched(a+8,8)!=bytes(8) or matched(a+24,8)!=bytes(8):
            raise ValueError("reset flow descriptor drift "+name)
        reset_flows.append({"flow":name,"table":hex(base),"index":index,"record_rva":hex(a),
            "start_rva":hex(first),"poll_rva":hex(second)})
    reset_positive=((0x1c5d5bc,"084540f9"),(0x1c5d5c0,"00013fd6"),(0x1c5d5c8,"7f0604b9"),
        (0x1c5d5cc,"7f361039"),(0x1c5d638,"25622694"),(0x1c5d648,"68da2a39"),
        (0x1c5d658,"40260094"),(0x1c5d668,"08904939"),(0x1c61c60,"7f0604b9"),
        (0x1c61c64,"7f361039"),(0x1c5ec00,"08345039"),(0x1c5ec04,"e8080034"),
        (0x1c5ec2c,"009940f9"),(0x1c5ec40,"c00600b4"))
    for a,h in reset_positive:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("reset provenance opcode drift "+hex(a))
    reset_ref_targets={0x1c61c38:"leave_reset",0x1c5d5a4:"rollback_reset",0x1c5ec00:"receive_poll",
        0x1b833f0:"streaming_callback_a",0x1b83c40:"streaming_callback_b"}
    reset_references={n:[] for n in reset_ref_targets.values()}
    for a in sorted(rel):
        rr=rel[a];t=rr.get("addend")
        if t not in reset_ref_targets or ptr(a)!=t:continue
        reset_references[reset_ref_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    for n,base,index,first,second in reset_flow_specs:
        a=base+32*index
        for slot,t in ((a,first),(a+16,second)):
            if t in reset_ref_targets and not any(v["slot_rva"]==hex(slot) for v in reset_references[reset_ref_targets[t]]):
                raise ValueError("reset relocation inventory missing "+n)
    # Classify only the observed immediate-offset candidates. Non-immediate and alias stores are outside coverage.
    classified_reset={0x1c419cc:"session_constructor",0x1c41aac:"auxiliary_constructor",
        0x1c5d5cc:"rollback_clear",0x1c61c64:"leave_clear",
        0x1b075ac:"stack_local",0x1b075fc:"stack_local",0x1b0796c:"stack_local",0x1b079bc:"stack_local",
        0x2068bbc:"page_relative_global",0x1658270:"unresolved_receiver",0x3b01314:"unresolved_receiver"}
    if {int(q["rva"],16) for q in reset_store_candidates}!=set(classified_reset):
        raise ValueError("reset candidate set drift")
    reset_focus=[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
        ("normal_leave_reset",0x1c61c38,0x1a0),("normal_leave_poll",0x1c61dd8,0x7c),
        ("rollback_reset",0x1c5d5a4,0xc4),("rollback_reset_poll",0x1c5d668,0x38),
        ("aux_leave_step9",0x1c63a04,0x60),("aux_leave_step10",0x1c63a64,0xc8),
        ("streaming_registry_init",0x1b831f4,0x1fc),("streaming_callback_a",0x1b833f0,0x850),
        ("streaming_callback_b",0x1b83c40,0x984),("streaming_cancel",0x1b845c4,0x354),
        ("streaming_cancel_caller",0x1b894a0,0x400))]
    reset_report={"schema":"acnh303-map-reset-provenance-v1","flows":reset_flows,
        "checks":[{"rva":hex(a),"bytes":h} for a,h in reset_positive],
        "relocation_references":reset_references,
        "classified_immediate_stores":[dict(q,classification=classified_reset[int(q["rva"],16)]) for q in reset_store_candidates],
        "focus":reset_focus,"registry_c_evidence":{"original_name":"AppStreamingBroadcast","size":0x1d0,
            "root_rva":0x5253640,"constructor_rva":0x1b831f4,"cancel_rva":0x1b845c4,
            "receive_busy_member":1,"receive_id_member":2,"send_state_member":0xc0,"send_id_member":0xc4,
            "callback_members":[0x130,0x190],"callback_targets":[0x1b833f0,0x1b83c40]},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Step membership verifies indirect reset ownership, not mandatory execution on every new join. Registry cancellation C evidence passes failure=0 to finish callbacks; receive dispatcher bodies remain bounded candidates. No session freshness or live owner assertion."}
    (out/"arrival_map_reset_provenance.json").write_text(json.dumps(reset_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAP_RESET_PROVENANCE",json.dumps({"flows":len(reset_flows),"descriptor_relocations":len(reset_flows)*2,
        "checks":len(reset_positive),"store_candidates":len(classified_reset),
        "references":{k:len(v) for k,v in reset_references.items()},"windows":len(reset_focus),"runtime_verified":False}))
    # Movement source and update gate candidates. Restrict to a documented
    # player-method region, not a claim about all receivers or all writes.
    movement_specs=(("move_business",0x2318a58,0x1700),("wait_business",0x226af00,0x800),
        ("local_handle_getter",0x242cb54,0x100),("local_handle_compare",0x2224acc,0x200),
        ("handle_owner_init",0x2414a24,0x800),("bit4_consumer",0x221bde0,0x180))
    movement_focus=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in movement_specs]
    if not any(x["instruction"]=="ldr w8, [x0, #0x178]" for x in movement_focus[0]["window"][:1]):
        raise ValueError("movement gate positive control drift")
    watched=(("business_gate",0x178,4),("behavior_flags",0x17cc,4),
             ("movement_source",0x12f8,1),("movement_vector",0xeec,8),
             ("player_index",0x1ee8,1))
    move_writes=[]
    for block_start in range(0x2200000,0x2400000,0x4000):
        constants={}
        for i in ins(block_start,0x4000):
            mn=i.mnemonic
            if mn in ("str","strb","strh","stur","sturb","sturh","stp","stnp"):
                mem=next((o for o in i.operands if o.type==ARM64_OP_MEM),None)
                if mem is not None and idx(i,mem.mem.base) is not None:
                    off=mem.mem.disp;index=idx(i,mem.mem.index) if mem.mem.index else None;valid=True
                    if mem.mem.index:
                        if index not in constants:valid=False
                        else:off+=constants[index]<<mem.shift.value
                    regs=[o for o in i.operands if o.type==ARM64_OP_REG]
                    if valid and regs:
                        n=i.reg_name(regs[0].reg);width={"w":4,"x":8,"s":4,"d":8,"q":16,"h":2,"b":1}.get(n[:1],0)
                        if mn in ("strb","sturb"):width=1
                        if mn in ("strh","sturh"):width=2
                        if mn in ("stp","stnp"):width*=2
                        fields=[name for name,base,length in watched if width and off<base+length and off+width>base]
                        if fields:
                            move_writes.append({**row(i),"fields":fields,"base_register":i.reg_name(mem.mem.base),
                                "resolved_offset":hex(off),"width":width,"address_form":"local_index_hint" if mem.mem.index else "immediate",
                                "receiver_verified":False,"context":window(i.address-0x18,0x30)})
            if mn in ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or mn.startswith("b."):
                constants.clear();continue
            new={}
            if mn in ("mov","movz") and len(i.operands)==2 and i.operands[0].type==ARM64_OP_REG:
                d=idx(i,i.operands[0].reg)
                if d is not None and i.operands[1].type==2:new[d]=i.operands[1].imm
            try:
                for rr in i.regs_access()[1]:constants.pop(idx(i,rr),None)
            except Exception:constants.clear()
            constants.update(new)
    movement_report={"schema":"acnh303-player-movement-candidates-v1","focus":movement_focus,
        "region_rva":["0x2200000","0x2400000"],"writer_candidates":move_writes,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Offsets and local index hints do not prove receiver type. Chunked decode and branch-local hints omit derived bases, calls, other code regions, atomics, and indirect stores. No game calls or writes."}
    (out/"arrival_player_movement_candidates.json").write_text(json.dumps(movement_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_MOVEMENT_CANDIDATES",json.dumps({"focus":len(movement_focus),
        "writer_candidates":len(move_writes),"by_field":{name:sum(name in r["fields"] for r in move_writes) for name,_,_ in watched}}))
    # Preserve actual action-gate consumers and identify candidate escapes
    # of interior input-cache addresses into calls. Not receiver proof.
    action_specs=(("action_gate_set_candidate",0x22224d8,0xb0),
        ("action_request_submit",0x977438,0x140),("action_request_probe",0x977324,0x114),
        ("action_dispatch",0x2222950,0x12a0),("action_flags_consumer",0x2223bf0,0x3d0),
        ("turn_to_move",0x231a6f4,0x380),("multi_action_consumer",0x2268cd4,0x400))
    action_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in action_specs]
    escape_seeds=0;escapes={}
    # ADD Xd,Xn,#imm is an interior-address hypothesis. A call with that
    # value in x0..x7 may read/write/copy it; do not infer direction.
    for k,(w,) in enumerate(struct.iter_unpack("<I",code[input_lo-start:input_hi-start])):
        pc=input_lo+k*4
        ad=add_imm(w)
        if not ad or not (w>>31) or ad["rd"]==31 or ad["rn"]==31:continue
        if not (0xec0<=ad["imm"]<=0xf00 or ad["imm"] in (0x12f8,0x17ac)):continue
        escape_seeds+=1
        regs={ad["rd"]:ad["imm"]}
        for i in ins(pc+4,0x60):
            if i.mnemonic in ("bl","blr"):
                args={f"x{j}":hex(v) for j,v in regs.items() if 0<=j<=7}
                if args:
                    t=branch_target(int.from_bytes(i.bytes,"little"),i.address) if i.mnemonic=="bl" else None
                    key=(pc,i.address)
                    escapes[key]={"seed_rva":hex(pc),"call_rva":hex(i.address),"target_rva":hex(t) if t is not None else None,
                        "argument_offset_hypotheses":args,"context":window(pc,i.address-pc+4),
                        "receiver_verified":False,"direction_verified":False}
                break
            if i.mnemonic in ("b","br","ret","cbz","cbnz","tbz","tbnz") or i.mnemonic.startswith("b."):break
            fw=int.from_bytes(i.bytes,"little");ai=add_imm(fw);new={}
            if ai and fw>>31 and ai["rn"] in regs and ai["rd"]!=31:
                new[ai["rd"]]=regs[ai["rn"]]+ai["imm"]
            if i.mnemonic=="mov" and len(i.operands)==2 and all(o.type==ARM64_OP_REG for o in i.operands):
                d,s=[idx(i,o.reg) for o in i.operands]
                if d is not None and s in regs and i.reg_name(i.operands[0].reg).startswith("x"):new[d]=regs[s]
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:break
            regs.update(new)
            if not regs:break
    action_report={"schema":"acnh303-player-action-cache-escapes-v1","focus":action_windows,
        "seeds":escape_seeds,"call_candidates":list(escapes.values()),
        "runtime_verified":False,"production_eligible":False,
        "limits":"Direct ADD offset hypotheses and short intra-block propagation; no receiver proof, no read/write direction proof, no cross-call analysis. No game calls or writes."}
    (out/"arrival_player_action_cache_escapes.json").write_text(json.dumps(action_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_PLAYER_ACTION_CACHE_ESCAPES",json.dumps({"windows":len(action_windows),
        "seeds":escape_seeds,"call_candidates":len(escapes)}))
    # Authenticate the actual interior input-cache constructor and update call.
    # Address arguments are proven here; receiver lifetime and HID provenance
    # remain separate research questions.
    cache_edges=[]
    for name,seed,call,target in (("initialize",0x220d388,0x220d390,0x24695a4),
                                  ("update",0x2217504,0x2217520,0x2461f30)):
        b=matched(seed,4);cb=matched(call,4)
        if b!=bytes.fromhex("60023b91") or cb is None or branch_target(int.from_bytes(cb,"little"),call)!=target:
            raise ValueError("input cache edge drift "+name)
        cache_edges.append({"name":name,"seed_rva":hex(seed),"call_rva":hex(call),"target_rva":hex(target),
                            "window":window(seed-0x10,call-seed+0x24)})
    if ptr(0x4ab3960)!=0x4c02f58:raise ValueError("input source root relocation drift")
    cache_specs=(("input_cache_update",0x2461f30,0x23e0),
        ("input_cache_init",0x24695a4,0x480),("input_cache_reset",0x2469d74,0x220),
        ("button_mapping",0x2464310,0x4db0),("vector_transform",0x2469a20,0x354),
        ("context_input_getter",0x2435188,0x150),("action_suppression_set",0x22224d8,0xb0))
    cache_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in cache_specs]
    cache_report={"schema":"acnh303-input-cache-subobject-v1","edges":cache_edges,
        "input_root_rva":"0x4c02f58","input_root_got_rva":"0x4ab3960",
        "cache_base_offset":"0xec0","focus":cache_windows,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded instruction windows and exact argument/call/root assertions only. C-derived field meanings and runtime owner/physical HID semantics require separate validation; no game calls or writes."}
    (out/"arrival_input_cache_subobject.json").write_text(json.dumps(cache_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_INPUT_CACHE_SUBOBJECT",json.dumps({"edges":len(cache_edges),"windows":len(cache_windows),"root":cache_report["input_root_rva"]}))
    # Physical controller association layer. The publisher and support
    # windows are static evidence; no controller input or game execution.
    controller_specs=(("root_allocate",0x8b1bb0,0xe4),("root_init",0x8b1c94,0xfc),
        ("root_destroy",0x8b1a68,0x100),("slot_publisher",0x8b3db0,0x3ec),
        ("connection_mask",0x8b3624,0x3dc),("controller_support_state",0x8b3a00,0x3b0),
        ("controller_support_applet",0x8b1d90,0x2c0),("assignment",0x8b5ec0,0x580),
        ("activity_counter",0x8b419c,0x1f4),("slot_context",0x8b56e8,0x100))
    controller_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in controller_specs]
    controller_targets={a:n for n,a,_ in controller_specs}
    controller_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4
        t=branch_target(w,a)
        if t in controller_targets:
            controller_calls.append({"site_rva":hex(a),"target_rva":hex(t),"name":controller_targets[t],
                "context":window(a-0x14,0x30)})
    controller_roots=[]
    for a in (0x4ab3960,0x4ab2648,0x4ac95e0,0x4ab4f30,0x4ab4f38,0x4ab4f40):
        t=ptr(a)
        controller_roots.append({"got_rva":hex(a),"target_rva":hex(t) if t is not None else None})
    if ptr(0x4ab3960)!=0x4c02f58:raise ValueError("input source root drift")
    controller_report={"schema":"acnh303-controller-slot-publication-v1","roots":controller_roots,
        "focus":controller_windows,"direct_edges":controller_calls,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded instruction windows and direct branches only; exact source type, virtual dispatch, original HID state sampling and action semantics not established by the scan. No game calls or writes."}
    (out/"arrival_controller_slot_publication.json").write_text(json.dumps(controller_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CONTROLLER_SLOT_PUBLICATION",json.dumps({"windows":len(controller_windows),
        "direct_edges":len(controller_calls),"roots":controller_roots}))
    # Village identity provenance: independent records and copy/compare
    # sites, not a claim that any record is the currently loaded island.
    identity_specs=(("player_vs_backend",0x2569430,0x290),
        ("backend_to_player_copy",0x275f270,0x300),
        ("backend_reset_then_sync",0x275ec20,0x650),
        ("post_save_change_sync",0x721350,0x180),
        ("raw_data_identity_compare",0x1c9669c,0x140),
        ("raw_data_identity_descriptors",0x260c0d4,0x600),
        ("session_identity_compare",0x1c4e1b0,0x570),
        ("raw_data_identity_packet",0x1c19de0,0x600),
        ("backend_identity_compare",0x25692d0,0x160))
    identity_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in identity_specs]
    if ptr(0x4ab46b0)!=0x5474040 or ptr(0x4ab4f78)!=0x54021a0:
        raise ValueError("village identity root drift")
    identity_targets={a:n for n,a,_ in identity_specs}
    identity_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4;t=branch_target(w,a)
        if t in identity_targets:
            identity_calls.append({"site_rva":hex(a),"target_rva":hex(t),"name":identity_targets[t],
                "context":window(a-0x18,0x38)})
    identity_report={"schema":"acnh303-village-identity-provenance-v1",
        "roots":{"save_data_manager_rva":"0x5474040","player_data_root_rva":"0x54021a0"},
        "focus":identity_windows,"direct_edges":identity_calls,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded raw windows and direct calls; C-derived copy/compare interpretations require separate review. Do not treat a player snapshot or backend identity as current map ownership. No game calls or writes."}
    (out/"arrival_village_identity_provenance.json").write_text(json.dumps(identity_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_VILLAGE_IDENTITY_PROVENANCE",json.dumps({"windows":len(identity_windows),
        "direct_edges":len(identity_calls)}))
    # Session comparison block provenance: verify original writer and
    # caller edges without reproducing cryptographic material or deriving
    # identifiers. This block is not a unique map identity.
    session_block_specs=(("session_init",0x1c41828,0x300),
        ("session_block_writer",0x1c4f8e4,0xb0),
        ("session_block_compare",0x1c4e1b0,0x570),
        ("message_dispatch",0x1c651dc,0x600),
        ("identity_packet_caller",0x1cd9ec4,0x500))
    session_block_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in session_block_specs]
    session_targets={0x1c4f8e4:"writer",0x1c4e1b0:"compare",0x1c19de0:"identity_packet"}
    session_edges=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4;t=branch_target(w,a)
        if t in session_targets:
            session_edges.append({"site_rva":hex(a),"target_rva":hex(t),"name":session_targets[t],
                "context":window(a-0x10,0x28)})
    required_edges=((0x1c65598,0x1c4e1b0),(0x1cda268,0x1c19de0))
    actual_edges={(int(e["site_rva"],16),int(e["target_rva"],16)) for e in session_edges}
    if not all(e in actual_edges for e in required_edges):raise ValueError("session identity edge drift")
    if not any(branch_target(int.from_bytes(i.bytes,"little"),i.address)==0x6d1530
               for i in ins(0x1c4f8e4,0xb0)):
        raise ValueError("session block writer helper edge drift")
    session_block_report={"schema":"acnh303-session-comparison-block-v1","focus":session_block_windows,
        "direct_edges":session_edges,"verified_edges":[[hex(a),hex(b)] for a,b in required_edges],
        "record_offset":"0x748","record_size":48,"runtime_verified":False,"production_eligible":False,
        "limits":"Static call and writer windows only. Opaque comparison block is derived from a session parameter; no raw values or derivation algorithm exported. Not target island or loaded-map identity."}
    (out/"arrival_session_comparison_block.json").write_text(json.dumps(session_block_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SESSION_COMPARISON_BLOCK",json.dumps({"windows":len(session_block_windows),"direct_edges":len(session_edges),"verified_edges":len(required_edges)}))
    # Verify the eight constructor vptr stores and selected vtable slots
    # against exact addresses recovered by the preceding factory audit.
    join_specs=(
        ("EventFlowActionNetJoinSessionVillage",0x103b570,0x4852730,((0x40,0xc76a04),(0x48,0xc76bf4))),
        ("EventFlowActionNetFindSessionVillage",0x101dd24,0x4852340,((0x40,0xc73428),(0x48,0xc737e8))),
        ("EventFlowActionNetFindSessionCloudIsland",0x1018b60,0x4852280,((0x40,0xc72884),(0x48,0xc72bd4))),
        ("EventFlowActionOpenVillageList",0x1024c60,0x48542d8,((0x40,0xcf44c4),(0x48,0xcf4508))),
        ("EventFlowActionUICloudIslandDialogSelectIsland",0x1008ee0,0x485a168,((0x40,0xcf44c4),(0x48,0xcf4508))),
        ("EventFlowQueryNetIsDecidedVillage",0x106e2b8,0x4875390,((0x30,0xf6fd98),)),
        ("EventFlowQueryNetFoundVillageNum",0x105b8ac,0x4874f98,((0x30,0xf6cd38),)),
        ("EventFlowActionNetDemoLock",0x103cca4,0x4851e58,((0x40,0xc6f698),(0x48,0xc6f894))))
    join_methods=[]
    for name,site,ap,methods in join_specs:
        fs=[f for f in join_factories if f["name"]==name]
        if len(fs)!=1:raise ValueError("join factory ambiguity "+name)
        vs=[v for v in fs[0]["vtable_store_candidates"] if int(v["rva"],16)==site and int(v["address_point_candidate_va"],16)==ap+BASE]
        if len(vs)!=1:raise ValueError("join vptr drift "+name)
        for slot,target in methods:
            if ptr(ap+slot)!=target:raise ValueError("join slot drift "+name)
        join_methods.append({"name":name,"vptr_store_rva":hex(site),"vptr_rva":hex(ap),
            "methods":[{"slot":hex(slot),"rva":hex(target),"window":window(target,0x400 if name.startswith("EventFlowAction") else 0x70)} for slot,target in methods]})
    if not any(x["instruction"]=="ldrsb w0, [x20, #0x12]" for x in window(0xf6fd98,0x6c)):
        raise ValueError("selection query return drift")
    if not any(x["instruction"]=="ldr w8, [x8, #0x20]" for x in window(0xf6cd38,0x2c)):
        raise ValueError("found count query drift")
    join_roots=[{"got_rva":hex(a),"target_rva":hex(ptr(a)) if ptr(a) is not None else None} for a in (0x4ab21d0,0x4ab2230,0x4ab27d0,0x4ab32e0)]
    join_consumers=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in (
        ("selection_status_writer",0x3292528,0x90),("selected_record_consumer",0x1c95994,0x180),
        ("search_completion",0x1c543e4,0xc0),("search_result_transition",0x1c544a8,0xc0))]
    join_method_report={"schema":"acnh303-join-selection-methods-v1","methods":join_methods,
        "roots":join_roots,"consumers":join_consumers,"runtime_verified":False,"production_eligible":False,
        "limits":"Static vtable slots and bounded windows only. Shared wrapper slots do not prove identical subclass methods. Selection and join actions may mutate state. No target identity or loaded field proof."}
    (out/"arrival_join_selection_methods.json").write_text(json.dumps(join_method_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_JOIN_SELECTION_METHODS",json.dumps({"factories":len(join_methods),"slots":sum(len(x["methods"]) for x in join_methods),"roots":join_roots}))
    # Verify join request argument binding and selected search-record readers.
    # Extract bounded windows only; no live memory, network requests or values.
    selected_edges=((0xc76b7c,0x1c4c680),)
    for a,t in selected_edges:
        raw_edge=matched(a,4)
        if raw_edge is None or branch_target(int.from_bytes(raw_edge,"little"),a)!=t:
            raise ValueError("join request call drift")
    if ptr(0x4ab21d0)!=0x5258908 or ptr(0x4ab2230)!=0x5639190:
        raise ValueError("search selection root drift")
    if not any(x["instruction"]=="ldr w20, [x20, #0x90c]" for x in window(0xc76ba8,0x4c)):
        raise ValueError("selected search index drift")
    selected_specs=(("join_start",0xc76a04,0x1f0),("join_poll",0xc76bf4,0x13c),
        ("session_connect_request",0x1c4c680,0x728),("ordinary_result_reader",0x1cbe5e4,0x3a4),
        ("cloud_result_reader",0x1cbe988,0x280))
    selected_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in selected_specs]
    selected_targets={0x1cbe5e4:"ordinary_result_reader",0x1cbe988:"cloud_result_reader"}
    selected_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4;t=branch_target(w,a)
        if t in selected_targets:
            selected_calls.append({"site_rva":hex(a),"target_rva":hex(t),"name":selected_targets[t],"context":window(a-0x10,0x28)})
    selected_report={"schema":"acnh303-selected-search-record-v1","focus":selected_windows,
        "verified_edges":[[hex(a),hex(t)] for a,t in selected_edges],"reader_edges":selected_calls,
        "roots":{"search_manager":"0x5258908","selection_context_owner":"0x5639190"},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded static windows and exact original call/index/root assertions. Record schema interpretation from C exports; no live record contents, no credential or network data export; selected record not loaded map identity."}
    (out/"arrival_selected_search_record.json").write_text(json.dumps(selected_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SELECTED_SEARCH_RECORD",json.dumps({"windows":len(selected_windows),"reader_edges":len(selected_calls),"verified_edges":len(selected_edges)}))
    # Resolve per-format dispatch tables from independently identified C
    # consumers and relocation-backed original data. Do not dump search
    # payloads or infer island identity from size or opaque session fields.
    format_specs=(
        ("ordinary_reader_transform",0x495b1b0,(1,2,3,4)),
        ("cloud_reader_transform",0x495b1d8,(1,2)),
        ("cloud_common_projection",0x495b1f0,(1,2)),
        ("ordinary_common_projection",0x495b208,(1,2,3,4)),
        ("cloud_join_text_candidate",0x4959748,(1,2)),
        ("cloud_join_validation",0x4959760,(1,2)),
        ("cloud_join_classification",0x4959778,(1,2)),
        ("ordinary_join_text_candidate",0x4959790,(1,2,3,4)),
        ("ordinary_join_classification",0x49597b8,(1,2,3,4)))
    format_formations=((0x1cbe954,0x1cbe958,0x495b1b0),
        (0x1cbebb0,0x1cbebb4,0x495b1d8),(0x1c4c840,0x1c4c844,0x4959748),
        (0x1c4c920,0x1c4c924,0x4959790),(0x1c4ca9c,0x1c4caa0,0x4959760),
        (0x1c4cad0,0x1c4cad4,0x4959778),(0x1c4cbe4,0x1c4cbe8,0x49597b8))
    for site,addsite,target in format_formations:
        page_bytes=matched(site,4);add_bytes=matched(addsite,4)
        if page_bytes is None or add_bytes is None:raise ValueError("format table instruction missing")
        w=int.from_bytes(page_bytes,"little");ad=add_imm(int.from_bytes(add_bytes,"little"))
        pg=adrp_target(w,site)
        if pg is None or not ad or ad["rn"]!=(w&31) or pg+ad["imm"]!=target:
            raise ValueError("format table address drift "+hex(site))
    format_tables=[]
    for name,address,indices in format_specs:
        entries=[]
        for index in indices:
            q=address+index*8;t=ptr(q)
            if matched(q,8) is None:raise ValueError("format table mirror mismatch "+hex(q))
            resolved=t is not None and start<=t<end and t%4==0
            entries.append({"index":index,"slot_rva":hex(q),"target_rva":hex(t) if t is not None else None,
                "relocation":rel.get(q),"resolved":resolved,"window":window(t,0x180) if resolved else []})
        format_tables.append({"name":name,"table_rva":hex(address),"entries":entries})
    format_report={"schema":"acnh303-search-format-dispatch-v1","tables":format_tables,
        "format_lengths":{"ordinary":[0x108,0x110,0x128,0x130],"cloud":[0x118,0x138]},
        "verified_formations":[{"site_rva":hex(a),"add_rva":hex(b),"table_rva":hex(t)} for a,b,t in format_formations],
        "common_projection":{"rva":"0x1cbebf0","window":window(0x1cbebf0,0xcc)},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Tables are static candidates with exact address-formation controls for seven of nine tables. Used format slots require relocation resolution; bounded target windows do not prove field semantics. No live record values, identity or network operations."}
    (out/"arrival_search_format_dispatch.json").write_text(json.dumps(format_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_FORMAT_DISPATCH",json.dumps({"tables":len(format_tables),"entries":sum(len(t["entries"]) for t in format_tables),
        "resolved":sum(e["resolved"] for t in format_tables for e in t["entries"]),"formations":len(format_formations)}))
    # Pin the resolved per-format targets from the preceding original audit.
    # Class predicates are not text getters or village identity fields.
    format_expected=((0x495b1b0,(0x1cbfc40,0x1cbfdd0,0x1cbff60,0x1cc00f0)),
        (0x495b1d8,(0x1cc0280,0x1cc0400)),
        (0x495b1f0,(0x1cc0594,0x1cc05ac)),
        (0x495b208,(0x1cc06dc,0x1cc06f4,0x1cc070c,0x1cc0808)),
        (0x4959748,(0x1c50d9c,0x1c50dac)),
        (0x4959760,(0x1c50dc4,0x1c50dfc)),
        (0x4959778,(0x1c50e3c,0x1c50e44)),
        (0x4959790,(0x1c50e54,0x1c50e64,0x1c50e74,0x1c50e84)),
        (0x49597b8,(0x1c50e9c,0x1c50ea4,0x1c50eac,0x1c50eb4)))
    for table,targets in format_expected:
        for i,target in enumerate(targets,1):
            if ptr(table+8*i)!=target:raise ValueError("search format slot drift "+hex(table)+":"+str(i))
    for a,b,t in ((0x1cbec4c,0x1cbec50,0x495b1f0),(0x1cbec84,0x1cbec88,0x495b208)):
        w=int.from_bytes(matched(a,4),"little");ad=add_imm(int.from_bytes(matched(b,4),"little"))
        page=adrp_target(w,a)
        if page is None or not ad or ad["rn"]!=(w&31) or page+ad["imm"]!=t:raise ValueError("projection table formation drift")
    projection_edges=((0x1cc05a8,0x1c5188c),(0x1cc06f0,0x1c51d98),(0x1cc0708,0x1c5204c))
    for a,t in projection_edges:
        if branch_target(int.from_bytes(matched(a,4),"little"),a)!=t:raise ValueError("projection tail edge drift")
    classification=[]
    for mode,values in (("ordinary",((0x1c50e54,0x1c50e9c,0x106),(0x1c50e64,0x1c50ea4,0x106),(0x1c50e74,0x1c50eac,0x120),(0x1c50e84,0x1c50eb4,0x120))),
                        ("cloud",((0x1c50d9c,0x1c50e3c,0x106),(0x1c50dac,0x1c50e44,0x120)))):
        for j,(a,b,off) in enumerate(values,1):
            ap=[x["instruction"].strip() for x in window(a,16)]
            bp=[x["instruction"].strip() for x in window(b,8)]
            if ap!=[f"ldrb w8, [x1, #{hex(off)}]","cmp w8, #1","cset w0, eq","ret"] or bp!=[f"ldrb w0, [x1, #{hex(off)}]","ret"]:
                raise ValueError("format classification drift")
            classification.append({"mode":mode,"format":j,"source_offset":hex(off),"predicate":window(a,16),"getter":window(b,8)})
    proj_specs=(("ordinary_1",0x1c51d98,0x2b4),("ordinary_2",0x1c5204c,0x2d0),
        ("ordinary_3",0x1cc070c,0xfc),("ordinary_4",0x1cc0808,0x104),
        ("cloud_1",0x1c5188c,0x2e0),("cloud_2",0x1cc05ac,0x130))
    projection_report={"schema":"acnh303-search-projection-layout-v1","verified_slots":26,
        "verified_table_formations":9,"projection_edges":[[hex(a),hex(t)] for a,t in projection_edges],
        "classification":classification,"projection_windows":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in proj_specs],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static exact slot and small classification controls; copy layouts do not establish record field names or identity. Windows are bounded and may include neighboring instructions. No live records or network actions."}
    (out/"arrival_search_projection_layout.json").write_text(json.dumps(projection_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_PROJECTION_LAYOUT",json.dumps({"verified_slots":26,"verified_formations":9,
        "tail_edges":len(projection_edges),"classification_pairs":len(classification)}))
    # Search-result producers: separate result publication, friend-list
    # publication, allocation and invalidation from payload semantics.
    publisher_specs=(("allocate",0x1b99b00,0x160),("result_publish",0x1b99c60,0x2e0),
        ("friend_publish",0x1b99f40,0x180),("invalidate",0x1b9e150,0xb0),
        ("reset",0x1b894a0,0x190),("manager_construct",0x1b9cc70,0x1000),
        ("comparison_key_mode0",0x20a228,8),("comparison_key_mode1",0x14d6a4,8),
        ("comparison_key_mode2",0x141220,8))
    publisher_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in publisher_specs]
    for a,off in ((0x20a228,0xc),(0x14d6a4,0xa64),(0x141220,0x14)):
        actual=[x["instruction"].strip() for x in window(a,8)]
        if actual!=[f"ldr w0, [x0, #{hex(off)}]","ret"]:
            raise ValueError("search comparison getter drift "+hex(a))
    publisher_targets={a:n for n,a,_ in publisher_specs}
    publisher_edges=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4;t=branch_target(w,a)
        if t in publisher_targets:
            publisher_edges.append({"site_rva":hex(a),"target_rva":hex(t),"name":publisher_targets[t],"context":window(a-0x10,0x28)})
    publisher_report={"schema":"acnh303-search-record-publication-v1","focus":publisher_windows,
        "direct_edges":publisher_edges,"comparison_key_offsets":["0xc","0xa64","0x14"],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static bounded windows, direct references and exact getter assertions. Mode-specific comparison keys are not proven island identities. No raw search data, network calls, or game memory access."}
    (out/"arrival_search_record_publication.json").write_text(json.dumps(publisher_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_RECORD_PUBLICATION",json.dumps({"windows":len(publisher_windows),"edges":len(publisher_edges),"getter_assertions":3}))
    # Search manager is a separate 35-state FSM. Authenticate names and
    # both non-null callbacks against original bytes, not just C labels.
    search_names=("cIdle cDoneReady cError cAppError cSleep cConnect cLogIn cAsyncFriendList "
        "cFindSession cCreateSession cJoinSession cRandomSession cFindFriends cFindFriendsSession "
        "cWaitStable cFix cOpenPaticipation cCheckNSA cCheckNSAUnavailable cGetPOPID cGetPOLID "
        "cSendMessage cGetMessageHeader cReceiveMessageBody cActivateNotification cDeleteMessage "
        "cSyncBcat cModifyKeyword cRegistHomeLand cActivateWebService cReissuePassword cUploadEmot "
        "cLatestCatalogUp cCustomAction cCustomActionFull").split()
    search_pairs=(
        (0x1b9e150,0x1b9e204),(0x1b9e208,0x1b9e20c),(0x1b9e358,0x1b9e364),
        (0x1b9e46c,0x1b9e534),(0x1b9e650,0x1b9e684),(0x1b9e724,0x1b9e884),
        (0x1b9e930,0x1b9eb0c),(0x1b9ec64,0x1b9ece8),(0x1b9ee10,0x1b9eee0),
        (0x1b9f084,0x1b9f0e4),(0x1b9f1c0,0x1b9f4cc),(0x1b9f6a0,0x1b9f7d4),
        (0x1b9f900,0x1b9f948),(0x1b9fa60,0x1b9fc60),(0x1b9fd9c,0x1b9fda0),
        (0x1b9fe60,0x1b9fecc),(0x1b9ffb4,0x1ba0030),(0x1ba01dc,0x1ba04a4),
        (0x1ba0668,0x1ba07f4),(0x1ba09b4,0x1ba0aa8),(0x1ba0bd8,0x1ba0cc4),
        (0x1ba0df4,0x1ba0f24),(0x1ba1024,0x1ba10c0),(0x1ba11d0,0x1ba1280),
        (0x1ba1370,0x1ba1448),(0x1ba1500,0x1ba1590),(0x1ba18ec,0x1ba18fc),
        (0x1ba196c,0x1ba19b0),(0x1ba1a24,0x1ba1ab0),(0x1ba1b64,0x1ba1bf8),
        (0x1ba1cb0,0x1ba22cc),(0x1ba26d0,0x1ba2f48),(0x1ba31d0,0x1ba3460),
        (0x1ba3f9c,0x1ba3fa0),(0x1ba4064,0x1ba4068))
    search_code=list(ins(0x1b9cc70,0x1b9da30-0x1b9cc70))
    search_regs=[k for k,i in enumerate(search_code) if i.mnemonic=="bl" and
        branch_target(int.from_bytes(i.bytes,"little"),i.address)==0x3dbaf40]
    if len(search_regs)!=35:raise ValueError("search manager state count drift")
    search_state_rows=[]
    for k,ri in enumerate(search_regs):
        name="State::"+search_names[k]
        pre=search_code[search_regs[k-1]+1 if k else 0:ri]
        post=search_code[ri+1:search_regs[k+1] if k+1<len(search_regs) else len(search_code)]
        regs={};literal_matches=[]
        for i in pre:
            w=int.from_bytes(i.bytes,"little");a=adr_target(w,i.address);pg=adrp_target(w,i.address);ad=add_imm(w);new={}
            if a is not None:new[w&31]=a
            elif pg is not None:new[w&31]=pg
            elif ad and ad["rn"] in regs:new[ad["rd"]]=regs[ad["rn"]]+ad["imm"]
            if i.mnemonic=="stp" and i.op_str.endswith(", [sp]") and len(i.operands)==3:
                t=regs.get(idx(i,i.operands[1].reg))
                if t is not None and matched(t,len(name)+1)==name.encode("ascii")+bytes(1):
                    literal_matches.append((t,i.address))
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:regs={}
            regs.update(new)
        if len(literal_matches)!=1:raise ValueError("search name literal drift "+name)
        regs={};callbacks={};zero_third=False
        for i in post:
            w=int.from_bytes(i.bytes,"little");a=adr_target(w,i.address);new={}
            if a is not None:new[w&31]=a
            if i.mnemonic=="stp" and len(i.operands)==3 and i.operands[2].type==ARM64_OP_MEM:
                off=i.operands[2].mem.disp
                if off in (0x10,0x20) and i.reg_name(i.operands[1].reg)=="xzr":
                    t=regs.get(idx(i,i.operands[0].reg))
                    if t is not None:callbacks[off]=t
                if off==0x30 and i.reg_name(i.operands[0].reg)=="xzr" and i.reg_name(i.operands[1].reg)=="xzr":
                    zero_third=True
            try:
                for rr in i.regs_access()[1]:regs.pop(idx(i,rr),None)
            except Exception:regs={}
            regs.update(new)
        if tuple(callbacks.get(off) for off in (0x10,0x20))!=search_pairs[k] or not zero_third:
            raise ValueError("search callback drift "+name)
        search_state_rows.append({"index":k,"name":name,"name_rva":hex(literal_matches[0][0]),
            "register_rva":hex(search_code[ri].address),"callbacks":[hex(x) for x in search_pairs[k]]+[None]})
    search_publish_edges=((0x1b9f050,0x1b99c60,8),(0x1b9f9fc,0x1b99f40,12),(0x1b9fd3c,0x1b99c60,13))
    for a,t,k in search_publish_edges:
        if not(search_pairs[k][1]<=a<search_pairs[k+1][0]) or branch_target(int.from_bytes(matched(a,4),"little"),a)!=t:
            raise ValueError("search publish state edge drift")
    search_state_report={"schema":"acnh303-search-manager-state-registry-v1","states":search_state_rows,
        "non_null_callbacks":70,"null_callbacks":35,"state_offset":"0x38","fsm_offset":"0x30",
        "publication_edges":[{"state":search_names[k],"site_rva":hex(a),"target_rva":hex(t)} for a,t,k in search_publish_edges],
        "publication_windows":[{"state":search_names[k],"rva":hex(a),"window":window(a,search_pairs[k+1][0]-a)}
            for k in (8,12,13) for a in (search_pairs[k][1],)],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Original registration stores and bounded callback ranges, not runtime execution or full CFG proof. Search and friend publication do not establish loaded map ownership."}
    (out/"arrival_search_manager_state_registry.json").write_text(json.dumps(search_state_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_MANAGER_STATE_REGISTRY",json.dumps({"states":len(search_state_rows),"non_null_callbacks":70,"null_callbacks":35,"publication_edges":3}))
    # Search completion is a shared request result, not proof of arrival.
    search_completion_controls=((0x1b9f058,"str w8, [x19, #0x1cd0]"),
        (0x1b9fa28,"str w1, [x19, #0x1cd0]"),(0x1b9fd54,"str w8, [x19, #0x1cd0]"),
        (0x1b9ef44,"ldr x20, [x8, #0x3d8]"),(0x1b9efac,"ldr x1, [x20, #0x78]"),
        (0x1b9fccc,"ldr x20, [x8, #0x3d8]"),(0x1b9fce4,"ldr x1, [x20, #0x78]"))
    for a,expected in search_completion_controls:
        rows=window(a,4)
        if len(rows)!=1 or rows[0]["instruction"].strip()!=expected:
            raise ValueError("search completion control drift "+hex(a))
    completion_specs=(("shared_request_reset",0x1ba483c,0x38),
        ("custom_request_reset",0x1ba4874,0x60),("custom_full_reset",0x1ba48d4,0x60),
        ("shared_result_writer",0x1ba4fc0,0x60),("shared_result_consumer",0x1b9aed0,0x200),
        ("find_update",0x1b9eee0,0x1a4),("friend_find_update",0x1b9fc60,0x13c),
        ("friend_list_update",0x1b9f948,0x118))
    completion_report={"schema":"acnh303-search-completion-lifecycle-v1",
        "controls":[{"rva":hex(a),"instruction":s} for a,s in search_completion_controls],
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in completion_specs],
        "upstream_root_rva":"0x59ec400","backend_offset":"0x3d8","source_context_offset":"0x78",
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static request-result lifecycle and source pointer controls; not an authenticated island identity, not a loaded-map or input-ready predicate. No live records or network operations."}
    (out/"arrival_search_completion_lifecycle.json").write_text(json.dumps(completion_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_COMPLETION_LIFECYCLE",json.dumps({"controls":len(search_completion_controls),"windows":len(completion_specs)}))
    # Original friend annotation consumers: the short format byte at
    # +104 and long format byte at +11e are not island identity fields.
    # Keep the audit limited to static code; no account IDs or live values.
    annotation_specs=(("cloud_short_annotation",0x1cc0280,0x180),
        ("ordinary_long_annotation",0x1cc00f0,0x190),
        ("ordinary_short1_annotation",0x1cbfc40,0x190),
        ("ordinary_short2_annotation",0x1cbfdd0,0x190),
        ("ordinary_long3_annotation",0x1cbff60,0x190),
        ("cloud_long_annotation",0x1cc0400,0x194),
        ("independent_transition_predicate",0x281e3c8,0x1c0),
        ("request_scheduler_consumer",0x1b9b110,0x300))
    annotation_windows=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in annotation_specs]
    annotation_fields=[]
    for n,a,s in annotation_specs[:6]:
        rows=ins(a,s)
        stores=[row(i) for i in rows if i.mnemonic=="strb" and
            any(o.type==ARM64_OP_MEM and o.mem.disp in (0x104,0x11e) for o in i.operands)]
        annotation_fields.append({"name":n,"rva":hex(a),"candidate_stores":stores})
    annotation_report={"schema":"acnh303-search-record-annotation-v1","focus":annotation_windows,
        "annotation_store_candidates":annotation_fields,
        "known_c_consumers":{"short_cloud":"0x1cc0280","long_ordinary":"0x1cc00f0"},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static bounded windows and byte-store candidates. The two known C consumers annotate friend/favorite metadata; other formats require independent verification. No account identifier values or friend records. No loaded island identity claim."}
    (out/"arrival_search_record_annotation.json").write_text(json.dumps(annotation_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SEARCH_RECORD_ANNOTATION",json.dumps({"windows":len(annotation_windows),"candidate_stores":sum(len(x["candidate_stores"]) for x in annotation_fields)}))
    # CurrentField is an active scene selector, not an island identity.
    # Independently pin the selected-backend structure initialization path.
    structure_controls=((0x12633a0,"add x0, x0, #0x28"),
        (0x1263454,"bl #0x263f0a0"),(0x1263458,"tbnz w0, #0, #0x1263564"),
        (0x12634a0,"ldrb w9, [x8, #0x453]"),(0x12634bc,"add x8, x0, #0x70"),
        (0x12634d0,"ldr x0, [x8, #0x130]"),(0x12634f0,"add x22, x8, #0x628"),
        (0x126351c,"ldp x9, x10, [x22]"),(0x126352c,"ldrh w21, [x9, x10]"),
        (0x121dc08,"str x8, [x19, #0x1d0]"),(0x121dc30,"str x8, [x19, #0x1d0]"),
        (0x121de08,"str x0, [x19, #0x1d0]"),(0x121e10c,"str xzr, [x19, #0x1d0]"))
    for a,expected in structure_controls:
        rows=window(a,4)
        if len(rows)!=1 or rows[0]["instruction"].strip()!=expected:
            raise ValueError("field structure provenance drift "+hex(a))
    structure_specs=(("field_initialization",0x1263380,0x354),("selector_publish",0x121daa0,0x388),
        ("selector_clear",0x121de28,0x2f8),("structure_params",0x116afe0,0x300),
        ("structure_index_write",0x11df8d8,0x200),("structure_aux_getter",0x1267280,0x104),
        ("backend_copy_activate",0x25f5030,0x180))
    structure_report={"schema":"acnh303-field-structure-index-provenance-v1",
        "controls":[{"rva":hex(a),"instruction":s} for a,s in structure_controls],
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in structure_specs],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Selected save backend structure index and scene selector reuse, not unique island ID or loaded-map ownership. Bounded windows only; no live reads or game calls."}
    (out/"arrival_field_structure_index_provenance.json").write_text(json.dumps(structure_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_STRUCTURE_INDEX_PROVENANCE",json.dumps({"controls":len(structure_controls),"windows":len(structure_specs)}))
    # Copy activation flag is set even when the copy is skipped.
    # Scan byte-store candidates without assigning unproved receiver types.
    activation_controls=((0x25f5058,"ldp x21, x22, [x0, #8]"),
        (0x25f505c,"cmp x21, #0"),(0x25f5064,"b.eq #0x25f50b8"),
        (0x25f5084,"bl #0x3f04470"),(0x25f50b8,"ldrb w8, [x19, #0x453]"),
        (0x25f50bc,"orr w8, w8, #1"),(0x25f50c0,"strb w8, [x19, #0x453]"),
        (0x1c5908c,"b.eq #0x1c590a0"),(0x1c59094,"bl #0x25f5030"),
        (0x1c5909c,"strb w8, [x19, #0xab7]"),
        (0x2625fd0,"mov w0, #0x3c40"),(0x2625fd4,"movk w0, #0x5b, lsl #16"),
        (0x2625fd8,"ret"))
    for a,expected in activation_controls:
        rows=window(a,4)
        if len(rows)!=1 or rows[0]["instruction"].strip()!=expected:
            raise ValueError("backend activation control drift "+hex(a))
    if ptr(0x498a790+0x28)!=0x2625fd0:raise ValueError("copy descriptor size slot drift")
    activation_candidates=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0xffc00000==0x39000000 and (w>>10)&0xfff==0x453:
            a=start+k*4
            activation_candidates.append({"rva":hex(a),"receiver_register":(w>>5)&31,
                "value_register":w&31,"context":window(a-0x20,0x40)})
    activation_report={"schema":"acnh303-backend-activation-copy-gate-v1",
        "controls":[{"rva":hex(a),"instruction":s} for a,s in activation_controls],
        "descriptor_copy_size":"0x5b3c40","flag_set_on_null_buffer_skip":True,
        "store_candidates":activation_candidates,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Unsigned immediate byte-store scan is not exhaustive and does not bind receivers. Copy selector flag is not a successful copy or loaded map proof. No live reads, calls or writes."}
    (out/"arrival_backend_activation_copy_gate.json").write_text(json.dumps(activation_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_BACKEND_ACTIVATION_COPY_GATE",json.dumps({"controls":len(activation_controls),"store_candidates":len(activation_candidates)}))
    # SaveDataMgr bit0 restoration: prove receiver roots, preserve
    # distinct conditional cleanup paths, and avoid assigning table ownership
    # from neighboring same-shaped records.
    restoration_sites=(0x1c56760,0x1c5686c,0x1c61d18,0x1c951dc)
    for a in restoration_sites:
        actual=[i["instruction"].strip() for i in window(a-8,12)]
        if actual!=["ldrb w9, [x8, #0x453]","and w9, w9, #0xfe","strb w9, [x8, #0x453]"]:
            raise ValueError("backend restoration clear drift "+hex(a))
    if ptr(0x4ab46b0)!=0x5474040:raise ValueError("restoration root drift")
    restoration_controls=((0x1c566fc,"ldr x20, [x20, #0x6b0]"),
        (0x1c56754,"ldr x8, [x20]"),(0x1c56858,"adrp x8, #0x5474000"),
        (0x1c5685c,"add x8, x8, #0x40"),(0x1c56860,"ldr x8, [x8]"),
        (0x1c61d08,"ldr x8, [x8, #0x6b0]"),(0x1c61d0c,"ldr x8, [x8]"),
        (0x1c951c8,"adrp x8, #0x5474000"),(0x1c951cc,"add x8, x8, #0x40"),
        (0x1c951d0,"ldr x8, [x8]"),(0x1c56764,"strb wzr, [x19, #0xab7]"),
        (0x1c56870,"strb wzr, [x19, #0xab7]"),(0x1c951e0,"strb wzr, [x1, #0x12c]"))
    for a,expected in restoration_controls:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"].strip()!=expected:raise ValueError("restoration root or flag drift "+hex(a))
    restoration_slots=((0x4956b88,0x1c566e4),(0x4956b98,0x1c5678c),(0x4956ba8,0x1c61c38))
    for a,t in restoration_slots:
        if ptr(a)!=t:raise ValueError("restoration callback slot drift "+hex(a))
    restoration_specs=(("conditional_release",0x1c566e4,0xa8),("release_poll",0x1c5678c,0x8c),
        ("cleanup_release",0x1c56818,0x100),("broader_cleanup",0x1c61c38,0x188),
        ("separate_context_clear",0x1c951bc,0x60))
    restoration_report={"schema":"acnh303-backend-restoration-v1",
        "root_rva":"0x5474040","clear_sites":[{"rva":hex(a),"window":window(a-0x20,0x40)} for a in restoration_sites],
        "controls":[{"rva":hex(a),"instruction":s} for a,s in restoration_controls],
        "callback_slots":[{"slot_rva":hex(a),"target_rva":hex(t)} for a,t in restoration_slots],
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in restoration_specs],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Exact original clear sequences, local receiver roots and three callback slots. Adjacent records do not identify an owning state or a normal return-home path. Clearing a backend selector is not loaded home-map proof. No live calls or writes."}
    (out/"arrival_backend_restoration.json").write_text(json.dumps(restoration_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_BACKEND_RESTORATION",json.dumps({"clear_sites":len(restoration_sites),"controls":len(restoration_controls),"slots":len(restoration_slots),"windows":len(restoration_specs)}))
    # Session+968 embeds a save request context, not an arrival FSM.
    # Exact known caller edges; discover bounded direct references to the
    # save helpers without asserting ownership of neighboring table slots.
    save_context_edges=((0x1c56778,0x1c4fa90),(0x1c567d8,0x1c4fdc8))
    for a,t in save_context_edges:
        b=matched(a,4)
        if b is None or branch_target(int.from_bytes(b,"little"),a)!=t:
            raise ValueError("save context call edge drift")
    save_context_specs=(("save_context_start",0x1c4fa90,0x338),
        ("save_context_poll",0x1c4fdc8,0x440),
        ("player_save_predicate",0x256ad00,0x140),
        ("save_proc_submit",0x273e2d0,0x200))
    save_context_focus=[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in save_context_specs]
    save_context_targets={a:n for n,a,_ in save_context_specs}
    save_context_calls=[]
    for k,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+k*4;t=branch_target(w,a)
        if t in save_context_targets:
            save_context_calls.append({"site_rva":hex(a),"target_rva":hex(t),"name":save_context_targets[t],"context":window(a-0x10,0x28)})
    save_context_report={"schema":"acnh303-session-save-context-v1",
        "verified_edges":[[hex(a),hex(t)] for a,t in save_context_edges],
        "focus":save_context_focus,"direct_calls":save_context_calls,
        "session_offset":"0x968","status_offset":"0x5c","session_status_offset":"0x9c4",
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static C and original instruction windows, not an authenticated save result or loaded-map proof. State values are research interpretations, not recovered original names. No live requests or personal data."}
    (out/"arrival_session_save_context.json").write_text(json.dumps(save_context_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SESSION_SAVE_CONTEXT",json.dumps({"verified_edges":len(save_context_edges),"windows":len(save_context_focus),"direct_calls":len(save_context_calls)}))
    # cVisitorLeave registration binds the entry at 01C474A0.
    # Its mode-specific array bases/counts delimit two previously merged
    # shape candidates; do not infer a completed home-map identity.
    leave_normal=((0x1c5a980,0x1c5a9b4),(0x1c54eec,0x1c54ef0),
        (0x1c54f04,0x1c54f10),(0x1c559b4,0x1c559b8),(0x1c5aa8c,0x1c5aabc),
        (0x1c60d30,0x1c60dc0),(0x1c5ab84,0x1c5abb0),(0x1c54e80,0x1c54e98),
        (0x1c5ac78,0x1c5aca4),(0x1c5461c,0x1c546f4),(0x1c618ec,0x1c61a44),
        (0x1c566e4,0x1c5678c),(0x1c61c38,0x1c61dd8),(0x1c55bc0,0x1c55bd0),
        (0x1c55fac,0x1c55fb0))
    leave_alt=leave_normal[:7]+leave_normal[8:10]+((0x1c63a04,0x1c63a08),
        (0x1c63a64,0x1c63a68))+leave_normal[13:]
    leave_controls=((0x1c474ac,"ldr w9, [x0, #0xaa0]"),
        (0x1c474b0,"adrp x8, #0x4956000"),(0x1c474b4,"add x8, x8, #0xa28"),
        (0x1c474b8,"adrp x10, #0x4956000"),(0x1c474bc,"add x10, x10, #0xc08"),
        (0x1c474cc,"cmp w9, #3"),(0x1c474d0,"mov w9, #0xd"),
        (0x1c474d4,"csel x8, x10, x8, eq"),(0x1c474d8,"str x8, [x0, #0x3c8]"),
        (0x1c474dc,"mov w8, #0xf"),(0x1c474e0,"csel w8, w9, w8, eq"),
        (0x1c474e4,"str w8, [x0, #0x3d4]"))
    for a,expected in leave_controls:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"].strip()!=expected:raise ValueError("visitor leave table control drift "+hex(a))
    leave_tables=[]
    for name,base,pairs in (("ordinary",0x4956a28,leave_normal),("mode3",0x4956c08,leave_alt)):
        records=[]
        for j,pair in enumerate(pairs):
            for k,t in enumerate(pair):
                a=base+j*32+k*16
                if ptr(a)!=t or matched(a+8,8)!=bytes(8):raise ValueError("visitor leave descriptor drift "+hex(a))
            records.append({"step":j,"start_rva":hex(pair[0]),"poll_rva":hex(pair[1])})
        leave_tables.append({"name":name,"base_rva":hex(base),"step_count":len(pairs),"records":records})
    leave_focus=[{"rva":hex(a),"window":window(a,s)} for a,s in ((0x1c474a0,0x8c),
        (0x1c4752c,0x170),(0x1c61dd8,0x7c),(0x1c63a08,0x5c),(0x1c63a68,0xc8),
        (0x1c492b0,0xa0),(0x1c49350,0x180))]
    leave_report={"schema":"acnh303-visitor-leave-tables-v1","tables":leave_tables,
        "controls":[{"rva":hex(a),"instruction":s} for a,s in leave_controls],"focus":leave_focus,
        "runtime_verified":False,"production_eligible":False,
        "limits":"C registry name binding and exact original array selection/descriptor checks. Rollback visitor windows are candidates only; no verified home map ownership or runtime calls."}
    (out/"arrival_visitor_leave_tables.json").write_text(json.dumps(leave_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_VISITOR_LEAVE_TABLES",json.dumps({"steps":[len(leave_normal),len(leave_alt)],"slots":2*(len(leave_normal)+len(leave_alt)),"controls":len(leave_controls)}))
    # cRollbackVisitor (state 0x24): select tables using the original entry.
    # Counts come from the machine code; discover each relocation rather than
    # extrapolating from adjacent cVisitorLeave descriptors.
    rollback_controls=((0x1c492bc,"ldr w9, [x0, #0xaa0]"),
        (0x1c492c0,"adrp x8, #0x4958000"),(0x1c492c4,"add x8, x8, #0x4a8"),
        (0x1c492c8,"adrp x10, #0x4958000"),(0x1c492cc,"add x10, x10, #0x6c8"),
        (0x1c492d0,"str wzr, [x0, #0x3d0]"),(0x1c492d4,"str xzr, [x0, #0x3d8]"),
        (0x1c492dc,"cmp w9, #3"),(0x1c492e0,"mov w9, #0x11"),
        (0x1c492e4,"csel x8, x10, x8, eq"),(0x1c492e8,"mov w10, #0xf"),
        (0x1c492ec,"csel w9, w10, w9, eq"),(0x1c492f0,"str x8, [x0, #0x3c8]"),
        (0x1c492f8,"str w9, [x0, #0x3d4]"),
        (0x1c49314,"bl #0x1cace80"),(0x1c49324,"mov w10, #0x10"),
        (0x1c49328,"str xzr, [x19, #0x3e8]"),(0x1c4932c,"strb wzr, [x19, #0xab0]"),
        (0x1c49330,"str w10, [x19, #0x3e0]"),
        (0x1c49398,"ldrsw x10, [x19, #0x3d8]"),
        (0x1c4939c,"add x10, x8, x10, lsl #5"),
        (0x1c493a8,"ldp x8, x10, [x10, #0x10]"),
        (0x1c493bc,"blr x8"),(0x1c49474,"cmp w0, #1"),
        (0x1c4948c,"str w8, [x19, #0x3d8]"),
        (0x1c494a8,"ldp x8, x10, [x10]"),(0x1c494bc,"blr x8"),
        (0x1c494c4,"cmp w0, #2"))
    for a,expected in rollback_controls:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"].strip()!=expected:
            raise ValueError("rollback visitor control drift "+hex(a))
    rollback_tables=[]
    rollback_targets=set()
    for name,base,count,leave_pairs in (
        ("ordinary",0x49584a8,17,leave_normal),("mode3",0x49586c8,15,leave_alt)):
        records=[]
        for j in range(count):
            pair=[]
            descriptors=[]
            for k in range(2):
                a=base+j*32+k*16
                t=ptr(a)
                if t is None or not(start<=t<end and t%4==0) or matched(a+8,8)!=bytes(8):
                    raise ValueError("rollback visitor invalid descriptor "+hex(a))
                pair.append(t)
                rollback_targets.add(t)
                descriptors.append({"slot_rva":hex(a),"target_rva":hex(t),"adjustment_qword":0})
            pair=tuple(pair)
            records.append({"step":j,"start_rva":hex(pair[0]),"poll_rva":hex(pair[1]),
                "descriptors":descriptors,"same_mode_leave_steps":[i for i,p in enumerate(leave_pairs) if p==pair],
                "leave_start_matches":[i for i,p in enumerate(leave_pairs) if p[0]==pair[0]],
                "leave_poll_matches":[i for i,p in enumerate(leave_pairs) if p[1]==pair[1]]})
        rp=[(int(x["start_rva"],16),int(x["poll_rva"],16)) for x in records]
        rollback_tables.append({"name":name,"base_rva":hex(base),"end_exclusive_rva":hex(base+count*32),
            "step_count":count,"records":records,
            "leave_only_steps":[i for i,p in enumerate(leave_pairs) if p not in rp],
            "rollback_only_steps":[i for i,p in enumerate(rp) if p not in leave_pairs]})
    rollback_report={"schema":"acnh303-rollback-visitor-tables-v1","state_id":0x24,
        "registry_callbacks_rva":["0x1c492b0","0x1c49350","0x1c4983c"],
        "tables":rollback_tables,
        "controls":[{"rva":hex(a),"instruction":s} for a,s in rollback_controls],
        "focus":[{"rva":hex(a),"window":window(a,n)} for a,n in (
            (0x1c492b0,0xa0),(0x1c49350,0x4ec),(0x1c4983c,0x18))],
        "method_windows":[{"rva":hex(t),"window":window(t,0x100)} for t in sorted(rollback_targets)],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Original table selection and bounded relocation extraction. Callback identity comparisons are exact address pairs, not behavioral equivalence or loaded-map proof. No game calls."}
    (out/"arrival_rollback_visitor_tables.json").write_text(json.dumps(rollback_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ROLLBACK_VISITOR_TABLES",json.dumps({"steps":[t["step_count"] for t in rollback_tables],
        "slots":2*sum(t["step_count"] for t in rollback_tables),"controls":len(rollback_controls),
        "shared_pairs":[sum(bool(r["same_mode_leave_steps"]) for r in t["records"]) for t in rollback_tables]}))
    # Pin all targets independently obtained from artifact 15447979622.
    rollback_normal_expected=((0x1c5cf88,0x1c5cfc8),(0x1c5d000,0x1c5d004),
        (0x1c552cc,0x1c55390),(0x1c559b4,0x1c559b8),(0x1c56818,0x1c568dc),
        (0x1c56930,0x1c569e8),(0x1c5d2a4,0x1c5d2d0),(0x1c5d5a4,0x1c5d668),
        (0x1c5f434,0x1c5f704),(0x1c5ebfc,0x1c5ec00),(0x1c5fac4,0x1c5fac8),
        (0x1c589e4,0x1c58a30),(0x1c61178,0x1c6120c),(0x1c5d6a0,0x1c5d7e8),
        (0x1c5dae0,0x1c5db0c),(0x1c56064,0x1c56068),(0x1c55fac,0x1c55fb0))
    rollback_mode3_expected=(rollback_normal_expected[0],(0x1c63db8,0x1c63e64),
        *rollback_normal_expected[2:4],*rollback_normal_expected[6:9],(0x1c63594,0x1c63598),
        *rollback_normal_expected[10:15],(0x1c56470,0x1c56474),rollback_normal_expected[16])
    for table,expected in zip(rollback_tables,(rollback_normal_expected,rollback_mode3_expected)):
        actual=tuple((int(r["start_rva"],16),int(r["poll_rva"],16)) for r in table["records"])
        if actual!=expected:raise ValueError("rollback table target drift "+table["name"])
        if sum(bool(r["same_mode_leave_steps"]) for r in table["records"])!=2:
            raise ValueError("rollback/leave exact pair comparison drift")
    rollback_lifecycle_checks=((0x1c4932c,"strb wzr, [x19, #0xab0]"),
        (0x1c49370,"ldrb w8, [x0, #0xab0]"),(0x1c49378,"cbz w8, #0x1c493c8"),
        (0x1c494d4,"mov w8, #0x26"),(0x1c494dc,"b #0x1c49550"),
        (0x1c494e0,"mov w8, #0x10"),(0x1c494e4,"str xzr, [x19, #0x3c8]"),
        (0x1c494ec,"str wzr, [x19, #0x3d8]"),(0x1c494f0,"b #0x1c49550"),
        (0x1c49540,"mov w8, #0xb"),(0x1c49548,"str x8, [x19, #0x3e8]"),
        (0x1c4954c,"mov w8, #0x26"),(0x1c49558,"bl #0x3dbb160"),
        (0x1c49560,"ldr w9, [x19, #0x3e0]"),(0x1c49564,"cmp w8, w9"),
        (0x1c495e0,"stp w11, w9, [x8, #8]"),(0x1c495f4,"str xzr, [x19, #0x3f0]"),
        (0x1c4983c,"mov w8, #1"),(0x1c49840,"strb w8, [x0, #0xab0]"),
        (0x1c49844,"adrp x8, #0x5272000"),(0x1c49848,"add x8, x8, #0x5b0"),
        (0x1c4984c,"strb wzr, [x8]"),(0x1c49850,"ret"),
        (0x1c5683c,"bl #0x25f5fbc"),(0x1c5686c,"strb w9, [x8, #0x453]"),
        (0x1c568bc,"bl #0x273e2d0"),(0x1c568cc,"str w8, [x19, #0x9c4]"),
        (0x1c568f0,"bl #0x1c4fdc8"),(0x1c56910,"str x8, [x19, #0x3e8]"),
        (0x1c55fac,"ret"),(0x1c56008,"tbz w8, #0, #0x1c56014"),
        (0x1c56014,"ldr w8, [x0, #0x380]"),(0x1c56030,"bl #0x1c52c00"),
        (0x1c56050,"str w9, [x8, #0x43c]"),(0x1c56054,"mov w0, #1"),
        (0x1c56064,"ret"),(0x1c56470,"ret"),(0x1c56488,"bl #0x281e020"),
        (0x1c564a8,"str w9, [x8, #0x43c]"))
    for a,expected in rollback_lifecycle_checks:
        actual=window(a,4)
        if len(actual)!=1 or actual[0]["instruction"].strip()!=expected:
            raise ValueError("rollback lifecycle instruction drift "+hex(a))
    rollback_got=[]
    for a in (0x4ab27d0,0x4ac1220,0x4ac12c8,0x4ac12d8,0x4ac12e0,
              0x4ab39b0,0x4ab32e0,0x4ab4718,0x4ab7ab0,0x4ab50e8,0x4ac39f8):
        t=ptr(a)
        rollback_got.append({"slot":hex(a),"target":hex(t) if t is not None else None,
            "target_window":window(t,0x80) if t is not None and start<=t<end else []})
    # Unsigned immediate LDRB/STRB +AB0 scan is a candidate census only.
    ab0_sites=[]
    for off in range(0,len(code),4):
        word=struct.unpack_from("<I",code,off)[0]
        if (word&0xffc00000) in (0x39000000,0x39400000) and ((word>>10)&0xfff)==0xab0:
            a=start+off
            ab0_sites.append({"rva":hex(a),"window":window(a-0x10,0x24)})
    rollback_lifecycle_report={"schema":"acnh303-rollback-visitor-lifecycle-v1",
        "pinned_slots":64,"exact_shared_leave_pairs":[2,2],
        "transition_requests":{"all_steps_positive":0x10,"poll_two":0x26,"gate_failure":0x26},
        "checks":[{"rva":hex(a),"instruction":v} for a,v in rollback_lifecycle_checks],
        "got_candidates":rollback_got,"ab0_unsigned_byte_access_candidates":ab0_sites,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("ordinary_rollback_save",0x1c56818,0x118),("ordinary_penultimate_poll",0x1c56068,0x408),
            ("mode3_penultimate_poll",0x1c56474,0x50),("shared_final_poll",0x1c55fb0,0xb4),
            ("rollback_mode3_gate_start",0x1c63db8,0xac),("rollback_mode3_gate_poll",0x1c63e64,0x180),
            ("shared_final_event_helper",0x1c52c00,0x200),("mode3_predicate",0x281e020,0x100),
            ("state_transition_helper",0x3dbb160,0x100),("rollback_third_callback",0x1c4983c,0x18))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"State transition request is not an observed live transition. AB0 scan lacks receiver proof and excludes other encodings. GOT targets and extended windows are candidates. No home-map identity or live operations."}
    (out/"arrival_rollback_visitor_lifecycle.json").write_text(json.dumps(rollback_lifecycle_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ROLLBACK_VISITOR_LIFECYCLE",json.dumps({"pinned_slots":64,"checks":len(rollback_lifecycle_checks),
        "ab0_candidates":len(ab0_sites),"got_candidates":len(rollback_got)}))
    # Normal leave and rollback diverge at their terminal state transitions.
    # The common state record's vtable is bound by the Ghidra constructor;
    # resolve the actual wrapper slots before assigning their semantic roles.
    leave_transition_checks=((0x1c4757c,"blr x8"),(0x1c4759c,"cmp w0, #1"),
        (0x1c475f0,"cmp w0, #2"),(0x1c47600,"mov w8, #0x26"),
        (0x1c47610,"bl #0x3dbb160"),(0x1c4761c,"mov w8, #3"),
        (0x1c47620,"str xzr, [x19, #0x3c8]"),(0x1c47628,"str wzr, [x19, #0x3d8]"),
        (0x1c47634,"bl #0x3dbb160"),(0x1c4763c,"ldr w9, [x19, #0x3e0]"),
        (0x1c47678,"stp w11, w9, [x8, #8]"),(0x1c4768c,"str xzr, [x19, #0x3f0]"),
        (0x3dbb194,"add x0, x10, x9, lsl #6"),(0x3dbb1a0,"ldr x8, [x9, #0x10]"),
        (0x3dbb1a4,"mov w1, w19"),(0x3dbb1a8,"blr x8"),
        (0x3dbb218,"stp w19, wzr, [x20, #8]"),(0x3dbb240,"add x0, x9, x8, lsl #6"),
        (0x3dbb24c,"ldr x1, [x8]"),(0x3dbb258,"br x1"),
        (0x1c56014,"ldr w8, [x0, #0x380]"),(0x1c56018,"sub w8, w8, #0x23"),
        (0x1c56020,"b.hi #0x1c56038"),(0x1c56030,"bl #0x1c52c00"),
        (0x1c52c60,"tbnz w2, #0, #0x1c52f24"),(0x1c52c68,"add x21, x21, #0x6b0"),
        (0x1c52d30,"add x21, x21, #0x6e0"),(0x1c52dfc,"add x21, x21, #0x710"),
        (0x281e11c,"bl #0x2818580"))
    for a,v in leave_transition_checks:
        q=window(a,4)
        if len(q)!=1 or q[0]["instruction"].strip()!=v:raise ValueError("leave transition drift "+hex(a))
    session_state_vtable=0x4959b98
    state_wrappers=[]
    for k in range(3):
        a=session_state_vtable+k*8
        t=ptr(a)
        if t is None or not(start<=t<end and t%4==0):
            raise ValueError("session state wrapper relocation missing "+hex(a))
        state_wrappers.append({"slot_offset":hex(k*8),"slot_rva":hex(a),
            "target_rva":hex(t),"window":window(t,0x90)})
    dispatch_focus=[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
        ("leave_update",0x1c4752c,0x170),("state_transition",0x3dbb160,0x104),
        ("descriptor_select",0x1c52c00,0x460),("descriptor_category",0x1c53060,0x1e0),
        ("descriptor_publish",0x1c53240,0x380),("descriptor_cleanup",0x1c535c0,0x130),
        ("mode3_predicate",0x281e020,0x110),("mode3_request",0x2818580,0x550),
        ("normal_leave_penultimate",0x1c55bd0,0x3dc),("rollback_final",0x1c55fb0,0xb4),
        ("rollback_host_third",0x1c49298,0x18),("rollback_visitor_third",0x1c4983c,0x18))]
    dispatch_got=[]
    for a in (0x4ab2020,0x4ab38d0,0x4ab4860,0x4ab50e8):
        t=ptr(a)
        dispatch_got.append({"slot_rva":hex(a),"target_rva":hex(t) if t is not None else None})
    leave_dispatch_report={"schema":"acnh303-leave-transition-dispatch-v1",
        "checks":[{"rva":hex(a),"instruction":v} for a,v in leave_transition_checks],
        "normal_leave":{"success_target":3,"error_target":0x26},
        "rollback_visitor":{"success_target":0x10,"error_target":0x26},
        "state_record_stride":0x40,"state_record_vtable_rva":hex(session_state_vtable),
        "state_wrappers":state_wrappers,"got_candidates":dispatch_got,"focus":dispatch_focus,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Original transition paths and state vtable relocations. Wrapper roles and descriptor names need independent analysis. Ready state and successful descriptor/request processing do not prove home map identity or player control."}
    (out/"arrival_leave_transition_dispatch.json").write_text(json.dumps(leave_dispatch_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_LEAVE_TRANSITION_DISPATCH",json.dumps({"checks":len(leave_transition_checks),
        "state_wrappers":len(state_wrappers),"windows":len(dispatch_focus),"got_candidates":len(dispatch_got)}))
    # Pin the complete 11-instruction wrappers from verified artifact 15455387534.
    wrapper_specs=((0x4959b98,0x1c5299c,0x10,"enter",
        "012441a9280140920a0101aaea0000b40a0440f94005898b680000b4080040f9016961f820001fd6c0035fd6"),
        (0x4959ba0,0x1c529c8,0x20,"update",
        "012442a9280140920a0101aaea0000b40a0440f94005898b680000b4080040f9016961f820001fd6c0035fd6"),
        (0x4959ba8,0x1c529f4,0x30,"exit",
        "022443a9280140920a0102aaea0000b40a0440f94005898b680000b4080040f9026962f840001fd6c0035fd6"))
    wrapper_bindings=[]
    for slot,t,member,role,h in wrapper_specs:
        if ptr(slot)!=t or matched(t,len(bytes.fromhex(h)))!=bytes.fromhex(h):
            raise ValueError("state wrapper binding drift "+role)
        wrapper_bindings.append({"slot_rva":hex(slot),"target_rva":hex(t),"method_member":hex(member),
            "role":role,"bytes":h,"window":window(t,44)})
    penultimate_checks=((0x1c55bdc,"08a04ab9"),(0x1c55be0,"1f0d0071"),
        (0x1c55be8,"088043b9"),(0x1c55bec,"1f890071"),(0x1c55bf4,"1f610071"),
        (0x1c55c04,"b30b2f94"),(0x1c55c08,"200b0037"),(0x1c55c2c,"cb3b9b52"),
        (0x1c55c30,"abb6aa72"),(0x1c55c40,"0c3840b9"),(0x1c55c44,"9f010b6b"),
        (0x1c55d60,"425845f9"),(0x1c55d64,"0b082f94"),(0x1c55d68,"20f50736"),
        (0x1c55d74,"080140f9"),(0x1c55d7c,"080540f9"),(0x1c55d80,"080200b4"),
        (0x1c55d8c,"1f990679"),(0x1c55d90,"099d01f9"),(0x1c55d9c,"0aa101f9"),
        (0x1c55da4,"099101f9"),(0x1c55dac,"0b4903b9"),(0x1c55db0,"1f2903b9"),
        (0x1c55db4,"49c100f8"),(0x1c55db8,"1f690679"),(0x1c55dc0,"20008052"),(0x1c55dcc,"c0035fd6"))
    for a,h in penultimate_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("leave penultimate opcode drift "+hex(a))
    penultimate_flows=[]
    for name,base,j in (("ordinary_leave",0x4956a28,13),("mode3_leave",0x4956c08,11)):
        a=base+32*j
        if ptr(a)!=0x1c55bc0 or ptr(a+16)!=0x1c55bd0:
            raise ValueError("leave penultimate ownership drift "+name)
        penultimate_flows.append({"flow":name,"step":j,"slot":hex(a),"start_rva":"0x1c55bc0","poll_rva":"0x1c55bd0"})
    # Inventory direct call/branch edges to the independent field lifecycle,
    # and descriptor submission methods. An edge is not a full call graph.
    field_targets={0x1263380:"field_publish_caller",0x121daa0:"field_publish",
        0x1263abc:"field_clear_caller",0x121de28:"field_clear",0x1267c60:"field_structure_refresh",
        0x12661b0:"field_structure_source_switch",0x1267790:"field_structure_rebuild",
        0x2818ad0:"mode3_leave_request",0x2817d90:"ordinary_leave_request",0x2830ce0:"descriptor_request"}
    field_direct={v:[] for v in field_targets.values()}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*i;t=branch_target(w,a)
        if t in field_targets:field_direct[field_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x1c55c04,0x2818ad0),(0x1c55d64,0x2817d90)):
        if not any(q["rva"]==hex(a) for q in field_direct[field_targets[t]]):
            raise ValueError("leave request direct edge missing "+hex(a))
    field_relocations={v:[] for v in field_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in field_targets and ptr(a)==t:
            field_relocations[field_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    leave_wrapper_report={"schema":"acnh303-leave-wrapper-binding-v1","wrappers":wrapper_bindings,
        "rollback_exit":{"state":0x24,"callback_rva":"0x1c4983c","member":0x30,"ab0_set":True},
        "penultimate_flows":penultimate_flows,"penultimate_checks":[{"rva":hex(a),"bytes":h} for a,h in penultimate_checks],
        "direct_edges":field_direct,"relocation_references":field_relocations,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("leave_penultimate_start",0x1c55bc0,0x10),("leave_penultimate_poll",0x1c55bd0,0x200),
            ("ordinary_leave_request",0x2817d90,0x190),("mode3_leave_request",0x2818ad0,0x6e0),
            ("descriptor_request",0x2830ce0,0x200),("field_publish_caller",0x1263380,0x400),
            ("field_clear_caller",0x1263abc,0x300))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Enter/exit wrapper roles bound by state transition helper; update slot forwards second registered method. Descriptor request acceptance is not map activation, and direct edges/relocations alone do not prove a complete call graph or current field identity."}
    (out/"arrival_leave_wrapper_binding.json").write_text(json.dumps(leave_wrapper_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_LEAVE_WRAPPER_BINDING",json.dumps({"wrappers":len(wrapper_bindings),
        "wrapper_instructions":33,"penultimate_checks":len(penultimate_checks),
        "direct_edges":{k:len(v) for k,v in field_direct.items()},
        "relocation_references":{k:len(v) for k,v in field_relocations.items()}}))
    # Fix the original field lifecycle call sites from artifact 15455154406.
    field_activation_checks=((0x2807610,"591501f0"),(0x2807614,"39d743f9"),
        (0x2807618,"200340f9"),(0x280761c,"596fa997"),(0x12633a0,"00a00091"),
        (0x12633a4,"bfe9fe97"),(0x2808a20,"a84401b0"),(0x2808a24,"08010191"),
        (0x2808a28,"000140f9"),(0x2808a2c,"246ca997"),(0x1263b28,"60a20091"),
        (0x1263b34,"bde8fe97"),(0x16e5be4,"1f08ee97"),(0xd9a578,"86341314"),
        (0x1265150,"e1031f2a"),(0x1265154,"17040094"),
        (0x1265568,"e1031f2a"),(0x126556c,"11030094"),
        (0x1265644,"e1031f2a"),(0x1265648,"da020094"),
        (0x126594c,"e1031f2a"),(0x1265950,"18020094"),
        (0x1267cc0,"21008052"),(0x1267cc8,"3af9ff97"),
        (0x1263598,"c0035fd6"),(0x1263bb4,"c0035fd6"))
    for a,h in field_activation_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("field activation caller drift "+hex(a))
    if ptr(0x4ab27a8)!=0x509d040:raise ValueError("field root alias drift")
    expected_field_edges={"field_publish_caller":[0x280761c],"field_publish":[0x12633a4],
        "field_clear_caller":[0x2808a2c],"field_clear":[0x1263b34],
        "field_structure_refresh":[0x16e5be4],"field_structure_rebuild":[0xd9a578],
        "field_structure_source_switch":[0x1265154,0x126556c,0x1265648,0x1265950,0x1267cc8]}
    for k,addresses in expected_field_edges.items():
        if [int(x["rva"],16) for x in field_direct[k]]!=addresses:
            raise ValueError("field direct edge inventory drift "+k)
    field_activation_focus=[{"name":n,"rva":hex(a),"size":size,"window":window(a,size)} for n,a,size in (
        ("higher_publish_caller_context",0x2807000,0xb00),("higher_clear_caller_context",0x2808400,0xb00),
        ("structure_refresh_caller_context",0x16e5900,0x500),("structure_rebuild_tail_context",0xd9a480,0x100),
        ("field_initialize",0x1263380,0x21c),("field_cleanup",0x1263abc,0xfc),
        ("structure_source_dispatch",0x12661b0,0x260),("structure_refresh",0x1267c60,0x180),
        ("structure_rebuild",0x1267790,0x4d0))]
    field_activation_report={"schema":"acnh303-field-activation-callers-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in field_activation_checks],
        "field_root_rva":"0x509d040","field_root_alias_rva":"0x4ab27a8",
        "direct_edges":{k:[hex(a) for a in v] for k,v in expected_field_edges.items()},
        "source_arguments":[{"rva":hex(a),"w1":0} for a in expected_field_edges["field_structure_source_switch"][:4]]+
            [{"rva":"0x1267cc8","w1":1}],
        "structure_c_layout":{"first_region_size":0xe10,"first_record_stride":0xc,
            "first_record_count":300,"second_region_size":0x708,"second_init_stride":0x18,
            "second_init_count":75,"second_refresh_stride":6,"second_refresh_limit":300,
            "current_field_member":0x1f8,"save_gate_member":0x50d,"save_gate_mask":6},
        "focus":field_activation_focus,"runtime_verified":False,"production_eligible":False,
        "limits":"Higher caller windows are bounded linear context, not yet function boundaries or state ownership. Structure rebuild sizes derive from C exports; callback behavior and backend owner still unverified. No map identity or live transition claims."}
    (out/"arrival_field_activation_callers.json").write_text(json.dumps(field_activation_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_ACTIVATION_CALLERS",json.dumps({"checks":len(field_activation_checks),
        "pinned_edges":sum(len(v) for v in expected_field_edges.values()),"windows":len(field_activation_focus)}))
    # Higher scene lifecycle entry candidates and exact cleanup boundary.
    # All opcode positives come from artifact 15456806998, not inferred names.
    scene_lifecycle_checks=((0x28074b0,"ff0302d1"),(0x28074b4,"fd7b02a9"),
        (0x28074d4,"f40300aa"),(0x2807530,"083d40f9"),(0x2807534,"00013fd6"),
        (0x280753c,"085943f9"),(0x2807544,"730000b4"),(0x280754c,"8ebbf797"),
        (0x2807588,"00040037"),(0x2807604,"61000054"),(0x280761c,"596fa997"),
        (0x2807624,"08f943f9"),(0x2807634,"08751212"),(0x2807638,"a83e04b9"),
        (0x2807658,"ae0faa97"),(0x280767c,"e36ea797"),(0x28077dc,"08e10791"),
        (0x28077e0,"080140f9"),(0x28077e8,"08214039"),(0x28077ec,"e8000037"),
        (0x2807a58,"d16ea997"),(0x2807a8c,"c0030036"),(0x2807a90,"730000b4"),
        (0x2807a98,"68baf797"),(0x28089c0,"ffc300d1"),(0x28089c4,"fd7b01a9"),
        (0x28089d4,"085d40f9"),(0x28089d8,"00013fd6"),(0x2808a2c,"246ca997"),
        (0x2808ad8,"5804aa97"),(0x2808ae0,"5604aa97"),(0x2808b58,"f44f42a9"),
        (0x2808b5c,"fd7b41a9"),(0x2808b60,"ffc30091"),(0x2808b64,"c0035fd6"),
        (0x2808600,"fd7bbda9"),(0x280864c,"083540f9"),(0x2808668,"025140f9"),
        (0x2808674,"40001fd6"),(0x2808680,"fd7bbda9"),(0x28086cc,"083140f9"),
        (0x28086e8,"025540f9"),(0x28086f4,"40001fd6"))
    for a,h in scene_lifecycle_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("scene lifecycle opcode drift "+hex(a))
    scene_targets={0x28074b0:"scene_init_entry",0x28089c0:"scene_cleanup_entry",
        0x2808600:"scene_dispatch_a",0x2808680:"scene_dispatch_b",0x126359c:"field_post_init",
        0x25f6384:"save_bit2_set",0x25f6438:"save_bit2_clear",0x128b510:"subsystem_init_a",
        0x11e3208:"subsystem_init_b",0x1289c38:"subsystem_cleanup"}
    scene_direct={v:[] for v in scene_targets.values()}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*i;t=branch_target(w,a)
        if t in scene_targets:scene_direct[scene_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x280754c,0x25f6384),(0x2807a98,0x25f6438),(0x2807a58,0x126359c),
                (0x2807658,0x128b510),(0x280767c,0x11e3208),(0x2808ad8,0x1289c38),(0x2808ae0,0x1289c38)):
        if not any(q["rva"]==hex(a) for q in scene_direct[scene_targets[t]]):
            raise ValueError("scene lifecycle direct positive missing "+hex(a))
    scene_references={v:[] for v in scene_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t not in scene_targets or ptr(a)!=t:continue
        nearby=[]
        for off in range(-0x40,0x48,8):
            q=a+off;u=ptr(q)
            if u is not None:
                nearby.append({"slot_rva":hex(q),"offset":off,"target_rva":hex(u),
                    "executable":bool(start<=u<end and u%4==0)})
        scene_references[scene_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t),"neighbors":nearby})
    scene_got=[]
    for a in (0x4ab2200,0x4ab27d0,0x4ab2720,0x4ab2640,0x4ab27a8,0x4ab46b0,0x4ab27f0,
              0x4abe4b0,0x4abe208,0x4ac3a80,0x4ab2f58):
        t=ptr(a)
        scene_got.append({"slot_rva":hex(a),"target_rva":hex(t) if t is not None else None})
    for a,t in ((0x4ab27a8,0x509d040),(0x4ab46b0,0x5474040),(0x4ab27f0,0x546aa70)):
        if ptr(a)!=t:raise ValueError("scene rooted object drift "+hex(a))
    scene_focus=[{"name":n,"rva":hex(a),"size":size,"window":window(a,size)} for n,a,size in (
        ("scene_init_entry_and_tail_context",0x28074b0,0xf50),("scene_cleanup",0x28089c0,0x1a8),
        ("adjacent_dispatch_a",0x2808600,0x78),("adjacent_dispatch_b",0x2808680,0x78),
        ("adjacent_dispatch_context",0x2808700,0x2c0),("field_post_init",0x126359c,0x120),
        ("save_bit2_set",0x25f6384,0xb4),("save_bit2_clear",0x25f6438,0xb4),
        ("subsystem_cleanup",0x1289c38,0x1b0))]
    scene_report={"schema":"acnh303-scene-lifecycle-dispatch-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in scene_lifecycle_checks],
        "scene_init_entry_candidate":"0x28074b0","scene_cleanup":{"entry_rva":"0x28089c0","end_exclusive_rva":"0x2808b68"},
        "field_edges":{"init_call":"0x280761c","post_init_call":"0x2807a58","cleanup_call":"0x2808a2c"},
        "direct_edges":scene_direct,"relocation_references":scene_references,"got_candidates":scene_got,
        "save_bit2_c_evidence":{"set_rva":"0x25f6384","clear_rva":"0x25f6438","member":0x453,"mask":4},
        "focus":scene_focus,"runtime_verified":False,"production_eligible":False,
        "limits":"Initializer tail context may include subsequent functions; neighbor relocations are candidate vtable evidence, not proven scene-state ownership. Save bit2 role is not the backend selector bit0. No live transition, current map identity or network state linkage is asserted."}
    (out/"arrival_scene_lifecycle_dispatch.json").write_text(json.dumps(scene_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SCENE_LIFECYCLE_DISPATCH",json.dumps({"checks":len(scene_lifecycle_checks),
        "direct_edges":{k:len(v) for k,v in scene_direct.items()},
        "relocation_references":{k:len(v) for k,v in scene_references.items()},
        "got_candidates":len(scene_got),"windows":len(scene_focus)}))
    # Byte-complete boundaries and contiguous method group observed in CI artifact 15457452675.
    scene_method_expected=(0x28074b0,0x2807cd0,0x2807ee0,0x2807fb0,0x2808600,0x2808680,0x2808700,0x28089c0)
    scene_method_rows=[]
    for j,t in enumerate(scene_method_expected):
        a=0x4992a40+j*8
        if ptr(a)!=t:raise ValueError("scene method relocation drift "+hex(a))
        scene_method_rows.append({"slot_rva":hex(a),"target_rva":hex(t),"group_index":j})
    scene_body_specs=(
        (0x28074b0,0x2807cd0,"118fe824a32080ae198b6a74af181a60c4dbd9afff20ed4c6d58d1d940799eb7"),
        (0x2807cd0,0x2807edc,"c4d16be7926770411c6999e33b57e82fdbde73f486a29c429bb62cd01eb7804b"),
        (0x2807ee0,0x2807fb0,"d54c71d90246b44b240eb2d306be5adb37fcd26184042f22eaaeb52e9771169d"),
        (0x2808600,0x2808678,"bf4f8b1274339f92737507003d4235d63aaa9c1f2ee182ce7d9322bfc8e959ed"),
        (0x2808680,0x28086f8,"9a3ddbfbd968b7eada3e6b5a381d863831148c3ab2aadc1e4120581be025708b"),
        (0x2808700,0x28089c0,"ad64f501043c5033916a0a08738b74fc5716ba36028cad12327dfd07d1334296"),
        (0x28089c0,0x2808b68,"a675f0b51ff7dae48e155001c9c08c7da38b6ed8dbaeb58d4cd3312765a25598"))
    scene_bodies=[]
    for a,b,h in scene_body_specs:
        data=matched(a,b-a)
        if data is None or sha(data)!=h:raise ValueError("scene method body mirror/hash drift "+hex(a))
        scene_bodies.append({"entry_rva":hex(a),"end_exclusive_rva":hex(b),"bytes":b-a,
            "sha256":h,"instruction_words":(b-a)//4})
    scene_extra_checks=((0x2807a88,"a2e95894"),(0x2807a8c,"c0030036"),(0x2807b44,"dfee5b94"),
        (0x2807b48,"22f45b94"),(0x2807b58,"6ee95894"),(0x2807b60,"80f90737"),
        (0x2807b70,"28feff35"),(0x2807b74,"88ee45b9"),(0x2807b7c,"88ee05b9"),
        (0x2807b80,"edffff17"),(0x2807cc8,"ff030291"),(0x2807ccc,"c0035fd6"),
        (0x2807cf4,"a5d4d297"),(0x2807d3c,"082140f9"),(0x2807d40,"00013fd6"),
        (0x2807ea4,"084540f9"),(0x2807ed8,"c111b717"),(0x2807f04,"9f5201b9"),
        (0x2807f28,"082540f9"),(0x2807fa4,"014940f9"),(0x2807fac,"20001fd6"),
        (0x2808178,"566da997"),(0x28081ac,"084d40f9"),(0x28083f8,"081d40f9"),
        (0x2808720,"085940f9"),(0x2808914,"0f6ca997"),(0x2808968,"082940f9"),
        (0x2808990,"44d1d297"),(0x28089bc,"c0035fd6"))
    for a,h in scene_extra_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("scene method control drift "+hex(a))
    if ptr(0x4ab27d0)!=0x527d558:raise ValueError("scene related root alias drift")
    # Search for address-point formation near the group, without assuming the vtable base.
    # ADRP/ADD candidates are intentionally bounded, not whole-program register dataflow.
    group_lo,group_hi=0x4992800,0x4992b80
    group_aliases=[]
    for a in sorted(rel):
        t=rel[a].get("addend")
        if isinstance(t,int) and group_lo<=t<group_hi and ptr(a)==t:
            group_aliases.append({"slot_rva":hex(a),"target_rva":hex(t)})
    group_address_forms=[]
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+4*off
        if w&0x9f000000==0x10000000:
            t=adr_target(w,a)
            if t is not None and group_lo<=t<group_hi:
                group_address_forms.append({"form":"adr","rva":hex(a),"target_rva":hex(t),"window":window(a-0x10,0x38)})
        if w&0x9f000000!=0x90000000:continue
        page=adrp_target(w,a)
        if page!=group_lo&~0xfff:continue
        for delta in range(1,9):
            pos=4*(off+delta)
            if pos+4>len(code):break
            aw=struct.unpack_from("<I",code,pos)[0]
            add=add_imm(aw)
            if add and add["rn"]==(w&31):
                t=page+add["imm"]
                if group_lo<=t<group_hi:
                    group_address_forms.append({"form":"adrp_add_candidate","rva":hex(a),"add_rva":hex(a+4*delta),
                        "target_rva":hex(t),"window":window(a-0x10,4*delta+0x34)})
    group_slots=[]
    for a in range(group_lo,group_hi,8):
        b=matched(a,8);t=ptr(a)
        if b is not None:
            group_slots.append({"slot_rva":hex(a),"raw":b.hex(),"target_rva":hex(t) if t is not None else None,
                "executable_target":bool(t is not None and start<=t<end and t%4==0)})
    scene_connection_targets={0x1cbcf88:"related_scene_enter",0x1cbcea0:"related_scene_leave",
        0x12636d0:"field_middle_stage",0x1263950:"field_pre_cleanup",0x3e42110:"init_wait_predicate",
        0x15cc5dc:"post_enter_tail"}
    scene_connection_edges={v:[] for v in scene_connection_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in scene_connection_targets:
            scene_connection_edges[scene_connection_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x2807cf4,0x1cbcf88),(0x2808990,0x1cbcea0),(0x2808178,0x12636d0),
        (0x2808914,0x1263950),(0x2807a88,0x3e42110),(0x2807b58,0x3e42110),(0x2807ed8,0x15cc5dc)):
        if not any(q["rva"]==hex(a) for q in scene_connection_edges[scene_connection_targets[t]]):
            raise ValueError("scene connection control missing "+hex(a))
    scene_method_report={"schema":"acnh303-scene-method-group-v1","methods":scene_method_rows,
        "verified_bodies":scene_bodies,"checks":[{"rva":hex(a),"bytes":h} for a,h in scene_extra_checks],
        "address_point_candidates":group_address_forms,"data_aliases":group_aliases,"neighbor_slots":group_slots,
        "direct_edges":scene_connection_edges,
        "related_root_rva":"0x527d558",
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("scene_middle_method_context",0x2807fb0,0x650),("related_enter",0x1cbcf88,0x260),
            ("related_leave",0x1cbcea0,0xe8),("field_middle_stage",0x12636d0,0x280),
            ("field_pre_cleanup",0x1263950,0x170),("init_wait_predicate",0x3e42110,0x100),
            ("adjacent_preceding_method_a",0x281e720,0x158),("adjacent_preceding_method_b",0x281e878,0x100),
            ("adjacent_following_method",0x96cc64,0x10))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Eight adjacent relocated method addresses, not yet a proven vtable address point or class name. Seven body ranges pinned to mirrored original bytes; middle method remains a bounded context. ADRP/ADD candidates may cross register writes. Related scene object's state machine is not proven identical to online Session; no live island identity or activation assertion."}
    (out/"arrival_scene_method_group.json").write_text(json.dumps(scene_method_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SCENE_METHOD_GROUP",json.dumps({"slots":len(scene_method_rows),"body_hashes":len(scene_bodies),
        "checks":len(scene_extra_checks),"address_forms":len(group_address_forms),"data_aliases":len(group_aliases),
        "direct_edges":{k:len(v) for k,v in scene_connection_edges.items()}}))
    # The main vptr is written by the constructor and cleanup thunks, not merely adjacent slots.
    scene_primary_point=0x4992a30
    scene_secondary_point=0x4992b00
    scene_primary_targets=(0x281e720,0x281e878,0x28074b0,0x2807cd0,0x2807ee0,0x2807fb0,
        0x2808600,0x2808680,0x2808700,0x28089c0,0x96cc64,0x96cc68,0x280cc40,0x280cd20,
        0x280de10,0x280ce80,0x2811440,0x2812030,0x2808b68,0x281463c,0x2808b6c,0x2808b70,
        0x2814750,0x2815770)
    scene_primary_rows=[]
    for i,t in enumerate(scene_primary_targets):
        a=scene_primary_point+8*i
        if ptr(a)!=t or not(start<=t<end and t%4==0):
            raise ValueError("scene primary vtable drift "+hex(a))
        scene_primary_rows.append({"slot_rva":hex(a),"offset":hex(8*i),"target_rva":hex(t)})
    for a,t in ((0x4992b00,0x280ccb0),(0x4992b08,0x280cdd0)):
        if ptr(a)!=t:raise ValueError("scene secondary vtable drift "+hex(a))
    if matched(0x4992af0,8)!=struct.pack("<q",-0x230) or matched(0x4992af8,8)!=bytes(8):
        raise ValueError("scene secondary header drift")
    scene_vptr_checks=((0x280c61c,"280c01d0"),(0x280c620,"08c12891"),(0x280c62c,"680200f9"),
        (0x280c638,"08410391"),(0x280cc4c,"280c01d0"),(0x280cc50,"08c12891"),
        (0x280cc54,"080000f9"),(0x280cc58,"08410391"),(0x280cc60,"081801f9"),
        (0x280ccbc,"2a0c01d0"),(0x280ccc0,"4ac12891"),(0x280ccd0,"280502f8"),
        (0x280ccd4,"08c008d1"),(0x280ccd8,"0a0100f9"),(0x280cd2c,"280c01d0"),
        (0x280cd30,"08c12891"),(0x280cd34,"080000f9"),(0x280cd40,"081801f9"),
        (0x280cddc,"290c01d0"),(0x280cde0,"29c12891"),(0x280cdf0,"690200f9"),
        (0x280cdf4,"0a0502f8"),(0x2807a74,"481501f0"),(0x2807a78,"08e143f9"),
        (0x2807a7c,"140140f9"),(0x2807a80,"883a42f9"),(0x2807a84,"000540f9"),
        (0x2807a88,"a2e95894"),(0x2807a8c,"c0030036"))
    for a,h in scene_vptr_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("scene vptr/wait source drift "+hex(a))
    scene_wait_body_specs=((0x3e42110,0x3e421d8,"33118beb445c990e64ab7612145f46d1da0c82a4418ca2027d367514804c07d9"),
        (0x2807fb0,0x28085f8,"d30c6f3e293b027223bcf48ea7e65fd806b00cc5d3d8a97d3ed09ae03625e36b"))
    scene_wait_bodies=[]
    for a,b,h in scene_wait_body_specs:
        data=matched(a,b-a)
        if data is None or sha(data)!=h:raise ValueError("scene wait/middle body drift "+hex(a))
        scene_wait_bodies.append({"entry_rva":hex(a),"end_exclusive_rva":hex(b),"bytes":b-a,"sha256":h})
    scene_wait_expected=(0x5cb580,0x14665a0,0x1468388,0x14dd8d0,0x14dd8f8,0x2807a88,0x2807b58,0x280a468,0x280a504)
    if tuple(int(q["rva"],16) for q in scene_connection_edges["init_wait_predicate"])!=scene_wait_expected:
        raise ValueError("scene wait direct call inventory drift")
    if ptr(0x4ab27c0)!=0x4b93e08:raise ValueError("scene wait actor registry alias drift")
    # Bounded scheduler-neighborhood inventory of record flag writes; not receiver-proven.
    wait_record_stores=[]
    for a in range(0x3e40000,0x3e45000,4):
        w=struct.unpack_from("<I",code,a-start)[0]
        if w&0xffc00000==0x39000000 and ((w>>10)&0xfff)==0x104:
            wait_record_stores.append({"rva":hex(a),"source_register":w&31,"base_register":(w>>5)&31,
                "window":window(a-0x20,0x50)})
    wait_related_targets={0x280c5f0:"scene_constructor",0x3b3c8f0:"scene_base_constructor",
        0x3e421e0:"adjacent_wait_method",0x3f036c0:"wait_loop_helper_a",0x3f04bd0:"wait_loop_helper_b"}
    wait_related_calls={v:[] for v in wait_related_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in wait_related_targets:
            wait_related_calls[wait_related_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    if not any(q["rva"]=="0x280c614" for q in wait_related_calls["scene_base_constructor"]):
        raise ValueError("scene constructor base call missing")
    scene_wait_report={"schema":"acnh303-scene-wait-predicate-v1",
        "primary_address_point":hex(scene_primary_point),"primary_slots":scene_primary_rows,
        "secondary_address_point":hex(scene_secondary_point),"secondary_receiver_offset":0x230,
        "secondary_slots":[{"slot_rva":hex(a),"target_rva":hex(ptr(a))} for a in (0x4992b00,0x4992b08)],
        "vptr_source_checks":[{"rva":hex(a),"bytes":h} for a,h in scene_vptr_checks],
        "bodies":scene_wait_bodies,"wait_direct_calls":scene_connection_edges["init_wait_predicate"],
        "wait_source":{"actor_registry_got":"0x4ab27c0","actor_registry_root":"0x4b93e08",
            "pointer_members":[0x470,8]},
        "predicate_layout":{"counter_member":0x20,"conditional_virtual_call_flag":8,
            "count_member":0x68,"array_member":0x70,"record_signed_flag_member":0x104,
            "empty_array_passes":True,"negative_record_fails":True,"virtual_slots":[0x20,0x28]},
        "bounded_record_store_candidates":wait_record_stores,"related_direct_calls":wait_related_calls,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("scene_constructor",0x280c5f0,0x640),("scene_base_constructor",0x3b3c8f0,0x240),
            ("wait_predicate",0x3e42110,0xc8),("adjacent_wait_method",0x3e421e0,0x180),
            ("actor_registry_init_wait_context",0x2807a74,0x110),
            ("actor_registry_second_wait_context",0x280a450,0xd0),
            ("scene_primary_method_zero",0x281e720,0x158),("scene_primary_method_one",0x281e878,0x68))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Primary vptr and secondary offset bound by original writes, no original class name yet. Predicate semantics for valid initialized count/array and paired virtual calls, not a side-effect-free live memory probe. Same-offset stores only bounded candidates; no proof of map identity, epoch, or runtime control."}
    (out/"arrival_scene_wait_predicate.json").write_text(json.dumps(scene_wait_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_SCENE_WAIT_PREDICATE",json.dumps({"primary_slots":len(scene_primary_rows),"secondary_slots":2,
        "checks":len(scene_vptr_checks),"body_hashes":len(scene_wait_bodies),
        "wait_direct_calls":len(scene_wait_expected),"bounded_record_stores":len(wait_record_stores)}))
    # ActorMgr load-worker publication and the registered wait-record producer.
    # The 12 observed STRB instructions in the bounded scheduler range are not
    # claimed to be exhaustive across the whole executable.
    worker_flag_sites=(0x3e433ec,0x3e435bc,0x3e438bc,0x3e43c08,0x3e43c64,0x3e43c80,
        0x3e43d20,0x3e43d40,0x3e43e68,0x3e43e90,0x3e43edc,0x3e43ef0)
    if tuple(int(q["rva"],16) for q in wait_record_stores)!=worker_flag_sites:
        raise ValueError("bounded worker flag inventory drift")
    actor_load_checks=((0x6400ec,"7f3a02f9"),(0x640f48,"01058052"),(0x640f70,"a8420091"),
        (0x640f74,"a1e300d1"),(0x640f78,"1f1000b9"),(0x640f7c,"087c00a9"),
        (0x640f80,"1ffc01a9"),(0x640f84,"603a02f9"),(0x640f88,"2eae0394"),
        (0x640f8c,"683a42f9"),(0x640f98,"090d40f9"),(0x640fa8,"091140b9"),
        (0x3e433ec,"68120439"),(0x3e435bc,"68120439"),(0x3e438bc,"68120439"),
        (0x3e43c08,"68120439"),(0x3e43c64,"68120439"),(0x3e43c80,"68120439"),
        (0x3e43d20,"68120439"),(0x3e43d40,"6a120439"),
        (0x3e43e68,"68120439"),
        (0x3e43e90,"68120439"),(0x3e43edc,"68120439"),(0x3e43ef0,"68120439"))
    # Check only verified bytes from the prior artifact. Resolve all new
    # function bodies and call sites on the CI copy of the original ELF.
    for a,h in actor_load_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("actor load wait opcode drift "+hex(a))
    worker_targets={0x72c840:"worker_group_initialize",0x3e41cf0:"queue_context_constructor",
        0x3e41f00:"queue_context_initialize",0x3e433b0:"worker_constructor_a",
        0x3e43570:"worker_constructor_b",0x3e4388c:"worker_register",0x3e43bb0:"worker_execute",
        0x3e42eb0:"queue_take",0x3e42690:"queue_signal_idle",0x3e421e0:"queue_wait_method"}
    worker_edges={v:[] for v in worker_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in worker_targets:
            worker_edges[worker_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x640f88,0x72c840),(0x3e43d24,0x3e42eb0),(0x3e43e74,0x3e42690),(0x3e43ee0,0x3e42690)):
        if not any(q["rva"]==hex(a) for q in worker_edges[worker_targets[t]]):
            raise ValueError("actor load wait call control drift "+hex(a))
    worker_refs={v:[] for v in worker_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in worker_targets and ptr(a)==t:
            worker_refs[worker_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    worker_group_internal_calls=[q for v in ("queue_context_constructor","queue_context_initialize","worker_register")
        for q in worker_edges[v] if 0x72c840<=int(q["rva"],16)<0x72ce80]
    for v in ("queue_context_constructor","queue_context_initialize","worker_register"):
        if not any(0x72c840<=int(q["rva"],16)<0x72ce80 for q in worker_edges[v]):
            raise ValueError("worker group registration edge missing "+v)
    actor_load_wait_report={"schema":"acnh303-actor-load-wait-workers-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in actor_load_checks],
        "actor_group":{"root_rva":"0x4b93e08","member":0x470,"allocation_size":0x28,
            "publish_rva":"0x640f84","initialize_rva":"0x72c840","context_member":8,
            "worker_count_member":0x10,"worker_array_member":0x18,"additional_object_member":0x20,
            "original_worker_names":["ActorLoad1","ActorLoad2"]},
        "context_c_layout":{"allocation_size":0xc0,"flags":8,"queue_count":0x20,
            "category_count":0x28,"category_array":0x30,"category_stride":0x40,
            "idle_event":0x58,"record_count":0x68,"record_capacity":0x6c,"record_array":0x70},
        "record_c_layout":{"vtable_candidate":"0x4aa9180","message_queue":0x30,"flags":0x104,
            "current_job":0x108,"interval":0x110,"remaining":0x114,"event_a":0x140,
            "event_b":0x170,"context":0x180},
        "bounded_flag_stores":wait_record_stores,"direct_edges":worker_edges,
        "relocation_references":worker_refs,"group_internal_calls":worker_group_internal_calls,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("actor_group_publication",0x640f30,0x100),("worker_group_initialize",0x72c840,0x640),
            ("queue_context_constructor",0x3e41cf0,0x150),("queue_context_initialize",0x3e41f00,0x210),
            ("worker_register",0x3e4388c,0x1e4),("worker_execute",0x3e43bb0,0x350),
            ("queue_take",0x3e42eb0,0x3e0),("queue_signal_idle",0x3e42690,0x1ac))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"C export binds the group context to registered worker objects and actual job execution. Layout labels are research names, not original classes. Capacity gate can reject registration; no runtime worker count/queue snapshot or island identity. Bounded immediate stores are not an exhaustive dataflow inventory."}
    (out/"arrival_actor_load_wait_workers.json").write_text(json.dumps(actor_load_wait_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ACTOR_LOAD_WAIT_WORKERS",json.dumps({"checks":len(actor_load_checks),
        "flag_stores":len(worker_flag_sites),"group_internal_calls":len(worker_group_internal_calls),
        "direct_edges":{k:len(v) for k,v in worker_edges.items()},
        "relocation_references":{k:len(v) for k,v in worker_refs.items()}}))
    # Separate session admission validation from active field ownership.
    # Positives and body hash are from verified artifact 15463976627.
    identity_domain_checks=((0x1c41c78,"7fba03f9"),(0x1c41c7c,"7fb603f9"),
        (0x1c41c80,"7fb203f9"),(0x1c41c84,"7fae03f9"),(0x1c41c88,"7faa03f9"),
        (0x1c41c8c,"7fa603f9"),(0x1c4f91c,"016d44b9"),(0x1c4f92c,"0107aa97"),
        (0x1c4f934,"68ae03f9"),(0x1c4f93c,"69b203f9"),(0x1c4f944,"68b603f9"),
        (0x1c4f94c,"6aba03f9"),(0x1c4f950,"68a603f9"),(0x1c4f954,"69aa03f9"),
        (0x1c4e224,"29518252"),(0x1c4e228,"2900a072"),(0x1c4e288,"8ed32094"),
        (0x1c4e2cc,"2b094079"),(0x1c4e2d4,"0b094079"),(0x1c4e314,"280140b9"),
        (0x1c4e348,"a9a643f9"),(0x1c4e34c,"acaa43f9"),(0x1c4e360,"a9ae43f9"),
        (0x1c4e36c,"acb243f9"),(0x1c4e378,"a9b643f9"),(0x1c4e384,"abba43f9"),
        (0x1c4e38c,"c0110054"),(0x1c4e5c4,"20008052"),(0x1c65598,"06a3ff97"),
        (0x1c6559c,"800c0036"),(0x1c655a8,"89620139"),(0x1c655b0,"882600f9"),
        (0x1c96724,"17a12091"),(0x1c9672c,"16c10991"),(0x1c96760,"69040034"),
        (0x1c96768,"29040034"),(0x1c967a0,"e0020054"),(0x25692e0,"1f010071"),
        (0x25692f0,"33008052"),(0x25693a0,"2a020034"),(0x25693a8,"ea010034"))
    for a,h in identity_domain_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("identity domain opcode drift "+hex(a))
    identity_body_specs=((0x1c4e1b0,0x1c4e5cc,"cb89f7ed416627ff03d3de3078d738ad4afd5a4f5f400afd9e4b792ca3941da0"),
        (0x1c9669c,0x1c96830,"44586dd7ed598ef1b489ad8acfb6304c61d0c4e29b5a7f78911df500ec021eb9"))
    identity_bodies=[]
    for a,b,h in identity_body_specs:
        data=matched(a,b-a)
        if data is None or sha(data)!=h:raise ValueError("identity bounded body drift "+hex(a))
        identity_bodies.append({"entry_rva":hex(a),"end_exclusive_rva":hex(b),"sha256":h,"bytes":b-a})
    identity_targets={0x1c4f8e4:"session_record_refresh",0x6d1530:"session_record_generator",
        0x1c4e1b0:"session_admission_check",0x1c9669c:"raw_data_check",0x25692d0:"backend_compare",
        0x121daa0:"current_field_select",0x11aa334:"field_factory_dispatch"}
    identity_edges={v:[] for v in identity_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in identity_targets:
            identity_edges[identity_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x1c4f92c,0x6d1530),(0x1c65598,0x1c4e1b0),(0x1c9daf4,0x1c9669c),(0x12633a4,0x121daa0)):
        if not any(q["rva"]==hex(a) for q in identity_edges[identity_targets[t]]):
            raise ValueError("identity domain call positive missing "+hex(a))
    # Bounded same-offset STR/LDR and STP/LDP candidate scan. Not receiver proof.
    session_record_candidates=[]
    for a in range(0x1c40000,0x1c70000,4):
        w=struct.unpack_from("<I",code,a-start)[0]
        if w&0xffc00000 in (0xf9000000,0xf9400000):
            offset=((w>>10)&0xfff)*8
            if 0x748<=offset<0x778:
                session_record_candidates.append({"rva":hex(a),"offset":hex(offset),"kind":"scalar",
                    "window":window(a-0x10,0x28)})
        elif w&0xffc00000 in (0xa9000000,0xa9400000):
            offset=((w>>15)&0x7f)
            if offset&64:offset-=128
            offset*=8
            if 0x748<=offset<0x778:
                session_record_candidates.append({"rva":hex(a),"offset":hex(offset),"kind":"pair",
                    "window":window(a-0x10,0x28)})
    session_reset_sites={0x1c41c78,0x1c41c7c,0x1c41c80,0x1c41c84,0x1c41c88,0x1c41c8c}
    session_refresh_sites={0x1c4f934,0x1c4f93c,0x1c4f944,0x1c4f94c,0x1c4f950,0x1c4f954}
    if not (session_reset_sites|session_refresh_sites)<={int(q["rva"],16) for q in session_record_candidates}:
        raise ValueError("session record store controls missing")
    identity_report={"schema":"acnh303-identity-domain-separation-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in identity_domain_checks],
        "body_ranges":identity_bodies,"direct_edges":identity_edges,"session_record_candidates":session_record_candidates,
        "session_record":{"offset":0x748,"size":0x30,"source_member":0x46c,
            "source_root":"0x527d558","reset_sites":[hex(a) for a in sorted(session_reset_sites)],
            "refresh_sites":[hex(a) for a in sorted(session_refresh_sites)],
            "compare_rva":"0x1c4e1b0","callsite":"0x1c65598",
            "state_mask":0x11289,"failure_codes":[1,2,3,4],
            "classification":"session admission data; not verified map identity or unique generation"},
        "identity_domains":{"backend_descriptor_offset":0xe7270,"player_descriptor_offset":0x17bc8,
            "raw_data_offset":0x1e3828,"strong_compare_bytes":24,"fallback_compare_bytes":4,
            "current_field_member":0x1f8,"selector_can_reuse":True},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("session_record_refresh",0x1c4f8e4,0x80),("admission_call_context",0x1c65400,0x700),
            ("raw_data_check",0x1c9669c,0x194),("backend_compare",0x25692d0,0x154),
            ("current_field_select",0x121daa0,0x388),("field_factory_dispatch",0x11aa334,0x120))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Session record source and comparison observed; no credential derivation or external call. Bounded same-offset access candidates do not establish all writers. Backend and player comparisons have weak/zero shortcuts. No active map ownership, fresh epoch or live identity assertion."}
    (out/"arrival_identity_domain_separation.json").write_text(json.dumps(identity_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_IDENTITY_DOMAIN_SEPARATION",json.dumps({"checks":len(identity_domain_checks),
        "body_ranges":len(identity_bodies),"session_record_candidates":len(session_record_candidates),
        "direct_edges":{k:len(v) for k,v in identity_edges.items()}}))
    # Cross-check the receiving allocation, descriptor graph, and layer consumers.
    # Exact positives taken from the downloaded artifact 15463999978.
    receive_provenance_checks=(
        (0x25fd7c8,"15888752"),(0x25fd7cc,"750ba072"),(0x25fd800,"960a00f9"),
        (0x25fd864,"960e00f9"),(0x25fd8cc,"023a0094"),(0x25fd8dc,"951200f9"),
        (0x25fda94,"882641a9"),(0x25fda98,"801e00f9"),(0x25fda9c,"08a400a9"),
        (0x25fdb04,"801240f9"),(0x25fdb08,"820a40f9"),(0x25fdb0c,"5909fd97"),
        (0x25fdb10,"800642a9"),(0x25fdb14,"8709fd97"),(0x25fdb20,"149900f9"),
        (0x2540084,"020400f9"),(0x25400a0,"940e40f9"),(0x25400bc,"edffff97"),
        (0x2540110,"880a00f9"),(0x2540114,"f3ffff97"),
        (0x2625c18,"000840f9"),(0x2625fd0,"00888752"),(0x2625fd4,"600ba072"),
        (0x25f5058,"15d840a9"),(0x25f5064,"a0020054"),(0x25f5084,"fb3c6494"),
        (0x25f50c0,"684e1139"),(0x12673b0,"009940f9"),(0x12673bc,"081d40f9"),
        (0x12673d4,"00411a91"),(0x1267454,"00011c91"),
        (0x11cc4d8,"8db202a9"),(0x11cc508,"4e600094"),
        (0x261157c,"00248052"),(0x2611584,"00188052"),(0x261158c,"080840f9"),
        (0x2611594,"2908091b"),(0x2611598,"00cd298b"),
        (0x11e4c04,"1b7eb494"),(0x1c5ec40,"c00600b4"),(0x1c5ed18,"20008052"))
    for a,h in receive_provenance_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("receive provenance opcode drift "+hex(a))
    receive_slot_specs=((0x498a740,0x2625c18),(0x498a768,0x2625c40),
        (0x498a770,0x2625c48),(0x498a7b8,0x2625fd0),
        (0x498cbd8,0x261157c),(0x498cbe0,0x2611584),(0x498cbe8,0x261158c))
    for a,t in receive_slot_specs:
        if ptr(a)!=t:raise ValueError("receive provenance slot drift "+hex(a))
    provenance_targets={0x2540070:"recursive_buffer_bind",0x2540130:"recursive_protection_bind",
        0x25400e0:"recursive_offset_propagate",0x260c0d4:"common_descriptor_constructor",
        0x26108d0:"island_child_constructor",0x25f5030:"copy_activate",
        0x1158ab0:"field_bind",0x1159024:"field_snapshot",0x11e4b00:"layer_snapshot"}
    provenance_edges={v:[] for v in provenance_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in provenance_targets:
            provenance_edges[provenance_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    provenance_positives=((0x25fdb0c,0x2540070),(0x25fdb14,0x2540130),
        (0x25fd8cc,0x260c0d4),(0x25fa204,0x260c0d4),
        (0x25400bc,0x2540070),(0x2540114,0x25400e0))
    provenance_positives+=tuple((a,0x11e4b00) for a in range(0x1159094,0x1159335,0x60))
    for a,t in provenance_positives:
        if not any(q["rva"]==hex(a) for q in provenance_edges[provenance_targets[t]]):
            raise ValueError("receive provenance direct positive missing "+hex(a))
    copy_size=0x5b3c40; layer_size=288*192*8
    raw_ranges=[{"name":"item_layer_0","offset":0x22f3f0,"size":layer_size},
                {"name":"item_layer_1","offset":0x22f3f0+layer_size,"size":layer_size}]
    for q in raw_ranges:
        if q["offset"]+q["size"]>copy_size:raise ValueError("layer outside copy span")
    receive_provenance_report={"schema":"acnh303-mainfield-receive-provenance-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in receive_provenance_checks],
        "slots":[{"slot_rva":hex(a),"target_rva":hex(t)} for a,t in receive_slot_specs],
        "direct_edges":provenance_edges,"positive_edges":[{"rva":hex(a),"target":hex(t)} for a,t in provenance_positives],
        "constructor_binding":{"backend_primary":0x10,"backend_secondary":0x18,"backend_descriptor":0x20,
            "backend_copy_descriptor":0x38,"descriptor_base":8,"descriptor_offset":0x10,"descriptor_protection":0x28,
            "copy_source":8,"copy_destination":0x10,"copy_size":copy_size,
            "initial_descriptor_base":"primary","initial_receive_buffer":"primary","copy_can_skip":True},
        "layer_ranges":raw_ranges,"field_cache":{"layer_count":8,"snapshot_call_sites":[hex(a) for a in range(0x1159094,0x1159335,0x60)]},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("replacement_constructor_binding",0x25fd7b0,0x380),("recursive_buffer_bind",0x2540070,0x68),
            ("recursive_protection_bind",0x2540130,0x90),("copy_activate",0x25f5030,0x190),
            ("grid_layer0_resolver",0x1267360,0x80),("grid_layer1_resolver",0x12673e0,0x80),
            ("layer_snapshot",0x11e4b00,0x418),("field_snapshot",0x1159024,0x328),
            ("terrain_factory",0x11cfbb0,0x1d0),("terrain_allocate",0x12817c0,0x2c0))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Construction binds receive and descriptor tree to the same primary buffer. No proof of runtime pointer equality or complete fresh receive. Item-grid span is not a complete terrain format or current map identity; cache snapshots can lag. No live reads, writes, or game calls."}
    (out/"arrival_mainfield_receive_provenance.json").write_text(json.dumps(receive_provenance_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_MAINFIELD_RECEIVE_PROVENANCE",json.dumps({"checks":len(receive_provenance_checks),
        "slots":len(receive_slot_specs),"positive_edges":len(provenance_positives),"windows":len(receive_provenance_report["focus"])}))
    # Field cache caller and derived terrain records: original artifact 15465347280.
    cache_terrain_checks=(
        (0x1284c40,"e00314aa"),(0x1284c44,"e1031faa"),(0x1284c48,"f750fb97"),
        (0x1284c50,"bf51fb97"),(0x1284c58,"d6060011"),
        (0x1159034,"143040f9"),(0x1159098,"743640f9"),(0x11590f8,"743a40f9"),
        (0x1159158,"743e40f9"),(0x11591b8,"744240f9"),(0x1159218,"744640f9"),
        (0x1159278,"744a40f9"),(0x11592d8,"734e40f9"),
        (0x12817e8,"160d8052"),(0x12819a8,"13f0ff97"),(0x1281a0c,"89050094"),
        (0x128312c,"32eaff97"),(0x1281e5c,"59efff97"),(0x1281f40,"20efff97"),
        (0x1282288,"4eeeff97"),(0x12820b0,"350caf94"),(0x12820fc,"220caf94"),
        (0x1282154,"0c0caf94"),(0x1282180,"1800af94"),
        (0x127dbc0,"280040f9"),(0x127dbf4,"0910c079"),(0x127dbfc,"0814c079"),
        (0x127dc0c,"0b0c40b9"),(0x127dc20,"0a0c00b9"),(0x127dc30,"805640f9"),
        (0x127dc70,"9530fe97"),(0x127dc88,"68420039"))
    for a,h in cache_terrain_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("cache terrain original opcode drift "+hex(a))
    prior_bind_counts={"recursive_buffer_bind":78,"recursive_protection_bind":52,
        "recursive_offset_propagate":602,"common_descriptor_constructor":3,
        "island_child_constructor":1,"copy_activate":3,"field_bind":1,"field_snapshot":1,"layer_snapshot":10}
    for k,count in prior_bind_counts.items():
        if len(provenance_edges[k])!=count:raise ValueError("descriptor call inventory drift "+k)
    cache_terrain_targets={0x1284940:"field_cache_rebuild_dispatch",
        0x121e120:"indexed_field_rebuild",0x115934c:"field_cache_select_after_snapshot",
        0x1158c6c:"field_release",0x12817c0:"terrain_allocate",
        0x127d9f4:"terrain_init_cell",0x1283030:"terrain_secondary_init",
        0x127dbc0:"terrain_update_cell",0x1281db0:"terrain_refresh_dirty",
        0x1281fa0:"terrain_refresh_all",0x12822a0:"terrain_worker_entry",
        0x1209ec4:"terrain_field_lookup",0x3e45184:"parallel_submit",0x3e421e0:"parallel_wait"}
    cache_terrain_edges={v:[] for v in cache_terrain_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in cache_terrain_targets:
            cache_terrain_edges[cache_terrain_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    cache_terrain_positives=((0x1284c50,0x115934c),(0x11cfcac,0x12817c0),
        (0x12819a8,0x127d9f4),(0x1281a0c,0x1283030),(0x128312c,0x127d9f4),
        (0x1281e5c,0x127dbc0),(0x1281f40,0x127dbc0),(0x1282288,0x127dbc0),
        (0x127dc70,0x1209ec4),(0x12820b0,0x3e45184),(0x12820fc,0x3e45184),
        (0x1282154,0x3e45184),(0x1282180,0x3e421e0))
    for a,t in cache_terrain_positives:
        if not any(q["rva"]==hex(a) for q in cache_terrain_edges[cache_terrain_targets[t]]):
            raise ValueError("cache terrain call positive missing "+hex(a))
    cache_terrain_refs={v:[] for v in cache_terrain_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in cache_terrain_targets and ptr(a)==t:
            cache_terrain_refs[cache_terrain_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    # Enumerate direct calls to the descriptor tree API, retaining separate
    # evidence for known creation paths and unresolved candidates.
    bind_groups={"self_recursion":[],"field_construction_region_candidates":[],
        "save_backend_region_candidates":[],"other_candidates":[]}
    for q in provenance_edges["recursive_buffer_bind"]:
        a=int(q["rva"],16)
        key=("self_recursion" if a==0x25400bc else
             "field_construction_region_candidates" if 0x11a0000<=a<0x11e0000 else
             "save_backend_region_candidates" if 0x25e0000<=a<0x2640000 else "other_candidates")
        bind_groups[key].append(q)
    cache_terrain_report={"schema":"acnh303-field-cache-terrain-provenance-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in cache_terrain_checks],
        "prior_direct_edge_counts":prior_bind_counts,"direct_edges":cache_terrain_edges,
        "relocation_references":cache_terrain_refs,
        "positive_edges":[{"rva":hex(a),"target":hex(t)} for a,t in cache_terrain_positives],
        "field_cache_c_layout":{"dispatcher":"0x1284940","index_count":57,"condition_byte":1,
            "current_field_member":0x1f8,"indexed_field_base":0x30,"skip_current_flag_member":8,
            "field_layer_members":list(range(0x60,0xa0,8)),
            "layer_resolver_member":0x28,"layer_snapshot_base":0x130,"layer_snapshot_stride":0x30,
            "layer_snapshot_selector":0x190,"layer_cached_value":0x198,"layer_method_index":0x1a4},
        "terrain_c_layout":{"factory_default_dimensions":[48,48],"record_size":0x68,
            "record_count_member":0x30,"record_array_member":0x38,
            "record_coordinate_members":[8,10],"record_flags_member":0xc,
            "source_context_member":0x10,"field_source_member":0xa8,
            "record_secondary_bit":22,"parallel_index_member":0x78,
            "parallel_task_name":"AsysParalellExecutor"},
        "bind_groups":bind_groups,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("cache_rebuild_dispatch",0x1284940,0x440),("indexed_field_rebuild",0x121e120,0x250),
            ("cache_select_after_snapshot",0x115934c,0x240),("terrain_factory",0x11cfbb0,0x104),
            ("terrain_allocate",0x12817c0,0x2c0),("terrain_init_cell",0x127d9f4,0x1cc),
            ("terrain_update_entry",0x127dbc0,0x250),("terrain_refresh_dirty",0x1281db0,0x1f0),
            ("terrain_refresh_all",0x1281fa0,0x300),("terrain_worker",0x12822a0,0x170))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"C export confirms actual Field layer members +60..98, correcting the previous prose table. Dispatcher may skip current field and processes cached scenes. Terrain records are derived from field data and resources, not an identity value. Bind groups are address-region candidates only; no exhaustive interprocedural dataflow or live generation proof."}
    (out/"arrival_field_cache_terrain_provenance.json").write_text(json.dumps(cache_terrain_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_FIELD_CACHE_TERRAIN_PROVENANCE",json.dumps({"checks":len(cache_terrain_checks),
        "positive_edges":len(cache_terrain_positives),"bind_groups":{k:len(v) for k,v in bind_groups.items()},
        "direct_edges":{k:len(v) for k,v in cache_terrain_edges.items()},
        "relocation_references":{k:len(v) for k,v in cache_terrain_refs.items()}}))
    # Verified source relationship in artifact 15465169668 and C exports.
    terrain_source_checks=((0x1158c24,"282c40f9"),(0x1158c2c,"085400f9"),
        (0x1158c30,"293040f9"),(0x1158c34,"092d00f9"),(0x1158c38,"283040f9"),
        (0x1158c3c,"680000b4"),(0x1158c40,"085800f9"),(0x1158c44,"000900f9"),
        (0x127dc24,"340040f9"),(0x127dc28,"4b30b037"),(0x127dc30,"805640f9"),
        (0x127dc38,"0a1840b9"),(0x127dc40,"0b2840b9"),(0x127dc4c,"091c40b9"),
        (0x127dc58,"092c40b9"),(0x127dc64,"a88301d1"),(0x127dc68,"e1430091"),
        (0x127dc70,"9530fe97"),(0x127dc74,"a8c35a38"),(0x127dc88,"68420039"),
        (0x720bd0,"ff6700b9"),(0x720bd4,"e8c30079"),(0x720dd8,"ff0f00b9"),
        (0x720ddc,"e8130079"),(0x7210d8,"bf1f00b9"),(0x7210dc,"a8330079"),
        (0x721544,"ff0f00b9"),(0x721548,"f3130079"),(0xbb21c4,"bf330079"),
        (0xbb21c8,"bf1f00b9"),(0x25e32a8,"ff530079"),(0x25e32ac,"e82f00b9"),
        (0x25e36e8,"ff230079"),(0x25e36f0,"e81700b9"),(0x25e5ec0,"ff130279"),
        (0x25e5ec4,"e80f01b9"))
    for a,h in terrain_source_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("terrain source opcode drift "+hex(a))
    expected_dispatch=(0x720bd8,0x720de0,0x7210e0,0x72154c,0x7230c0,0xbb21cc,
        0x25e32b0,0x25e36f4,0x25e5ec8)
    expected_lookups=(0x846b40,0x11e08f0,0x1210034,0x1218130,0x1218434,0x1218704,
        0x12189e8,0x1218b0c,0x1218dc8,0x1219514,0x1265c14,0x127a668,0x127dc70,
        0x1288cdc,0x128a23c,0x21e5030,0x21eba18,0x21ec1cc,0x21ec9fc,0x21ecbe4,0x2a5811c)
    for name,expected in (("field_cache_rebuild_dispatch",expected_dispatch),("terrain_field_lookup",expected_lookups)):
        if tuple(int(q["rva"],16) for q in cache_terrain_edges[name])!=expected:
            raise ValueError("terrain source direct inventory drift "+name)
    terrain_source_targets={0x120d468:"terrain_record_decode",0x1211710:"terrain_aux_bind",
        0x1158ab0:"field_bind",0x11cfbb0:"terrain_factory",0x1209ec4:"terrain_lookup"}
    terrain_source_edges={v:[] for v in terrain_source_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in terrain_source_targets:
            terrain_source_edges[terrain_source_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a,t in ((0x116eb98,0x1211710),(0x11ddcc8,0x1211710),(0x127dc70,0x1209ec4)):
        if not any(q["rva"]==hex(a) for q in terrain_source_edges[terrain_source_targets[t]]):
            raise ValueError("terrain source direct positive missing "+hex(a))
    decode_calls=[q for q in terrain_source_edges["terrain_record_decode"]
        if 0x1209ec4<=int(q["rva"],16)<0x1209fa8]
    if not decode_calls:raise ValueError("terrain lookup decoder edge missing")
    terrain_source_refs={v:[] for v in terrain_source_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in terrain_source_targets and ptr(a)==t:
            terrain_source_refs[terrain_source_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    # Candidate field-side resolver stores in a bounded factory region:
    # no receiver tracking is implied by a matching immediate offset.
    terrain_resolver_candidates=[]
    for a in range(0x11aa000,0x11de000,4):
        w=struct.unpack_from("<I",code,a-start)[0]
        if w&0xffc00000==0xf9000000 and ((w>>10)&0xfff)*8 in (0x10,0x38,0xa8,0xb0):
            terrain_resolver_candidates.append({"rva":hex(a),"offset":((w>>10)&0xfff)*8,
                "source_register":w&31,"receiver_register":(w>>5)&31})
    terrain_source_report={"schema":"acnh303-terrain-source-binding-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in terrain_source_checks],
        "dispatch_arguments":[{"rva":hex(a),"byte0":b,"byte1":c,"classification":d}
            for a,b,c,d in ((0x720bd8,1,0,0),(0x720de0,1,0,0),(0x7210e0,1,0,0),
                (0x72154c,1,0,0),(0x7230c0,None,None,None),(0xbb21cc,0,0,0),
                (0x25e32b0,0,0,1),(0x25e36f4,0,0,1),(0x25e5ec8,0,0,1))],
        "lookup_calls":[hex(a) for a in expected_lookups],
        "field_bind_c_layout":{"input_terrain_member":0x60,"field_terrain_member":0xb0,
            "terrain_field_backlink":0x10,"input_source_member":0x58,"field_source_member":0xa8,
            "source_terrain_backlink":0x58},
        "lookup_c_layout":{"source_resolver":0x38,"source_origin":[0x18,0x1c],
            "source_bounds_max":[0x28,0x2c],"descriptor_base":8,"descriptor_protection":0x28,
            "dimension_slots":[0x18,0x20],"record_address_slot":0x28,
            "out_of_range_axis_fallback":0,"decode_rva":"0x120d468",
            "copied_member_offsets":[0,2,4,6,8,10,12],"last_byte_clamp":{"greater_than":5,"replacement":4}},
        "direct_edges":terrain_source_edges,"relocation_references":terrain_source_refs,
        "lookup_decoder_edges":decode_calls,"bounded_resolver_store_candidates":terrain_resolver_candidates,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("terrain_source_lookup",0x1209ec4,0xe0),("terrain_record_decode",0x120d468,0x150),
            ("terrain_aux_bind",0x1211710,0x200),("field_bind",0x1158ab0,0x1bc),
            ("cache_dispatch_dynamic_argument",0x723000,0x180),
            ("cache_dispatch_first_group",0x720a00,0x250),("cache_dispatch_save_context_a",0x25e3100,0x250),
            ("cache_dispatch_save_context_b",0x25e3500,0x240),("cache_dispatch_save_context_c",0x25e5d00,0x240))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Field/Terrain backlink is statically bound, not a live ownership or generation observation. Lookup reads a resolved descriptor and decodes fields; actual resolver class and raw backing offset are not yet known. Candidate stores are not receiver-proven. No original map ID or runtime arrival assertion."}
    (out/"arrival_terrain_source_binding.json").write_text(json.dumps(terrain_source_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_TERRAIN_SOURCE_BINDING",json.dumps({"checks":len(terrain_source_checks),
        "dispatch_calls":len(expected_dispatch),"lookup_calls":len(expected_lookups),
        "decoder_calls_from_lookup":len(decode_calls),"resolver_store_candidates":len(terrain_resolver_candidates)}))
    # MainField source constructor and the original landmaking descriptor getter.
    # Opcode controls from artifact 15466469369; vtable targets are resolved on CI.
    landmaking_checks=((0x11cc59c,"086d41f9"),(0x11cc5a0,"29ed42f9"),
        (0x11cc5e8,"88c70190"),(0x11cc5ec,"080140f9"),(0x11cc5f4,"08410091"),
        (0x11cc5f8,"888e03f8"),(0x11cc5fc,"996b0294"),(0x11cc604,"080d40f9"),
        (0x11cc608,"00013fd6"),(0x11cc618,"080140f9"),(0x11cc61c,"00013fd6"),
        (0x11cc624,"081140f9"),(0x11cc628,"00013fd6"),(0x11cc638,"69220329"),
        (0x11cc654,"69220529"),(0x1267460,"681002b0"),(0x1267478,"094d5139"),
        (0x1267480,"69010037"),(0x126748c,"081d40f9"),(0x1267494,"08c00191"),
        (0x12674b0,"009940f9"),(0x12674bc,"081d40f9"),(0x12674d0,"08584491"),
        (0x12674d4,"00413191"),(0x12674d8,"c0035fd6"),(0x723080,"28008052"),
        (0x723084,"e80b00b9"),(0x723098,"080142b9"),(0x7230bc,"e0130091"),
        (0x7230c0,"20862d94"))
    for a,h in landmaking_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("landmaking source opcode drift "+hex(a))
    if ptr(0x488c590)!=0x11cc524:raise ValueError("MainField source factory slot drift")
    landmaking_wrapper_base=ptr(0x4abc000)
    if landmaking_wrapper_base is None:raise ValueError("landmaking wrapper GOT unavailable")
    landmaking_wrapper_point=landmaking_wrapper_base+0x10
    # C export 027108d0 records the following raw descriptor address point.
    landmaking_descriptor_point=0x488bde8
    landmaking_slots=[]
    landmaking_methods={}
    for name,base,offsets in (("source_resolver",landmaking_wrapper_point,(0,8,0x10)),
        ("raw_descriptor",landmaking_descriptor_point,(0,8,0x10,0x18,0x20,0x28))):
        for offset in offsets:
            a=base+offset;t=ptr(a)
            is_code=bool(t is not None and start<=t<end and t%4==0)
            landmaking_slots.append({"name":name,"slot_rva":hex(a),"offset":hex(offset),
                "target_rva":hex(t) if t is not None else None,"executable":is_code})
            if is_code:landmaking_methods.setdefault(t,[]).append({"name":name,"offset":hex(offset)})
    for a in (landmaking_wrapper_point,landmaking_descriptor_point+0x18,
        landmaking_descriptor_point+0x20,landmaking_descriptor_point+0x28):
        t=ptr(a)
        if t is None or not(start<=t<end and t%4==0):raise ValueError("landmaking virtual slot missing "+hex(a))
    landmaking_targets={0x1267460:"landmaking_descriptor_resolve",0x11cc524:"landmaking_source_factory",
        0x26108d0:"island_child_constructor",0x722f90:"cache_dispatch_dynamic_parent"}
    landmaking_edges={v:[] for v in landmaking_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in landmaking_targets:landmaking_edges[landmaking_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    if not any(q["rva"]=="0x11cc5fc" for q in landmaking_edges["landmaking_descriptor_resolve"]):
        raise ValueError("landmaking direct factory resolution missing")
    landmaking_refs={v:[] for v in landmaking_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in landmaking_targets and ptr(a)==t:
            landmaking_refs[landmaking_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    landmaking_range_start=0x22f3f0+0xdb600
    landmaking_next_member=0x22f3f0+0x100200
    if not (0<landmaking_range_start<landmaking_next_member<=0x5b3c40):
        raise ValueError("landmaking C constructor offsets outside receive allocation")
    if 0x1cec4*8+0x5ec6*8!=0x116c50:raise ValueError("landmaking descriptor member mismatch")
    landmaking_report={"schema":"acnh303-landmaking-descriptor-binding-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in landmaking_checks],
        "factory":{"slot_rva":"0x488c590","target_rva":"0x11cc524","source_size":0x60,
            "source_resolver_member":0x38,"wrapper_got":"0x4abc000",
            "wrapper_address_point":hex(landmaking_wrapper_point),"descriptor_resolver":"0x1267460"},
        "descriptor_c_layout":{"common_child_member":0x1cec4*8,"child_descriptor_member":0x5ec6*8,
            "common_descriptor_member":0x116c50,"raw_descriptor_address_point":hex(landmaking_descriptor_point),
            "raw_child_base":0x22f3f0,"raw_child_offset":0xdb600,"raw_offset":landmaking_range_start,
            "next_raw_member_offset":landmaking_next_member,"candidate_span":landmaking_next_member-landmaking_range_start,
            "candidate_geometry":[112,96,14],"geometry_confirmed":False},
        "slots":landmaking_slots,"resolved_method_windows":[{"rva":hex(a),"slots":v,"window":window(a,0x80)}
            for a,v in sorted(landmaking_methods.items())],
        "dynamic_dispatch_c_layout":{"entry_rva":"0x722f90","call_rva":"0x7230c0",
            "byte0":0,"byte1":"input==6","classification":"0 or 1; scene classification conditions",
            "excluded_input_values_for_classification":[7,8,9]},
        "direct_edges":landmaking_edges,"relocation_references":landmaking_refs,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("dynamic_parent_context",0x722f90,0x2c0),("landmaking_source_factory",0x11cc524,0x140),
            ("landmaking_descriptor_resolver",0x1267460,0x7c),("island_child_constructor_context",0x26108d0,0x1400))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Raw offset follows C constructor nesting and descriptor offset binding; candidate span ends at next initialized member and is not yet confirmed grid extent. Actual vtable method outputs must be inspected. Dynamic dispatch C argument mode 6 does not prove runtime network mapping or target identity."}
    (out/"arrival_landmaking_descriptor_binding.json").write_text(json.dumps(landmaking_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_LANDMAKING_DESCRIPTOR_BINDING",json.dumps({"checks":len(landmaking_checks),
        "slots":len(landmaking_slots),"methods":len(landmaking_methods),
        "direct_edges":{k:len(v) for k,v in landmaking_edges.items()}}))
    # Confirm actual virtual geometry methods and wrapper function-pointer binding
    # from verified artifact 15478308141. Model checks are not native execution.
    land_geometry_slots=((0x488b8c0,0x11ac2a0),(0x488b8c8,0x11ac2b0),
        (0x488b8d0,0x11ac348),(0x488bde8,0x6e9b64),(0x488bdf0,0x11c428c),
        (0x488bdf8,0x11b6a9c),(0x488be00,0x11c42ec),(0x488be08,0x11c42f4),
        (0x488be10,0x11c42fc),(0x4abc0d0,0x1267460),(0x4ab4fd0,0x722f90))
    for a,t in land_geometry_slots:
        if ptr(a)!=t:raise ValueError("land geometry relocation drift "+hex(a))
    land_geometry_checks=((0x11ac2a0,"000440f9"),(0x11ac2a4,"400000b4"),
        (0x11ac2a8,"00001fd6"),(0x11ac2ac,"c0035fd6"),(0x11ac348,"20008052"),
        (0x11ac34c,"c0035fd6"),(0x11c42ec,"000e8052"),(0x11c42f0,"c0035fd6"),
        (0x11c42f4,"000c8052"),(0x11c42f8,"c0035fd6"),
        (0x11c42fc,"080840f9"),(0x11c4300,"090c8052"),(0x11c4304,"ca018052"),
        (0x11c4308,"2908091b"),(0x11c430c,"20212a9b"),(0x11c4310,"c0035fd6"),
        (0x11cc5d0,"296940f9"),(0x11cc5f0,"092000f9"),(0x11cc5f8,"888e03f8"),
        (0x11cc60c,"880240f9"),(0x11cc614,"e00314aa"),(0x11cc61c,"00013fd6"),
        (0x722c48,"f30740b9"),(0x722c4c,"7f0a0071"),(0x722c50,"60000054"),
        (0x722c54,"e00313aa"),(0x722c58,"ce000094"),
        (0x722fb8,"7f1a0071"),(0x722fc0,"e8179f1a"),(0x722fc4,"ff130039"),
        (0x722fc8,"e8170039"),(0x7230bc,"e0130091"),(0x7230c0,"20862d94"))
    for a,h in land_geometry_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("land geometry opcode drift "+hex(a))
    if tuple(int(q["rva"],16) for q in landmaking_edges["cache_dispatch_dynamic_parent"])!=(0x722c58,):
        raise ValueError("dynamic parent direct inventory drift")
    # Derive a bounded coordinate model from the exact constant-return and MADD/SMADDL
    # bodies. Exhaustive legal-coordinate checks are software invariants only.
    land_width,land_height,land_stride=112,96,14
    land_begin,land_end=0x30a9f0,0x32f5f0
    land_indices=set()
    for x in range(land_width):
        for y in range(land_height):
            index=x*land_height+y
            address=land_begin+index*land_stride
            if index in land_indices or not(land_begin<=address and address+land_stride<=land_end):
                raise ValueError("land geometry model collision or range violation")
            land_indices.add(index)
    if len(land_indices)!=10752 or land_indices!=set(range(10752)) or land_begin+len(land_indices)*land_stride!=land_end:
        raise ValueError("land geometry model extent drift")
    # Search exact GOT load formation in a bounded eight-instruction neighborhood.
    # These are candidates, not complete receiver or indirect-call dataflow.
    mode6_got_refs=[]
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        a=start+4*off
        if w&0x9f000000!=0x90000000:continue
        page=adrp_target(w,a)
        if page!=0x4ab4000:continue
        for delta in range(1,9):
            pos=4*(off+delta)
            if pos+4>len(code):break
            lw=struct.unpack_from("<I",code,pos)[0]
            if lw&0xffc00000==0xf9400000 and ((lw>>5)&31)==(w&31) and page+((lw>>10)&0xfff)*8==0x4ab4fd0:
                mode6_got_refs.append({"adrp_rva":hex(a),"load_rva":hex(a+4*delta),
                    "register":lw&31,"window":window(a-0x10,4*delta+0x40)})
    land_geometry_report={"schema":"acnh303-landmaking-geometry-mode6-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in land_geometry_checks],
        "slots":[{"slot_rva":hex(a),"target_rva":hex(t)} for a,t in land_geometry_slots],
        "geometry":{"width":land_width,"height":land_height,"stride":land_stride,
            "record_count":len(land_indices),"raw_begin":hex(land_begin),"raw_end_exclusive":hex(land_end),
            "size":land_end-land_begin,"index_formula":"signed32(x*96+y)","legal_coordinate_model_cases":len(land_indices),
            "native_execution_cases":0,"geometry_confirmed":True},
        "resolver":{"source_member":0x38,"callback_member":0x40,"wrapper_address_point":"0x488b8c0",
            "wrapper_method":"0x11ac2a0","callback_got":"0x4abc0d0","callback_target":"0x1267460",
            "descriptor_member":0x116c50,"descriptor_address_point":"0x488bde8"},
        "mode6":{"parent":"0x722f90","direct_caller":"0x722c58","indirect_got":"0x4ab4fd0",
            "argument_stack_offset":4,"caller_excluded_value":2,"snapshot_mode_value":6,
            "got_load_candidates":mode6_got_refs},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("mode6_caller_predecessor",0x722800,0x490),("mode6_caller_successor",0x722c90,0x300),
            ("mode6_parent_full",0x722f90,0x2c4),("source_wrapper",0x11ac2a0,0xb0),
            ("source_factory_full",0x11cc524,0x140),("raw_grid_geometry",0x11c42ec,0x28))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Actual geometry and callback pointer binding pinned to original bytes/relocations. Legal-coordinate model checks are not emulated or native execution. Caller stack argument producer, GOT-load receiver, mode enum and relation to target session epoch remain unresolved. No active map identity or runtime freshness proof."}
    (out/"arrival_landmaking_geometry_mode6.json").write_text(json.dumps(land_geometry_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_LANDMAKING_GEOMETRY_MODE6",json.dumps({"checks":len(land_geometry_checks),
        "slots":len(land_geometry_slots),"model_cases":len(land_indices),"got_load_candidates":len(mode6_got_refs)}))
    # Full wrapper and five observed callback registrations from artifact 15479919851.
    mode_wrapper_begin,mode_wrapper_end=0x722c10,0x722f88
    mode_wrapper_hash="f3e6fe51e9a3f0d4d101ab13210f6c65b2a2f211c9a862f33d1b52171133f98b"
    mode_wrapper_bytes=matched(mode_wrapper_begin,mode_wrapper_end-mode_wrapper_begin)
    if mode_wrapper_bytes is None or sha(mode_wrapper_bytes)!=mode_wrapper_hash:
        raise ValueError("cache mode wrapper full body drift")
    mode_registrations=((0x1b72894,7,0x1b728a4,0x1b728a8,0x1b728b0),
        (0x1c5972c,3,0x1c5973c,0x1c59740,0x1c59748),
        (0x1c5d760,3,0x1c5d770,0x1c5d774,0x1c5d77c),
        (0x1c61d34,4,0x1c61d48,0x1c61d4c,0x1c61d54),
        (0x1c94e60,5,0x1c94e78,0x1c94e7c,0x1c94e84))
    if tuple(int(q["load_rva"],16) for q in mode6_got_refs)!=tuple(q[0] for q in mode_registrations):
        raise ValueError("mode callback GOT candidate inventory drift")
    mode_registration_checks=((0x1b728a4,"8b2a00b9"),(0x1b728a8,"8a1200f9"),
        (0x1c5973c,"8b2a00b9"),(0x1c59740,"8a1200f9"),
        (0x1c5d770,"8b2a00b9"),(0x1c5d774,"8a1200f9"),
        (0x1c61d48,"8b2a00b9"),(0x1c61d4c,"8a1200f9"),
        (0x1c94e78,"882a00b9"),(0x1c94e7c,"8c1200f9"),
        (0x722c10,"ff0301d1"),(0x722c20,"1f180071"),(0x722c24,"e00700b9"),
        (0x722c28,"01010054"),(0x722c30,"08e943f9"),(0x722c38,"081540f9"),
        (0x722c3c,"002940f9"),(0x722c40,"400000b4"),(0x722c44,"a5d65594"),
        (0x722c48,"f30740b9"),(0x722c58,"ce000094"),(0x722f84,"c0035fd6"),
        (0x722bd4,"1f180071"),(0x722bf0,"002940f9"),(0x722bfc,"61d35514"))
    for a,h in mode_registration_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("mode callback opcode drift "+hex(a))
    mode_callback_targets={0x722c10:"mode_wrapper",0x722b90:"adjacent_mode_prepare",
        0x722f90:"cache_rebuild_parent",0x1c986d8:"mode6_player_data_restore",
        0x1c97980:"mode6_player_data_capture",0x3f03880:"callback_schedule_helper"}
    mode_callback_edges={v:[] for v in mode_callback_targets.values()}
    mode_callback_refs={v:[] for v in mode_callback_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in mode_callback_targets:
            mode_callback_edges[mode_callback_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in mode_callback_targets and ptr(a)==t:
            mode_callback_refs[mode_callback_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    mode_positive_edges=[(0x722c44,0x1c986d8),(0x722bfc,0x1c97980),(0x722c58,0x722f90)]
    mode_positive_edges.extend((q[4],0x3f03880) for q in mode_registrations)
    for a,t in mode_positive_edges:
        if not any(q["rva"]==hex(a) for q in mode_callback_edges[mode_callback_targets[t]]):
            raise ValueError("mode callback direct edge missing "+hex(a))
    mode_root_slots=[]
    for a in (0x4ab4ff0,0x4ab49d8,0x4ab27d0,0x4ab5008):
        t=ptr(a)
        if t is None:raise ValueError("mode callback root relocation missing "+hex(a))
        mode_root_slots.append({"slot_rva":hex(a),"target_rva":hex(t)})
    mode_callback_report={"schema":"acnh303-cache-mode-callback-provenance-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in mode_registration_checks],
        "wrapper_body":{"entry_rva":hex(mode_wrapper_begin),"end_exclusive_rva":hex(mode_wrapper_end),
            "size":len(mode_wrapper_bytes),"sha256":mode_wrapper_hash},
        "wrapper_argument":{"input":"W0","stack_offset":4,"snapshot_mode":6,"skip_rebuild_mode":2,
            "mode6_restore_call":"0x722c44","adjacent_mode6_capture_tail":"0x722bfc"},
        "registrations":[{"load_rva":hex(a),"mode":m,"argument_store_rva":hex(b),
            "callback_store_rva":hex(c),"schedule_call_rva":hex(e)}
            for a,m,b,c,e in mode_registrations],
        "known_registration_modes":[3,4,5,7],"mode6_registered_in_bounded_inventory":False,
        "root_slots":mode_root_slots,"direct_edges":mode_callback_edges,"relocation_references":mode_callback_refs,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("adjacent_mode_prepare",0x722b90,0x7c),("mode_wrapper",0x722c10,0x378),
            ("join_mode3_registration",0x1c596f0,0xd4),("rollback_mode3_registration",0x1c5d730,0xc0),
            ("leave_mode4_registration",0x1c61cf0,0xe8),("other_mode5_registration",0x1c94e20,0xe0),
            ("other_mode7_registration",0x1b72850,0xe0),("schedule_helper",0x3f03880,0xc0),
            ("mode6_player_data_capture_entry",0x1c97980,0x180),("mode6_player_data_restore_entry",0x1c986d8,0x160))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Known registrations are exact GOT formation candidates with verified stores, not exhaustive indirect registration or invocation proof. Mode6 player-data capture/restore interpretation is grounded in C exports, not a map identity or arrival event. Root aliases and direct caller inventory await inspection; no proof of runtime session generation."}
    (out/"arrival_cache_mode_callback_provenance.json").write_text(json.dumps(mode_callback_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_MODE_CALLBACK_PROVENANCE",json.dumps({"checks":len(mode_registration_checks),
        "registrations":len(mode_registrations),"wrapper_bytes":len(mode_wrapper_bytes),
        "direct_edges":{k:len(v) for k,v in mode_callback_edges.items()},
        "relocation_references":{k:len(v) for k,v in mode_callback_refs.items()}}))
    # Poll and bounded ring enqueue controls verified against artifact 15481737678.
    callback_poll_checks=(
        (0x1c597c4,"a87b01f0"),(0x1c597c8,"08e13891"),(0x1c597cc,"080140f9"),
        (0x1c597d0,"081140f9"),(0x1c597d4,"680000b4"),(0x1c597d8,"e0031f2a"),
        (0x1c597dc,"c0035fd6"),(0x1c597e8,"2a400194"),(0x1c597ec,"20008052"),
        (0x1c5d7e8,"887b01f0"),(0x1c5d7ec,"08e13891"),(0x1c5d7f0,"080140f9"),
        (0x1c5d7f4,"081140f9"),(0x1c5d7f8,"680000b4"),(0x1c5d7fc,"e0031f2a"),
        (0x1c5d800,"c0035fd6"),(0x1c5d810,"943e0194"),(0x1c5d814,"20008052"),
        (0x1c61dd8,"687b01f0"),(0x1c61ddc,"08e13891"),(0x1c61de0,"080140f9"),
        (0x1c61de4,"081140f9"),(0x1c61de8,"680000b4"),(0x1c61dec,"e0031f2a"),
        (0x1c61df0,"c0035fd6"),(0x1c61e1c,"49270194"),(0x1c61e34,"43270194"),
        (0x1c61e40,"2db5ff97"),(0x1c61e48,"20008052"),
        (0x3f03880,"f05e00b0"),(0x3f03884,"11fe41f9"),(0x3f03888,"10e20f91"),
        (0x3f0388c,"20021fd6"),(0x3f038c0,"f05e00b0"),(0x3f038c4,"110e42f9"),
        (0x3f038c8,"10621091"),(0x3f038cc,"20021fd6"))
    # Three identical ring bodies and two additional observed enqueue branches.
    callback_queue_specs=((0x1c5974c,0x1c597a0,0x1c597a4),
        (0x1c5d780,0x1c5d7d4,0x1c5d7e4),(0x1c61d58,0x1c61dac,0x1c61dbc),
        (0x1c94e88,0x1c94edc,0x1c94ee0),(0x1b728b4,0x1b72908,0x1b72918))
    # Exact same instructions in the three completely observed bodies.
    queue_body_controls=((0,"a95240b9"),(4,"a84a40b9"),(8,"3f01086b"),
        (12,"4a020054"),(16,"2a050011"),(20,"ab2240f9"),(24,"aa5200b9"),
        (28,"aa4e40b9"),(32,"4901090b"),(36,"0a078052"),(40,"3f01086b"),
        (44,"e8b3881a"),(48,"2801084b"),(52,"29008052"),(56,"082d2a9b"),
        (60,"090100b9"),(68,"29351e91"),(72,"091900f9"),(76,"14fd00a9"),(80,"1ffd01a9"))
    callback_poll_checks+=tuple((a+o,h) for a,_,_ in callback_queue_specs[:3] for o,h in queue_body_controls)
    for a,h in callback_poll_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("cache callback queue/poll opcode drift "+hex(a))
    for a,t in ((0x4ab4ff0,0x4bd0e38),(0x4ab49d8,0x54a0ff0),
                (0x4ab4fc0,0x722b90),(0x4ab4fc8,0x722c10),(0x4ab4fd0,0x722f90)):
        if ptr(a)!=t:raise ValueError("cache callback root relocation drift "+hex(a))
    for a,t in ((0x4955b48,0x1c58ff4),(0x4955b58,0x1c597c4),
        (0x4955e48,0x1c58ff4),(0x4955e58,0x1c597c4),
        (0x4958648,0x1c5d6a0),(0x4958658,0x1c5d7e8),
        (0x4958828,0x1c5d6a0),(0x4958838,0x1c5d7e8),
        (0x4956ba8,0x1c61c38),(0x4956bb8,0x1c61dd8)):
        if ptr(a)!=t:raise ValueError("cache callback table binding drift "+hex(a))
    queue_scan_targets={0x4bd0e38:"callback_root_direct",0x54a0ff0:"queue_root_direct",
        0x4ab4ff0:"callback_root_got",0x4ab49d8:"queue_root_got",
        0x4ab4fc0:"mode_prepare_got",0x4ab4fc8:"mode_wrapper_got"}
    queue_pages={a&~0xfff for a in queue_scan_targets}
    queue_root_candidates={name:[] for name in queue_scan_targets.values()}
    # Bounded address formation only. No assumption of register liveness across branches.
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x9f000000!=0x90000000:continue
        a=start+4*off;page=adrp_target(w,a)
        if page not in queue_pages:continue
        for delta in range(1,13):
            pos=4*(off+delta)
            if pos+4>len(code):break
            lw=struct.unpack_from("<I",code,pos)[0]
            ad=add_imm(lw);ld=ldr_uimm(lw);t=None;kind=None
            if ad and ad["rn"]==(w&31):t=page+ad["imm"];kind="add"
            elif ld and ld["rn"]==(w&31) and lw&0xffc00000==0xf9400000:
                t=page+ld["imm"];kind="ldr"
            if t not in queue_scan_targets:continue
            b=a+4*delta
            queue_root_candidates[queue_scan_targets[t]].append({"adrp_rva":hex(a),
                "formation_rva":hex(b),"kind":kind,"window":window(a-0x20,4*delta+0x90)})
    for a in (0x1c597c8,0x1c5d7ec,0x1c61ddc):
        if not any(q["formation_rva"]==hex(a) for q in queue_root_candidates["callback_root_direct"]):
            raise ValueError("callback root poll positive missing "+hex(a))
    queue_scan_aliases={name:[] for name in queue_scan_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in queue_scan_targets and ptr(a)==t:
            queue_scan_aliases[queue_scan_targets[t]].append(hex(a))
    queue_poll_report={"schema":"acnh303-cache-callback-queue-poll-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in callback_poll_checks],
        "callback":{"root":"0x4bd0e38","got":"0x4ab4ff0","function_member":0x20,"mode_member":0x28},
        "queue":{"root":"0x54a0ff0","got":"0x4ab49d8","synchronization_member":0x20,
            "records":0x40,"capacity":0x48,"head":0x4c,"count":0x50,"stride":0x38,
            "record_type":1,"record_type_member":0,"record_payload_member":8,
            "record_label_member":0x30,"label_address":"0x3fd978d",
            "enqueue_full_branch_skips_record":True,"callback_pointer_published_before_capacity_check":True},
        "import_thunks":[{"rva":"0x3f03880","got":"0x4ae03f8","relocation":rel.get(0x4ae03f8)},
            {"rva":"0x3f038c0","got":"0x4ae0418","relocation":rel.get(0x4ae0418)}],
        "polls":[{"flow":f,"entry_rva":hex(a),"pending_return":0,"null_pointer_path_return":1,
            "window":window(a,size)} for f,a,size in (
            ("join",0x1c597c4,0x34),("rollback",0x1c5d7e8,0x38),("leave",0x1c61dd8,0x7c))],
        "queue_windows":[{"entry_rva":hex(a),"unlock_branch":hex(b),"unlock_call":hex(c),
            "window":window(a,c-a+4)} for a,b,c in callback_queue_specs],
        "root_formation_candidates":queue_root_candidates,"root_aliases":queue_scan_aliases,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Poll observes callback-pointer nullity, not completion result or request epoch. Queue full branch skips enqueue after callback pointer publication; runtime recovery unknown. Import thunks are not proven consumer or original symbol names. Bounded root formations may contain false positives and omit indirect aliases; no callback-clear producer or active island identity proven."}
    (out/"arrival_cache_callback_queue_poll.json").write_text(json.dumps(queue_poll_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_CALLBACK_QUEUE_POLL",json.dumps({"checks":len(callback_poll_checks),
        "polls":3,"queue_windows":5,"root_candidates":{k:len(v) for k,v in queue_root_candidates.items()}}))
    # Exact positive controls from downloaded artifact 15484615444.
    queue_consumer_checks=((0x1c950e4,"cb008052"),(0x1c950e8,"4ae147f9"),
        (0x1c950f8,"8b2a00b9"),(0x1c950fc,"8a1200f9"),(0x1c95104,"dfb98994"),
        (0x1c952dc,"8ce547f9"),(0x1c952e4,"c8008052"),(0x1c952f4,"882a00b9"),
        (0x1c952f8,"8c1200f9"),(0x1c95300,"60b98994"),(0x1c9517c,"081140f9"),
        (0x1c95180,"480000b4"),(0x1c951a8,"ee978494"),(0x1c9538c,"081140f9"),
        (0x1c95390,"480000b4"),(0x1c953b0,"28630094"),(0x6b9fe0,"08ed44f9"),
        (0x6b9fe4,"000140f9"),(0x6b9fe8,"7ee58194"),(0x273334c,"80fa47f9"),
        (0x2733350,"cdb94294"),(0x2733354,"9ffa07f9"),(0x2733468,"d3fa47f9"),
        (0x27334bc,"01478052"),(0xbe9a18,"9f2a00b9"),(0xbe9a1c,"8a1200f9"),
        (0x1b72030,"68058b1a"),(0x1b72038,"882a00b9"),(0x1b7203c,"8a1200f9"),
        (0x1b7278c,"88058c1a"),(0x1b72794,"882a00b9"),(0x1b72798,"8a1200f9"),
        (0x1c5696c,"a806951a"),(0x1c56974,"882a00b9"),(0x1c56978,"8a1200f9"))
    for a,h in queue_consumer_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("queue consumer provenance opcode drift "+hex(a))
    consumer_targets={0x27335e0:"queue_consumer",0x2733454:"queue_constructor",
        0x37e1a84:"queue_base_destructor",0x37e18e4:"queue_base_constructor",
        0x3e45184:"worker_submit",0x722b90:"mode_prepare",0x722c10:"mode_wrapper",
        0x1c950c0:"mode6_prepare_start",0x1c95170:"mode6_prepare_poll",
        0x1c95380:"mode6_restore_poll"}
    consumer_edges={v:[] for v in consumer_targets.values()}
    consumer_refs={v:[] for v in consumer_targets.values()}
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in consumer_targets:consumer_edges[consumer_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in consumer_targets and ptr(a)==t:
            consumer_refs[consumer_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    for a,t in ((0x6b9fe8,0x27335e0),(0x2733350,0x37e1a84)):
        if not any(q["rva"]==hex(a) for q in consumer_edges[consumer_targets[t]]):
            raise ValueError("queue consumer positive edge missing "+hex(a))
    worker_submit_edges=[q for q in consumer_edges["worker_submit"] if 0x27335e0<=int(q["rva"],16)<0x2733900]
    if not worker_submit_edges:raise ValueError("queue consumer worker submit missing")
    # Ghidra VA 03f45184 minus BASE 0x100000 = Main RVA 03e45184.
    # C export task descriptor vtable; resolve executable slots independently.
    consumer_task_point=0x4817c40
    consumer_task_slots=[]
    for offset in range(0,0x60,8):
        a=consumer_task_point+offset;t=ptr(a)
        consumer_task_slots.append({"slot_rva":hex(a),"offset":hex(offset),
            "target_rva":hex(t) if t is not None else None,
            "window":window(t,0x180) if t is not None and start<=t<end and t%4==0 else []})
    # All additional observed registrations, beyond the previous five raw parent registrations.
    additional_mode_registrations=[
        {"mode":0,"target":"0x722c10","store":"0xbe9a1c"},
        {"mode":"8 if owner+0xb0 == 1 else 9","target":"0x722b90","store":"0x1b7203c"},
        {"mode":"8 if owner+0xb0 == 1 else 9","target":"0x722c10","store":"0x1b72798"},
        {"mode":"1 if owner+0x3e4 == 1 else 2","target":"0x722c10","store":"0x1c56978"},
        {"mode":6,"target":"0x722b90","store":"0x1c950fc"},
        {"mode":6,"target":"0x722c10","store":"0x1c952f8"}]
    # A known queue callback receiver is allocated as 0x50 bytes; capture
    # its constructor continuation for a later receiver-proven clear audit.
    consumer_report={"schema":"acnh303-cache-queue-consumer-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in queue_consumer_checks],
        "constructor_c_layout":{"entry_rva":"0x2733454","root":"0x54a0ff0",
            "object_size":0x238,"capacity":8,"inline_records":0x58,"record_stride":0x38,
            "owner_subobject":0x218,"head_member":0x4c,"count_member":0x50,
            "mutex_member":0x20},
        "consumer_c_layout":{"entry_rva":"0x27335e0","caller":"0x6b9fe8",
            "worker_group_root":"0x54a1bb0","worker_context_member":8,"executor_member":0x20,
            "requires_nonempty_queue_and_worker_group":True,"checks_queue_count_and_worker_bit7":True,
            "dequeue_even_if_executor_null":True,"max_records_dequeued_per_call":1,
            "submit_is_not_callback_completion":True},
        "mode6_registrations":additional_mode_registrations[-2:],
        "additional_registrations":additional_mode_registrations,
        "known_registration_sites_total":11,
        "mode6_polls":[{"entry":"0x1c95170","null_transition_target":14},{"entry":"0x1c95380","null_postprocess":"0x1cae050"}],
        "direct_edges":consumer_edges,"relocation_references":consumer_refs,
        "worker_submit_edges":worker_submit_edges,"task_descriptor_slots":consumer_task_slots,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("queue_constructor",0x2733454,0x18c),("queue_consumer",0x27335e0,0x320),
            ("queue_consumer_caller_context",0x6b9e00,0x280),
            ("callback_allocation_continuation",0x6bf07c,0x170),
            ("mode6_prepare_start_poll",0x1c950c0,0xfc),
            ("mode6_restore_start_poll",0x1c95240,0x270),
            ("worker_submit_entry",0x3e45184,0x180))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"C exports prove queue construction and worker submit/dequeue logic. Task descriptor slots are candidates until inspected. No callback actual BLR or receiver-proven clear yet. Mode6 has two concrete registrations and null gates, but original state names and complete invocation chronology are unknown. No target island identity or generation proof."}
    (out/"arrival_cache_queue_consumer.json").write_text(json.dumps(consumer_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_QUEUE_CONSUMER",json.dumps({"checks":len(queue_consumer_checks),
        "registration_sites":11,"task_slots":len(consumer_task_slots),
        "worker_submit_edges":len(worker_submit_edges),"direct_edges":{k:len(v) for k,v in consumer_edges.items()}}))
    # Separate actual task submission from execution and callback nulling.
    # Correct Ghidra VA 03F45184 -> RVA 03E45184 before deriving edges.
    cache_task_targets={0x3e45184:"submit",0x3e45350:"acquire_task",
        0x3e45620:"acquire_candidate",0x3e44830:"dispatch_task",
        0x3e42970:"enqueue_worker",0x3e44a6c:"execute_inline_candidate"}
    cache_task_edges={name:[] for name in cache_task_targets.values()}
    cache_task_relocs={name:[] for name in cache_task_targets.values()}
    cache_task_virtuals=[]
    task_methods={}
    for q in consumer_task_slots:
        if q["target_rva"] is not None and q["window"]:
            t=int(q["target_rva"],16)
            task_methods.setdefault(t,[]).append(q["slot_rva"])
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*off;t=branch_target(w,a)
        if t in cache_task_targets:
            cache_task_edges[cache_task_targets[t]].append({"rva":hex(a),"window":window(a-0x10,0x24)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in cache_task_targets and ptr(a)==t:
            cache_task_relocs[cache_task_targets[t]].append({"slot_rva":hex(a),"target_rva":hex(t)})
    for name,lo,hi in (("acquire_task",0x3e45184,0x3e45350),
                       ("dispatch_task",0x3e45184,0x3e45350),
                       ("acquire_candidate",0x3e45350,0x3e45620),
                       ("enqueue_worker",0x3e44830,0x3e44a6c)):
        if not any(lo<=int(q["rva"],16)<hi for q in cache_task_edges[name]):
            raise ValueError("cache task C export direct edge missing "+name)
    for t,sl in sorted(task_methods.items()):
        method_window=window(t,0x240)
        # Window is not a function boundary, stop at first RET only for the
        # local straight-line candidate inventory; retain the complete window.
        prefix=[]
        for q in method_window:
            prefix.append(q)
            if q["instruction"].startswith("ret "):break
        cache_task_virtuals.append({"entry_rva":hex(t),"slots":sl,"window":method_window,
            "local_indirect_branches":[q for q in prefix if q["instruction"].startswith(("blr ","br "))],
            "local_stores":[q for q in prefix if q["instruction"].startswith(("str ","stp ","stur "))],
            "local_direct_branches":[q for q in prefix if q["instruction"].startswith(("bl ","b "))]})
    # Bounded, deliberately conservative candidate pattern:
    # indirect function loaded from +20, argument loaded from +28 on the same
    # base register, BLR with the loaded target, followed by a zero store.
    # Registers may be overwritten or branch paths diverge. No receiver proof.
    def cache_word(off):
        return struct.unpack_from("<I",code,off*4)[0]
    cache_word_count=len(code)//4
    callback_execute_clear_candidates=[]
    for off,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0xffc00000!=0xf9400000 or ((w>>10)&0xfff)*8!=0x20:continue
        receiver=(w>>5)&31;target=w&31
        if receiver in (31,) or target in (31,):continue
        for d in range(1,13):
            if off+d>=cache_word_count:break
            bw=cache_word(off+d)
            if bw&0xfffffc1f!=0xd63f0000 or (bw>>5)&31!=target:continue
            arg_sites=[]
            for k in range(max(0,off-6),off+d):
                aw=cache_word(k)
                if aw&0xffc00000==0xb9400000 and ((aw>>10)&0xfff)*4==0x28 and (aw>>5)&31==receiver:
                    arg_sites.append(start+4*k)
            if not arg_sites:continue
            clear_sites=[]
            for k in range(off+d+1,min(off+d+21,cache_word_count)):
                cw=cache_word(k)
                if cw&0xffc00000==0xf9000000 and ((cw>>10)&0xfff)*8==0x20 and (cw>>5)&31==receiver and cw&31==31:
                    clear_sites.append(start+4*k)
                # 64-bit STP with signed offset; zero may be either operand.
                elif cw&0xffc00000==0xa9000000 and (cw>>5)&31==receiver:
                    imm=(cw>>15)&0x7f
                    if imm&64:imm-=128
                    imm*=8
                    if (imm==0x20 and cw&31==31) or (imm+8==0x20 and (cw>>10)&31==31):
                        clear_sites.append(start+4*k)
            a=start+off*4
            callback_execute_clear_candidates.append({"load_rva":hex(a),"blr_rva":hex(a+4*d),
                "receiver_register":receiver,"target_register":target,
                "arg_load_candidates":[hex(x) for x in arg_sites],
                "post_call_zero_store_candidates":[hex(x) for x in clear_sites],
                "window":window(max(start,a-0x18),4*d+0x70)})
    cache_task_report={"schema":"acnh303-cache-task-dispatch-candidates-v1",
        "address_conversion":{"ghidra_base":hex(BASE),"ghidra_submit_va":"0x3f45184","main_submit_rva":"0x3e45184"},
        "submit_c_semantics":{"acquire_if_task_pointer_null":True,"acquisition_can_return_null":True,
            "dispatch_result_checked_in_submit":True,"submit_returns_void":True,
            "temporary_handle_clear_not_callback_clear":True},
        "acquire_c_semantics":{"executor_pool_count_member":0x128,"mutex_member":0x38,
            "availability_event_member":0xb8,"can_wait_for_task":True},
        "dispatch_c_semantics":{"requires_descriptor_context":True,"worker_context_member":0x20,
            "calls_task_vtable_28":True,"can_execute_inline":True,"can_enqueue_worker":True},
        "direct_edges":cache_task_edges,"relocation_references":cache_task_relocs,
        "task_virtual_methods":cache_task_virtuals,"callback_execute_clear_candidates":callback_execute_clear_candidates,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("submit",0x3e45184,0x1cc),("acquire_task",0x3e45350,0x2d0),
            ("dispatch_task",0x3e44830,0x23c),("callback_allocation_full",0x6bf07c,0x164),
            ("worker_enqueue",0x3e42970,0x220),("inline_execution_candidate",0x3e44a6c,0x140))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"C export describes task submission/acquisition/dispatch branches. Vtable windows and callback load/BLR/store patterns are candidates only; windows can cross functions, calls can clobber registers, and same offsets can belong to unrelated objects. No callback receiver-proven clear or successful arrival claim."}
    (out/"arrival_cache_task_dispatch_candidates.json").write_text(json.dumps(cache_task_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_TASK_DISPATCH_CANDIDATES",json.dumps({"virtual_methods":len(cache_task_virtuals),
        "callback_candidates":len(callback_execute_clear_candidates),
        "with_clear_candidates":sum(bool(q["post_call_zero_store_candidates"]) for q in callback_execute_clear_candidates),
        "direct_edges":{k:len(v) for k,v in cache_task_edges.items()}}))
    # Installed address points and initialization clear, artifact 15514056515.
    receiver_checks=((0x2733734,"29070190"),(0x2733738,"29c13091"),
        (0x2733748,"29410091"),(0x273374c,"e91300f9"),(0x2733770,"090540f9"),
        (0x2733774,"e92300f9"),(0x2733798,"7b465c94"),
        (0x6bf07c,"b51f02b0"),(0x6bf080,"b5fa47f9"),(0x6bf0c4,"010a8052"),
        (0x6bf0e0,"f60300aa"),(0x6bf0fc,"880e03f8"),(0x6bf19c,"a91f02b0"),
        (0x6bf1a0,"08f147f9"),(0x6bf1a4,"29f547f9"),(0x6bf1ac,"340100f9"),
        (0x6bf1b8,"29ed47f9"),(0x6bf1bc,"c81a00f9"),(0x6bf1c4,"c97e01a9"),
        (0x6bf1c8,"080140f9"),(0x6bf1cc,"df1200f9"),(0x6bf1d0,"df2a00b9"),
        (0x6bf1d4,"08410091"),(0x6bf1d8,"c85a00a9"),(0x6bf1dc,"b60200f9"),
        (0x728c94,"c0035fd6"),(0x728e54,"680702f0"),(0x728e58,"08613291"),
        (0x728e5c,"080000f9"),(0x728e60,"68a640a9"),(0x728e64,"6a0e40f9"),
        (0x728e6c,"092801a9"),(0x728e70,"690702f0"),(0x728e74,"29c13191"),
        (0x728e78,"092000a9"),(0x728db4,"080440f9"),(0x728dbc,"022841a9"),
        (0x728dcc,"00058a8b"),(0x728ddc,"40001fd6"))
    for a,h in receiver_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("cache receiver opcode drift "+hex(a))
    if not any(q["rva"]=="0x2733798" for q in worker_submit_edges):
        raise ValueError("actual queue submit edge missing")
    descriptor_primary_slots=((0x4817c40,0x728e94),(0x4817c48,0x728f18),
        (0x4817c50,0x728c94),(0x4817c58,0x728f78))
    adjacent_slots=((0x4817c70,0x728db4),(0x4817c78,0x728de4),(0x4817c80,0x728e84))
    for a,t in descriptor_primary_slots+adjacent_slots:
        if ptr(a)!=t:raise ValueError("cache descriptor table relocation drift "+hex(a))
    receiver_gots={hex(a):ptr(a) for a in (0x4ab4fd8,0x4ab4fe0,0x4ab4fe8,0x4ab4ff0,0x4ab5000)}
    if any(v is None for v in receiver_gots.values()) or receiver_gots["0x4ab4ff0"]!=0x4bd0e38:
        raise ValueError("cache receiver GOT relocation missing or drift")
    receiver_points={"callback_primary":receiver_gots["0x4ab5000"]+0x10,
        "callback_secondary":receiver_gots["0x4ab4fe0"]+0x10,
        "temporary_task_descriptor":0x4817c40,"neighbor_allocated_object":0x4817c70}
    receiver_tables={}; receiver_method_set=set()
    for name,base in receiver_points.items():
        rr=[]
        for off in range(-0x10,0x80,8):
            a=base+off;t=ptr(a);b=matched(a,8)
            executable=t is not None and start<=t<end and t%4==0
            rr.append({"slot_rva":hex(a),"offset":off,"raw":b.hex() if b is not None else None,
                "target_rva":hex(t) if t is not None else None,"executable":executable})
            if off>=0 and executable and name.startswith("callback_"):receiver_method_set.add(t)
            if off>=0 and not executable:break
        receiver_tables[name]=rr
    receiver_methods=[]
    for t in sorted(receiver_method_set):
        w=window(t,0x300)
        receiver_methods.append({"entry_rva":hex(t),"window":w,
            "indirect_branches":[q for q in w if q["instruction"].startswith(("blr ","br "))],
            "zero_store_candidates":[q for q in w if q["instruction"].startswith(("str xzr,","stp xzr,","stur xzr,","str wzr,"))]})
    rejected={"0x412ac4":"target overwritten by indexed vtable lookup",
        "0x414b48":"target overwritten by indexed vtable lookup",
        "0x37ef3f8":"branch separates byte scan from unrelated vcall"}
    if {q["load_rva"] for q in callback_execute_clear_candidates}!=set(rejected):
        raise ValueError("cache callback candidate inventory drift")
    receiver_report={"schema":"acnh303-cache-receiver-vtable-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in receiver_checks],
        "initialization":{"allocation_size":0x50,"root":"0x4bd0e38",
            "primary_vptr_store":"0x6bf1d8","secondary_vptr_store":"0x6bf1bc",
            "secondary_offset":0x30,"callback_clear":"0x6bf1cc","mode_clear":"0x6bf1d0",
            "root_publish":"0x6bf1dc","clear_reason":"construction_not_completion"},
        "got_targets":{k:hex(v) for k,v in receiver_gots.items()},
        "address_points":{k:hex(v) for k,v in receiver_points.items()},
        "tables":receiver_tables,"callback_method_windows":receiver_methods,
        "rejected_prior_candidates":rejected,"submit_edge":"0x2733798","submit_target":"0x3e45184",
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("callback_constructor",0x6bf07c,0x164),("descriptor_formation",0x2733720,0x84),
            ("neighbor_clone",0x728de4,0xa0),("inline_execute",0x3e44a6c,0x240),
            ("task_pool_candidate",0x3e45620,0x18c))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Constructor clear precedes global publication. Distinct installed address points; bounded windows can cross functions. No normal callback completion clear or active identity proven."}
    (out/"arrival_cache_receiver_vtable.json").write_text(json.dumps(receiver_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_RECEIVER_VTABLE",json.dumps({"checks":len(receiver_checks),
        "address_points":len(receiver_points),"callback_methods":len(receiver_methods),
        "rejected_prior_candidates":len(rejected)}))
    # ARRIVAL-431/432: exact receiver member callback, from verified artifact 15555279167.
    execute_opcodes=("fd7bbea9","f30b00f9","fd030091","081040f9","f30300aa",
        "680000b4","602a40b9","00013fd6","7f1200f9","f30b40f9",
        "20008052","fd7bc2a8","c0035fd6")
    for j,h in enumerate(execute_opcodes):
        if matched(0x723430+4*j,4)!=bytes.fromhex(h):
            raise ValueError("cache execute opcode drift "+hex(0x723430+4*j))
    if receiver_gots["0x4ab4fd8"]!=0x723430:
        raise ValueError("cache member callback constructor binding drift")
    actual_slots={"callback_primary":(0x4817b08,0x723514,0x723548,0x3e45a54),
        "callback_secondary":(0x4817ae8,0x723254,0x72331c)}
    for label,(base,*targets) in actual_slots.items():
        if receiver_points[label]!=base:raise ValueError("callback address point drift")
        for j,t in enumerate(targets):
            if ptr(base+8*j)!=t:raise ValueError("callback slot drift")
    entry_targets={0x723430:"execute",0x723514:"member_dispatch",0x723548:"clone",
        0x723254:"secondary_cleanup",0x72331c:"secondary_delete"}
    execute_direct={v:[] for v in entry_targets.values()}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*j;t=branch_target(w,a)
        if t in entry_targets:
            execute_direct[entry_targets[t]].append({"rva":hex(a),"window":window(a-0x20,0x50)})
    execute_reloc={v:[] for v in entry_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in entry_targets and ptr(a)==t:
            execute_reloc[entry_targets[t]].append(hex(a))
    execute_report={"schema":"acnh303-cache-member-execution-v1",
        "entry_rva":"0x723430","constructor_member_got":"0x4ab4fd8",
        "callback_load":"0x72343c","null_branch":"0x723444","mode_load":"0x723448",
        "indirect_call":"0x72344c","full_pointer_clear":"0x723450",
        "clear_after_nonnull_return":True,"clear_also_on_initial_null":True,
        "constant_return":1,"window":window(0x723430,0x34),
        "direct_edges":execute_direct,"relocation_references":execute_reloc,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Receiver member execution is statically proven. Scheduling-to-invocation provenance, completion result, request generation and cancellation classification remain unresolved."}
    (out/"arrival_cache_member_execution.json").write_text(json.dumps(execute_report,indent=2)+chr(10),encoding="utf-8")
    from acnh303_arrival_receiver_prefix_audit import audit as receiver_prefix_audit, selftest as receiver_prefix_selftest
    receiver_prefix_selftest()
    (out/"arrival_cache_receiver_prefix_audit.json").write_text(
        json.dumps(receiver_prefix_audit(receiver_report),indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_MEMBER_EXECUTION",json.dumps({"opcode_checks":len(execute_opcodes),
        "verified_slots":5,"direct_edges":{k:len(v) for k,v in execute_direct.items()},
        "relocations":{k:len(v) for k,v in execute_reloc.items()}}))
    # ARRIVAL-434: independently matched queue -> submit -> task object handoff.
    # Artifact 15555473446. Addresses are main-relative, not Ghidra VA.
    handoff_producers=(
        (0x1c59734,0x1c5973c,0x1c59740,0x1c59798,3,"join"),
        (0x1c5d768,0x1c5d770,0x1c5d774,0x1c5d7cc,3,"rollback"),
        (0x1c61d40,0x1c61d48,0x1c61d4c,0x1c61da4,4,"leave"),
        (0x1c94e70,0x1c94e78,0x1c94e7c,0x1c94ed4,5,"mode5"),
        (0x1b7289c,0x1b728a4,0x1b728a8,0x1b72900,7,"mode7"))
    handoff_checks=[]
    for load,mode,cb,record,_,name in handoff_producers:
        handoff_checks.extend(((load,"540140f9" if name=="mode5" else "140140f9"),
            (mode,"882a00b9" if name=="mode5" else "8b2a00b9"),
            (cb,"8c1200f9" if name=="mode5" else "8a1200f9"),
            (record,"14fd00a9"),(record+4,"1ffd01a9")))
    handoff_checks.extend((
        (0x2733724,"e1230091"),(0x2733740,"ffa70039"),
        (0x273374c,"e91300f9"),(0x2733770,"090540f9"),
        (0x2733774,"e92300f9"),(0x2733790,"e8830091"),
        (0x2733794,"e82b01a9"),(0x2733798,"7b465c94"),
        (0x3e4519c,"f30301aa"),(0x3e45248,"610640f9"),
        (0x3e4524c,"e00315aa"),(0x3e45250,"78fdff97"),
        (0x3e4484c,"f40301aa"),(0x3e44850,"f30300aa"),
        (0x2733780,"091140f9"),(0x2733784,"e92f00f9"),(0x3e44924,"881240f9"),(0x3e44928,"680a00f9"),(0x3e44934,"881e40f9"),(0x3e44938,"681a00f9"),
        (0x3e44944,"680240f9"),(0x3e44948,"081540f9"),
        (0x3e4494c,"00013fd6"),(0x3e44950,"88264039"),
        (0x3e44954,"68060034"),(0x3e44a28,"f30700f9"),
        (0x3e44a34,"cff7ff97"),(0x3e44b1c,"601a40f9"),
        (0x3e44b48,"e00000b4"),(0x3e44b4c,"7f1a00f9"),
        (0x3e44b58,"080040f9"),(0x3e44b5c,"080140f9"),
        (0x3e44b60,"00013fd6"),(0x3e36018,"953a0094"),
        (0x3e361e8,"213a0094"),(0x3e44a14,"16000094"),
        (0x723514,"080440f9"),(0x72351c,"022841a9"),
        (0x72352c,"00058a8b"),(0x72353c,"40001fd6")))
    for a,h in handoff_checks:
        if matched(a,4)!=bytes.fromhex(h):
            raise ValueError("cache task handoff opcode drift "+hex(a))
    handoff_report={"schema":"acnh303-cache-task-handoff-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in handoff_checks],
        "producer_records":[{"flow":name,"mode":m,"root_load":hex(load),
            "mode_store":hex(mode),"callback_store":hex(cb),"record_pointer_store":hex(record),
            "producer_window":window(load-0x24,record-load+8)}
            for load,mode,cb,record,m,name in handoff_producers],
        "transfer":[{"source":"ring record +0x08","destination":"stack SP+0x40","load":"0x2733770","store":"0x2733774"},
            {"source":"SP+0x40","destination":"dispatch parameter +0x20","parameter_base":"SP+0x20"},
            {"source":"dispatch parameter +0x20","destination":"task +0x10","load":"0x3e44924","store":"0x3e44928"}],
        "important_correction":"Ring record +8 is copied to parameter +0x20, then task +0x10; task +0x30 instead comes from parameter +0x38 (SP+0x58), which is ring record +0x20. The two routes must not be conflated.",
        "record_receiver_path":{"parameter_member":0x20,"task_member":0x10,
            "load":"0x3e44924","store":"0x3e44928","actual_task_receiver_invocation_proven":False},
        "generic_completion_object_path":{"parameter_member":0x38,"task_member":0x30,
            "load":"0x3e44b1c","clear":"0x3e44b4c","call":"0x3e44b60",
            "object_identity_proven":False},
        "initial_inline_flag":{"store":"0x2733740","stack_offset":0x29,"parameter_offset":9,
            "initial_value":0,"dispatch_check":"0x3e44954","possible_mutation_by_task_virtual_28":True},
        "executor_callers":[{"site":hex(a),"window":window(a-0x100,0x160)}
            for a in (0x3e36018,0x3e361e8,0x3e44a14)],
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("queue_consumer",0x2733720,0xa0),("submit",0x3e45184,0x1cc),
            ("task_dispatch",0x3e44830,0x23c),("generic_executor",0x3e44a6c,0x170),
            ("worker_enqueue",0x3e42970,0x300),("worker_caller_context",0x3e35e00,0x440),
            ("member_dispatch",0x723514,0x34))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Verified static field copies and generic indirect call, not end-to-end callback invocation. Task +0x10 receiver use and dynamic task vtable remain unresolved. Inline flag initially zero; task virtual +0x28 may modify state. Worker caller context is bounded."}
    (out/"arrival_cache_task_handoff.json").write_text(json.dumps(handoff_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_TASK_HANDOFF",json.dumps({"checks":len(handoff_checks),"producers":len(handoff_producers),"executor_callers":3}))
    # ARRIVAL-434D/E: pool factory and task virtual receiver candidates.
    # Controls transcribed from authenticated artifact 15558478489, not guessed vptrs.
    pool_factory_checks=(
        (0x2733618,"160140f9"),(0x2733620,"d50640f9"),(0x2733718,"c01240f9"),
        (0x2733760,"ff0700f9"),(0x2733798,"7b465c94"),
        
        (0x3e45350,"082841b9"),(0x3e45394,"a3000094"),
        (0x3e45398,"f90300aa"),(0x3e453a8,"790200f9"),
        (0x3e45528,"952a01b9"),(0x3e4552c,"809a00f9"),
        (0x3e45554,"9a9a40f9"),(0x3e45594,"5677888b"),
        (0x3e45598,"680240f9"),(0x3e4559c,"e10316aa"),
        (0x3e455a0,"080140f9"),(0x3e455a4,"00013fd6"),
        (0x3e455a8,"c80240f9"),(0x3e455ac,"145100f9"),
        (0x3e455b0,"c80240f9"),(0x3e455b4,"691780b9"),
        (0x3e455c0,"680300f9"),(0x3e455c4,"096d00a9"),
        (0x3e455d4,"680240f9"),(0x3e455d8,"81420091"),
        (0x3e455e4,"00013fd6"),(0x3e456dc,"750108cb"),
        (0x3e456e4,"ab624239"),(0x3e45718,"750108cb"),
        (0x3e45720,"ab624239"),(0x3e45764,"a902098b"),
        (0x3e45788,"3f7d00a9"),(0x3e45798,"091100b9"),
        (0x3e457a8,"e00315aa"),(0x3e44ac4,"00013fd6"),(0x3e44af0,"00013fd6"))
    for a,h in pool_factory_checks:
        if matched(a,4)!=bytes.fromhex(h):
            raise ValueError("cache pool factory opcode drift "+hex(a))
    # Direct references to the initializer and factory helper, plus root pointer aliases.
    pool_targets={0x3e45490:"pool_initialize",0x3e45620:"pool_acquire",0x3e45350:"acquire_wrapper"}
    pool_edges={v:[] for v in pool_targets.values()}
    pool_relocs={v:[] for v in pool_targets.values()}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*j;t=branch_target(w,a)
        if t in pool_targets:
            pool_edges[pool_targets[t]].append({"rva":hex(a),"target":hex(t),"window":window(a-0x80,0xc0)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in pool_targets and ptr(a)==t:pool_relocs[pool_targets[t]].append(hex(a))
    pool_root_targets={0x54a1bb0:"worker_group_root"}
    pool_root_aliases={name:[] for name in pool_root_targets.values()}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in pool_root_targets and ptr(a)==t:
            pool_root_aliases[pool_root_targets[t]].append(hex(a))
    root_addresses=set(pool_root_targets)
    root_addresses.update(int(a,16) for aa in pool_root_aliases.values() for a in aa)
    root_pages={a&~0xfff for a in root_addresses}
    root_refs=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x9f000000!=0x90000000:continue
        a=start+4*j;page=adrp_target(w,a)
        if page not in root_pages:continue
        for d in range(1,13):
            if 4*(j+d)+4>len(code):break
            lw=struct.unpack_from("<I",code,4*(j+d))[0]
            ad=add_imm(lw);ld=ldr_uimm(lw);t=None
            if ad and ad["rn"]==(w&31):t=page+ad["imm"]
            elif ld and ld["rn"]==(w&31) and lw&0xffc00000==0xf9400000:t=page+ld["imm"]
            if t in root_addresses:root_refs.append({"adrp":hex(a),"formation":hex(a+4*d),
                "target":hex(t),"window":window(a-0x20,4*d+0x80)})
    # Enumerate bounded method-entry patterns: load object +10, load its vptr,
    # load first slot, then branch through that slot. Candidate only: not all
    # intervening instructions or receiver liveness are proven.
    receiver_candidates=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0xffc00000!=0xf9400000 or ((w>>10)&0xfff)!=2:continue
        obj=w&31; owner=(w>>5)&31
        if obj==31 or owner==31:continue
        for d in range(1,5):
            if j+d>=len(code)//4:break
            v=struct.unpack_from("<I",code,4*(j+d))[0]
            if v&0xfffffc00!=0xf9400000 or (v>>5)&31!=obj:continue
            vp=v&31
            if vp==31:continue
            for e in range(d+1,d+5):
                if j+e>=len(code)//4:break
                u=struct.unpack_from("<I",code,4*(j+e))[0]
                if u&0xfffffc00!=0xf9400000 or (u>>5)&31!=vp:continue
                fn=u&31
                if fn==31:continue
                for k in range(e+1,e+5):
                    if j+k>=len(code)//4:break
                    b=struct.unpack_from("<I",code,4*(j+k))[0]
                    if b&0xfffffc1f not in (0xd61f0000,0xd63f0000) or (b>>5)&31!=fn:continue
                    a=start+4*j
                    receiver_candidates.append({"load":hex(a),"vptr":hex(a+4*d),"slot":hex(a+4*e),
                        "branch":hex(a+4*k),"base_register":owner,"object_register":obj,
                        "window":window(a-0x20,4*k+0x40)})
    # Link candidate instructions to nearby executable relocation targets for prioritization.
    # Distance is not a method boundary or an ownership proof.
    import bisect
    entry_refs={}
    for a in sorted(rel):
        t=rel[a].get("addend")
        if isinstance(t,int) and start<=t<end and t%4==0 and ptr(a)==t:
            entry_refs.setdefault(t,[]).append(a)
    entries=sorted(entry_refs)
    for q in receiver_candidates:
        a=int(q["load"],16);i=bisect.bisect_right(entries,a)-1
        near=[]
        for t in reversed(entries[max(0,i-3):i+1]):
            if 0<=a-t<=0x100:
                near.append({"entry":hex(t),"distance":a-t,"relocation_slots":[hex(x) for x in entry_refs[t]]})
        q["nearby_relocation_entries"]=near
    pool_report={"schema":"acnh303-cache-task-pool-factory-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in pool_factory_checks],
        "factory":{"initializer":"0x3e45490","factory_argument":"x3","factory_call":"0x3e455a4",
            "array_member":0x130,"pool_count_member":0x128,"task_owner_member":0xa0,
            "extra_factory_call":"0x3e455e4","dynamic_factory_identity_proven":False},
        "acquire":{"entry":"0x3e45620","available_flag":0x98,"list_base":0xf8,
            "node_offset_member":0x14,"return_receiver":"x21","wrapper_store":"0x3e453a8"},
        "direct_edges":pool_edges,"relocation_references":pool_relocs,
        "worker_root_aliases":pool_root_aliases,"worker_root_candidates":root_refs,
        "task_receiver_slot0_candidates":receiver_candidates,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("pool_initializer",0x3e45490,0x18c),("pool_acquire",0x3e45620,0x190),
            ("worker_executor",0x3e35f40,0x440),("queue_submit",0x2733718,0x88))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Factory virtual invocation and pool handoff verified; dynamic factory identity and task vptr not established. Pattern and nearby relocation entries are ranking candidates, not control-flow or receiver ownership evidence. No end-to-end callback or network success proof."}
    (out/"arrival_cache_task_pool_factory.json").write_text(json.dumps(pool_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_TASK_POOL_FACTORY",json.dumps({"checks":len(pool_factory_checks),
        "direct_edges":{k:len(v) for k,v in pool_edges.items()},"worker_root_candidates":len(root_refs),
        "receiver_candidates":len(receiver_candidates)}))
    # ARRIVAL-434D3: constrain the two member-pointer factory descriptors.
    # Exact windows from authenticated artifact 15560709401.
    factory_descriptor_checks=(
        (0x72892c,"681c02b0"),(0x728930,"690702f0"),(0x728934,"29c13191"),
        (0x728938,"082940f9"),(0x72893c,"750200f9"),(0x728940,"e3030091"),
        (0x728944,"810a40b9"),(0x728948,"820240f9"),(0x72894c,"e00315aa"),
        (0x728950,"e95700a9"),(0x728954,"e87f01a9"),(0x728958,"ce72dc94"),
        (0x72ce50,"951200f9"),(0x72ce54,"481c02b0"),(0x72ce58,"e3c30091"),
        (0x72ce5c,"082940f9"),(0x72ce60,"a1835fb8"),(0x72ce64,"e00315aa"),
        (0x72ce68,"620240f9"),(0x72ce6c,"e87f04a9"),(0x72ce70,"481c02b0"),
        (0x72ce74,"083540f9"),(0x72ce78,"08410091"),(0x72ce7c,"e85703a9"),
        (0x72ce80,"8461dc94"),(0x6ba9f8,"9c5343f9"),(0x6ba9fc,"970340f9"),
        (0x6baa00,"f70500b5"),(0x2733614,"08c12e91"),(0x2733618,"160140f9"),
        (0x2733620,"d50640f9"),(0x2741808,"80da45f9"),(0x274180c,"8dab7f97"),
        (0x2741810,"9fda05f9"))
    for a,h in factory_descriptor_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("factory descriptor drift "+hex(a))
    shared_member=ptr(0x4ab5050); factory_b_base=ptr(0x4ab5068)
    if shared_member is None or not start<=shared_member<end or shared_member%4:
        raise ValueError("shared factory member relocation is not executable")
    if factory_b_base is None:raise ValueError("factory B table relocation absent")
    factory_aps={"A":0x4817c70,"B":factory_b_base+0x10}
    factory_slots={}
    for name,ap in factory_aps.items():
        rows=[]
        for off in range(-0x10,0x60,8):
            a=ap+off;t=ptr(a);raw_bytes=matched(a,8)
            executable=t is not None and start<=t<end and t%4==0
            rows.append({"offset":off,"rva":hex(a),"target":hex(t) if t is not None else None,
                "raw":raw_bytes.hex() if raw_bytes is not None else None,"executable":executable,
                "window":window(t,0x180) if executable else []})
            if off>=0 and not executable:break
        if not any(q["offset"]==0 and q["executable"] for q in rows):
            raise ValueError("factory slot zero unresolved "+name)
        factory_slots[name]=rows
    # Collect direct calls reachable in the member's bounded window. These are
    # candidates, not function boundaries or proof of an actually executed path.
    member_rows=ins(shared_member,0x480)
    member_direct=[]
    member_formations=[]
    for j,i in enumerate(member_rows):
        w=int.from_bytes(i.bytes,"little")
        t=branch_target(w,i.address)
        if t is not None and start<=t<end and t%4==0 and i.mnemonic in ("b","bl"):
            member_direct.append({"site":hex(i.address),"kind":i.mnemonic,"target":hex(t),
                "window":window(t,0x140)})
        page=adrp_target(w,i.address)
        if page is None:continue
        for f in member_rows[j+1:j+9]:
            fw=int.from_bytes(f.bytes,"little");ad=add_imm(fw);ld=ldr_uimm(fw)
            loc=None;kind=None
            if ad and ad["rn"]==(w&31):loc=page+ad["imm"];kind="add"
            elif ld and ld["rn"]==(w&31) and fw&0xffc00000==0xf9400000:loc=page+ld["imm"];kind="ldr"
            if loc is None:continue
            value=ptr(loc)
            target=value if kind=="ldr" else loc
            if target is None:continue
            # Try address point and base+16 interpretations independently.
            points=[]
            for ap in (target,target+0x10):
                first=ptr(ap)
                if first is not None and start<=first<end and first%4==0:
                    slots_found=[]
                    for off in range(0,0x70,8):
                        method=ptr(ap+off)
                        if method is None or not start<=method<end or method%4:break
                        slots_found.append({"offset":off,"target":hex(method),
                            "window":window(method,0x100)})
                    points.append({"address_point":hex(ap),"slots":slots_found})
            if points:member_formations.append({"adrp":hex(i.address),"formation":hex(f.address),
                "kind":kind,"location":hex(loc),"relocation_target":hex(value) if value is not None else None,
                "candidate_address_points":points})
            if f.mnemonic in ("b","bl","blr","ret","br"):break
    root_destroy_edges=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*j;t=branch_target(w,a)
        if t==0x72c640:root_destroy_edges.append({"site":hex(a),"window":window(a-0x20,0x50)})
    factory_descriptor_report={"schema":"acnh303-cache-factory-descriptor-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in factory_descriptor_checks],
        "factory_descriptors":[{"name":"A","call":"0x728958","stack_base":0,
            "address_point":hex(factory_aps["A"]),"member_got":"0x4ab5050"},
            {"name":"B","call":"0x72ce80","stack_base":0x30,
            "address_point":hex(factory_aps["B"]),"vtable_got":"0x4ab5068","member_got":"0x4ab5050",
            "owner_executor_store":"0x72ce50","owner_executor_offset":0x20}],
        "shared_member_target":hex(shared_member),"factory_slots":factory_slots,
        "shared_member_window":[row(i) for i in member_rows],
        "member_direct_candidates":member_direct,"member_table_candidates":member_formations,
        "worker_root_destroy":{"root":"0x54a1bb0","destroy_call":"0x274180c",
            "destroy_method":"0x72c640","root_clear":"0x2741810","direct_edges":root_destroy_edges},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("worker_root_initialization",0x6ba9e4,0x220),("factory_A",0x728928,0x70),
            ("factory_B",0x72ce50,0xd0),("worker_group_destroy",0x72c640,0x420),
            ("worker_group_executor_consumer",0x2733610,0x1b0))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Factory member pointer provenance is authenticated when controls pass. Bounded member windows and address formations can cross functions and do not establish vptr stores or receiver ownership. Worker root construction and its association with factory B remain to be proven."}
    (out/"arrival_cache_factory_descriptor.json").write_text(json.dumps(factory_descriptor_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_FACTORY_DESCRIPTOR",json.dumps({"checks":len(factory_descriptor_checks),
        "shared_member":hex(shared_member),"address_points":{k:hex(v) for k,v in factory_aps.items()},
        "member_table_candidates":len(member_formations),"root_destroy_edges":len(root_destroy_edges)}))
    # ARRIVAL-434D4/E: exact factory and task vptr, authenticated artifact 15563715731.
    actual_task_checks=(
        (0x6ba9f8,"9c5343f9"),(0x6ba9fc,"970340f9"),(0x6baab4,"970300f9"),
        (0x6baad4,"e00317aa"),(0x6baae4,"57c70194"),
        (0x3e44284,"080040f9"),(0x3e44288,"1f600239"),(0x3e4428c,"023540f9"),
        (0x3e44290,"40001fd6"),(0x3e442a0,"f30300aa"),(0x3e442a4,"000840f9"),
        (0x3e442a8,"e00000b4"),(0x3e442ac,"680e40f9"),(0x3e442b0,"a1630091"),
        (0x3e442b4,"a80f00f9"),(0x3e442b8,"080040f9"),(0x3e442bc,"080140f9"),
        (0x3e442c0,"00013fd6"),(0x3e442c4,"680240f9"),(0x3e442c8,"e00313aa"),
        (0x3e442d0,"013140f9"),(0x3e442d8,"20001fd6"),
        (0x3e442dc,"c0035fd6"),(0x3e443dc,"28008052"),(0x3e443e0,"08600239"),
        (0x3e443e4,"c0035fd6"),(0x3e444fc,"c0035fd6"),(0x3e44500,"c0035fd6"))
    for a,h in actual_task_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("actual task execution drift "+hex(a))
    actual_task_relocations=((0x4ab46a0,0x54a1bb0),(0x4ab5050,0x728c98),
        (0x4ab5068,0x4817c60),(0x4adf1b8,0x4aa92e0),(0x4adf1b0,0x4aa9258),
        (0x4817c70,0x728db4))
    for a,t in actual_task_relocations:
        if ptr(a)!=t:raise ValueError("actual task relocation drift "+hex(a))
    actual_task_ap=0x4aa9268
    actual_task_slots=((0x28,0x3e44284),(0x30,0x3e44294),(0x38,0x3e442dc),
        (0x40,0x3e442e0),(0x48,0x3e443dc),(0x60,0x3e444fc),(0x68,0x3e44500))
    for off,t in actual_task_slots:
        if ptr(actual_task_ap+off)!=t:raise ValueError("actual task slot drift "+hex(off))
    ctor_rows=window(0x728c98,0x11c)
    ctor_map={int(q["rva"],16):q for q in ctor_rows}
    ctor_controls={0x728cec:"mov w1, #0xb0",0x728d00:"mov w0, #0xb0",
        0x728d20:"ldr x8, [x8, #0x1b8]",0x728d38:"add x8, x8, #0x10",
        0x728d44:"str x8, [x20]",0x728d8c:"ldr x8, [x8, #0x1b0]",
        0x728d90:"strb w9, [x20, #0x98]",0x728d9c:"add x8, x8, #0x10",
        0x728da0:"str x8, [x20]",0x728da4:"str x20, [x19]"}
    for a,expected in ctor_controls.items():
        if ctor_map.get(a,{}).get("instruction")!=expected:
            raise ValueError("actual task constructor instruction drift "+hex(a))
    actual_task_report={"schema":"acnh303-cache-actual-task-vtable-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in actual_task_checks],
        "relocations":[{"rva":hex(a),"target":hex(t)} for a,t in actual_task_relocations],
        "constructor":{"entry":"0x728c98","size":0xb0,"initial_vptr":"0x4aa92f0",
            "final_vptr":"0x4aa9268","final_store":"0x728da0","output_store":"0x728da4",
            "controls":[ctor_map[a] for a in ctor_controls],"window":ctor_rows},
        "task_slots":[{"offset":off,"target":hex(t),"window":window(t,0x100)}
            for off,t in actual_task_slots],
        "receiver_execution":{"task_offset":0x10,"entry":"0x3e44294","load":"0x3e442a4",
            "null_gate":"0x3e442a8","vptr_load":"0x3e442b8","slot_zero_load":"0x3e442bc",
            "call":"0x3e442c0","callback_primary_slot_zero":"0x723514",
            "callback_member":"0x723430","callback_clear":"0x723450"},
        "root_initialization":{"root":"0x54a1bb0","allocation_size":0x48,"publish":"0x6baab4",
            "initialize_call":"0x6baae4","initializer":"0x72c840","executor_member":0x20,
            "factory_call":"0x72ce80","consumer_executor_load":"0x2733718",
            "initializer_window":window(0x72c840,0x650)},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Static conditional dispatch chain for the observed factory and receiver, not proof of runtime success. Worker initializer C export independently supports the executor association; runtime creation, cancellation, request generation and island identity remain unresolved."}
    (out/"arrival_cache_actual_task_vtable.json").write_text(json.dumps(actual_task_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_ACTUAL_TASK_VTABLE",json.dumps({"opcode_checks":len(actual_task_checks),
        "constructor_controls":len(ctor_controls),"relocations":len(actual_task_relocations),
        "slots":len(actual_task_slots)}))
    # ARRIVAL-437: distinct completion/cancellation lifecycle, artifact 15563562568.
    lifecycle_slots=((0x10,0x3e44154),(0x18,0x3e44220),(0x40,0x3e442e0),
        (0x48,0x3e443dc),(0x50,0x3e443e8),(0x58,0x3e444f0))
    for off,t in lifecycle_slots:
        if ptr(0x4aa9268+off)!=t:raise ValueError("task lifecycle slot drift "+hex(off))
    lifecycle_checks=(
        (0x3e441c8,"7f5600f9"),(0x3e441cc,"684240b9"),(0x3e441d0,"1f1d0071"),
        (0x3e441e8,"affaff97"),(0x3e441ec,"e8008052"),(0x3e441f0,"7ffe01a9"),
        (0x3e441f4,"684200b9"),(0x3e441f8,"7f7e03a9"),(0x3e44230,"c9ffff97"),
        (0x3e442f0,"085440f9"),(0x3e442f8,"a80000b4"),(0x3e442fc,"49008052"),
        (0x3e44300,"090900b9"),(0x3e4430c,"755240f9"),(0x3e4431c,"59fd0294"),
        (0x3e44334,"098d4ff8"),(0x3e44338,"0a1580b9"),(0x3e44344,"492100a9"),
        (0x3e4435c,"091100b9"),(0x3e44360,"00000394"),(0x3e44368,"56fd0294"),
        (0x3e443a8,"58000094"),(0x3e443ac,"9f0a00f9"),(0x3e443c8,"20001fd6"),
        (0x3e443e0,"08600239"),(0x3e443f8,"080040f9"),(0x3e44400,"083940f9"),
        (0x3e44404,"00013fd6"),(0x3e44408,"685640f9"),(0x3e4440c,"a80000b4"),
        (0x3e44410,"69008052"),(0x3e44414,"090900b9"),(0x3e44420,"755240f9"),
        (0x3e44430,"14fd0294"),(0x3e44448,"098d4ff8"),(0x3e4444c,"0a1580b9"),
        (0x3e44458,"492100a9"),(0x3e44470,"091100b9"),(0x3e44474,"bbff0294"),
        (0x3e4447c,"11fd0294"),(0x3e444bc,"13000094"),(0x3e444c0,"9f0a00f9"),
        (0x3e444dc,"20001fd6"),(0x3e444f4,"08600239"),
        (0x3e44538,"080940b9"),(0x3e4453c,"1f0d0071"),(0x3e44544,"9f5600f9"),
        (0x3e4454c,"1f090071"),(0x3e44550,"9f5600f9"),(0x3e44554,"21030054"),
        (0x3e445a8,"091100b9"),(0x3e445ac,"6dff0294"))
    for a,h in lifecycle_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("task lifecycle opcode drift "+hex(a))
    # +70 is explicitly invoked by +50; previous enumeration stopped at +68.
    # Resolve from actual relocation, without preassigning a guessed RET target.
    hook70=ptr(0x4aa9268+0x70)
    hook70_exec=hook70 is not None and start<=hook70<end and hook70%4==0
    cancel_rows=window(0x3e42ca4,0x208)
    lifecycle_report={"schema":"acnh303-cache-task-lifecycle-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in lifecycle_checks],
        "slots":[{"offset":off,"target":hex(t)} for off,t in lifecycle_slots],
        "normal":{"entry":"0x3e442e0","associated_object_offset":0xa8,"associated_state_offset":8,
            "state_store":"0x3e44300","state_if_object_present":2,"pool_count_increment":"0x3e4435c",
            "pool_signal":"0x3e44360","available_slot":"0x3e443dc"},
        "cancel":{"entry":"0x3e443e8","associated_object_offset":0xa8,"associated_state_offset":8,
            "state_store":"0x3e44414","state_if_object_present":3,"pool_count_increment":"0x3e44470",
            "pool_signal":"0x3e44474","available_slot":"0x3e444f0",
            "hook70_call":"0x3e44404","hook70_target":hex(hook70) if hook70 is not None else None,
            "hook70_executable":hook70_exec,"hook70_window":window(hook70,0x100) if hook70_exec else []},
        "destructor":{"entry":"0x3e44154","task_state_offset":0x40,"terminal_value":7,
            "detach_call":"0x3e441e8","clear_task_18_20":"0x3e441f0","clear_task_30_38":"0x3e441f8",
            "release_entry":"0x3e44220"},
        "cancel_dispatch":{"entry":"0x3e42ca4","window":cancel_rows,
            "c_export_reference":"derived/3.0.3/ghidra12.2/c/2c/03f42ca4.c",
            "c_export_blob":"6cd8ae010a2aedc31d4186be67e19dfb216dd4ff",
            "c_export_semantics":{"state2_calls_vtable_50":True,"sets_task_state_1":True,
                "calls_vtable_58":True,"clears_task_30":True,"may_call_distinct_task_38_object":True,
                "may_wait_for_other_states":True}},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,size)} for n,a,size in (
            ("normal_recycle",0x3e442e0,0xfc),("cancel_recycle",0x3e443e8,0x108),
            ("associated_recycle",0x3e44508,0xcc),("destructor",0x3e44154,0xcc),
            ("cancel_dispatch_full",0x3e42ca4,0x208),("generic_executor",0x3e44a6c,0x184))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Normal and cancellation recycle slots differ and associated-object state writes are conditional. The cancellation hook +70 and other indirect callbacks must be inspected before concluding no callback execution or clear. Neither task state nor pool availability proves network success."}
    (out/"arrival_cache_task_lifecycle.json").write_text(json.dumps(lifecycle_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_TASK_LIFECYCLE",json.dumps({"checks":len(lifecycle_checks),
        "slots":len(lifecycle_slots),"hook70":lifecycle_report["cancel"]["hook70_target"]}))
    # ARRIVAL-437D/E: exact no-op cancellation hook and initial notification provenance.
    cancel_noop_checks=(
        (0x3e44504,"c0035fd6"),(0x728d94,"9f7e0aa9"),
        (0x2733778,"090940f9"),(0x273377c,"e9ff04a9"),
        (0x3e4492c,"881a40f9"),(0x3e44930,"681e00f9"),
        (0x3e44944,"680240f9"),(0x3e44948,"081540f9"),(0x3e4494c,"00013fd6"),
        (0x3e42df4,"801e40f9"),(0x3e42e04,"c00000b4"),(0x3e42e08,"9f1e00f9"),
        (0x3e42e10,"080040f9"),(0x3e42e14,"080140f9"),(0x3e42e18,"00013fd6"),
        (0x3e42e38,"082940f9"),(0x3e42e3c,"00013fd6"),
        (0x3e42e44,"9f1600f9"),(0x3e42e48,"884200b9"),
        (0x3e42e6c,"082d40f9"),(0x3e42e70,"00013fd6"),
        (0x3e44400,"083940f9"),(0x3e44404,"00013fd6"),
        (0x3e44408,"685640f9"),(0x3e4440c,"a80000b4"),
        (0x3e44488,"930e40f9"),(0x3e44498,"081140f9"),(0x3e4449c,"00013fd6"),
        (0x3e444bc,"13000094"),(0x3e444d4,"011540f9"),(0x3e444dc,"20001fd6"))
    for a,h in cancel_noop_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("cancel noop provenance drift "+hex(a))
    if ptr(0x4aa92d8)!=0x3e44504:raise ValueError("cancel hook relocation drift")
    # Scan exact 64-bit unsigned immediate STR and integer STP offset stores to
    # task-shaped member offsets. These are global patterns, not proven task writes.
    writer_candidates={str(o):[] for o in (0x10,0x30,0x38,0xa8)}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        offset=None;size=None;kind=None;regs=[]
        if w&0xffc00000==0xf9000000:
            offset=((w>>10)&0xfff)*8;size=8;kind="str";regs=[w&31]
        elif w&0xffc00000==0xa9000000:
            imm=(w>>15)&0x7f
            offset=(imm-128 if imm&64 else imm)*8;size=16;kind="stp"
            regs=[w&31,(w>>10)&31]
        if offset is None:continue
        for o in (0x10,0x30,0x38,0xa8):
            if offset<=o<offset+size and (o-offset)%8==0:
                a=start+j*4
                writer_candidates[str(o)].append({"rva":hex(a),"kind":kind,
                    "base_register":(w>>5)&31,"value_register":regs[(o-offset)//8],
                    "bytes":w.to_bytes(4,"little").hex()})
    # Full-text candidate lists deliberately omit instruction windows to bound artifact size.
    # A base register number is not an object identity. Pair/pre/post-index, SIMD,
    # indirect writes and calls remain outside this limited scan.
    cancel_noop_report={"schema":"acnh303-cache-cancel-noop-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in cancel_noop_checks],
        "hook":{"slot":"0x4aa92d8","target":"0x3e44504","single_ret":True,
            "window":window(0x3e44504,4)},
        "initial_task_association":{"constructor_zero_a0_a8":"0x728d94",
            "later_a8_mutation_excluded":False},
        "initial_cancel_notification":{"parameter_offset":0x30,"task_offset":0x38,
            "zero_store":"0x273377c","copy_load":"0x3e4492c","copy_store":"0x3e44930",
            "task_virtual_28_call":"0x3e4494c",
            "cancel_load":"0x3e42df4","null_gate":"0x3e42e04","indirect_call":"0x3e42e18",
            "later_mutation_excluded":False},
        "associated_path":{"gate":"0x3e4440c","associated_lock_call":"0x3e4449c",
            "associated_recycle_call":"0x3e444bc","associated_unlock_tail":"0x3e444dc",
            "dynamic_associated_type_proven":False},
        "writer_scan":{"scope":"text unsigned offset STR X and offset STP X only",
            "ownership_proven":False,"candidate_counts":{k:len(v) for k,v in writer_candidates.items()},
            "candidates":writer_candidates},
        "runtime_verified":False,"production_eligible":False,
        "limits":"Known actual +70 hook is RET. Initial task+38 and task+A8 are zero, not invariant proofs; cancellation notification or associated-object paths remain conditional. No guarantee callback remains nonnull across concurrent requests or other producers."}
    (out/"arrival_cache_cancel_noop.json").write_text(json.dumps(cancel_noop_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_CANCEL_NOOP",json.dumps({"checks":len(cancel_noop_checks),
        "hook":"0x3e44504","writer_candidates":cancel_noop_report["writer_scan"]["candidate_counts"]}))
    # ARRIVAL-436: explicit model of the shared receiver, not an original-game emulator.
    # These evidence inputs are validated earlier in this run against the ELF.
    if not queue_poll_report["queue"]["callback_pointer_published_before_capacity_check"]:
        raise ValueError("generation model publication premise missing")
    if not queue_poll_report["queue"]["enqueue_full_branch_skips_record"]:
        raise ValueError("generation model full queue premise missing")
    if handoff_report["record_receiver_path"]["task_member"]!=0x10:
        raise ValueError("generation model receiver transfer premise missing")
    if ptr(0x4aa92d8)!=0x3e44504 or matched(0x3e44504,4)!=bytes.fromhex("c0035fd6"):
        raise ValueError("generation model cancel hook premise missing")
    # Labels A/B are synthetic request identifiers, NOT recovered game fields.
    # Assume one stable receiver, capacity one, no extra admission gate,
    # normal return from invoked callback, and the modeled cancellation branch.
    def generation_trace(ops):
        pending=[];callback=None;mode=None;active=None;executed=[];events=[]
        for op,label,m in ops:
            before=callback
            result=None
            if op=="register":
                callback=label;mode=m
                if len(pending)<1:
                    pending.append(label);result="queued"
                else:result="full_skipped"
            elif op=="take":
                if active is not None or not pending:raise ValueError("invalid model take")
                active=pending.pop(0);result=active
            elif op=="execute":
                if active is None:raise ValueError("invalid model execute")
                if callback is not None:executed.append({"queued_label":active,
                    "observed_callback_label":callback,"observed_mode":mode})
                callback=None;active=None;result="return_1"
            elif op=="cancel":
                if active is None:raise ValueError("invalid model cancel")
                active=None;result="no_op_hook"
            elif op=="poll":
                result=int(callback is None)
            else:raise ValueError("unknown model operation")
            events.append({"operation":op,"label":label,"mode_input":m,
                "callback_before":before,"callback_after":callback,"mode_after":mode,
                "queue_after":list(pending),"active_after":active,"result":result})
        return {"events":events,"executed":executed,"final_callback":callback}
    model_specs=[
        ("initial_null", [("poll","A",None)]),
        ("ordinary_return", [("register","A",3),("take",None,None),("execute",None,None),("poll","A",None)]),
        ("full_queue_overwrites_shared_receiver", [("register","A",3),("register","B",4),
            ("take",None,None),("execute",None,None),("poll","B",None)]),
        ("inflight_receiver_replaced", [("register","A",3),("take",None,None),("register","B",4),
            ("execute",None,None),("poll","B",None)]),
        ("cancel_noop_leaves_pending_pointer", [("register","A",3),("take",None,None),
            ("cancel",None,None),("poll","A",None)]),
        ("second_request_runs_with_null_callback", [("register","A",3),("take",None,None),
            ("register","B",4),("execute",None,None),("take",None,None),
            ("execute",None,None),("poll","B",None)]),
        ("same_mode_join_rollback_labels", [("register","A",3),("take",None,None),
            ("register","B",3),("execute",None,None),("poll","B",None)])
    ]
    model_results={name:generation_trace(ops) for name,ops in model_specs}
    def model_require(name,condition):
        if not condition:raise ValueError("generation model regression: "+name)
    model_require("initial null",model_results["initial_null"]["events"][-1]["result"]==1)
    model_require("ordinary",model_results["ordinary_return"]["executed"]==
        [{"queued_label":"A","observed_callback_label":"A","observed_mode":3}])
    full=model_results["full_queue_overwrites_shared_receiver"]
    model_require("full",full["events"][1]["result"]=="full_skipped" and
        full["executed"][0]["observed_callback_label"]=="B" and full["events"][-1]["result"]==1)
    inflight=model_results["inflight_receiver_replaced"]
    model_require("inflight",inflight["executed"][0]["queued_label"]=="A" and
        inflight["executed"][0]["observed_mode"]==4 and inflight["events"][-1]["queue_after"]==["B"])
    model_require("cancel",model_results["cancel_noop_leaves_pending_pointer"]["events"][-1]["result"]==0)
    model_require("null execution",len(model_results["second_request_runs_with_null_callback"]["executed"])==1)
    model_require("same mode",model_results["same_mode_join_rollback_labels"]["executed"][0]["observed_callback_label"]=="B")
    generation_report={"schema":"acnh303-cache-request-generation-model-v1",
        "evidence":{"registration_publish":[{"mode":m,"mode_store":hex(b),"callback_store":hex(c),
            "capacity_branch":hex(q[0]+12)} for (a,m,b,c,e),q in
            zip(mode_registrations,(callback_queue_specs[4],callback_queue_specs[0],
                callback_queue_specs[1],callback_queue_specs[2],callback_queue_specs[3]))],
            "queue_payload":"shared receiver pointer at record+8, copied to task+10",
            "execution_loads":["0x72343c","0x723448"],"execution_clear":"0x723450",
            "poll_entries":["0x1c597c4","0x1c5d7e8","0x1c61dd8"],
            "cancel_hook":"0x3e44504"},
        "assumptions":["synthetic labels distinguish registrations, not actual pointer values",
            "stable shared receiver; abstract capacity one for counterexample",
            "no external admission or serialization gate between modeled registrations",
            "normal callback return and no extra concurrent writer except the modeled registration",
            "cancel model covers only known no-op hook with absent independent notification and association"],
        "cases":model_results,"model_case_count":len(model_results),
        "required_detector_evidence":["request identity or independently correlated observation generation",
            "target field identity", "fresh map publication", "positive arrival state and cancellation exclusion"],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Counterexamples test sufficiency of pointer nullity under explicitly stated assumptions, not reachability in actual game. Actual callback addresses may be identical; labels are logical registrations. External admission gates, queue serialization, runtime ordering, and native generation fields are not established."}
    (out/"arrival_cache_request_generation_model.json").write_text(json.dumps(generation_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_REQUEST_GENERATION_MODEL",json.dumps({"model_cases":len(model_results),
        "runtime_verified":False,"native_generation_field_proven":False}))
    # ARRIVAL-436B/C: registration order and import-symbol provenance.
    # The five exact windows are from the previously accepted native artifact.
    registration_sync_specs=(
        ("join",0x1c59734,0x1c59748,0x1c59758,0x1c597a4,0x1c58ff4),
        ("rollback",0x1c5d768,0x1c5d77c,0x1c5d78c,0x1c5d7e4,0x1c5d6a0),
        ("leave",0x1c61d40,0x1c61d54,0x1c61d64,0x1c61dbc,0x1c61c38),
        ("mode5",0x1c94e70,0x1c94e84,0x1c94e94,0x1c94ee0,None),
        ("mode7",0x1b7289c,0x1b728b0,0x1b728c0,0x1b72918,0x1b7286c))
    sync_call_bytes=("4ea88a94","41988a94","cb868a94","7fba8994","f4438e94")
    sync_release_bytes=("47a88a94","37988a14","c1868a14","78ba8994","ea438e14")
    sync_controls=[]
    sync_rows=[]
    for n,(flow,base,acquire,capacity,release,entry) in enumerate(registration_sync_specs):
        checks=((base,"540140f9" if flow=="mode5" else "140140f9"),
            (base+4,"b3820091"),(base+8,"882a00b9" if flow=="mode5" else "8b2a00b9"),
            (base+12,"8c1200f9" if flow=="mode5" else "8a1200f9"),
            (base+16,"e00313aa"),(acquire,sync_call_bytes[n]),(capacity,"4a020054"),
            (release,sync_release_bytes[n]))
        sync_controls.extend(checks)
        for a,h in checks:
            if matched(a,4)!=bytes.fromhex(h):raise ValueError("registration synchronization drift "+hex(a))
        sync_rows.append({"flow":flow,"entry":hex(entry) if entry is not None else None,
            "receiver_load":hex(base),"synchronization_argument":"queue root +0x20",
            "mode_store":hex(base+8),"callback_store":hex(base+12),
            "acquire_thunk_call":hex(acquire),"capacity_branch":hex(capacity),
            "release_thunk_call":hex(release),"publication_precedes_acquire":True,
            "prefix_window":window(entry,base+16-entry) if entry is not None else window(base-0x100,0x110)})
    # Read actual ELF64 dynamic symbols through authenticated NSO MOD0 tags.
    # The tags were decoded by r100; no third-party parser or guessed names.
    dynamic_tags=native_dynamic_tags
    def unique_dynamic_tag(t):
        vals=dynamic_tags.get(t,[])
        if len(vals)!=1:raise ValueError("missing/ambiguous dynamic tag "+str(t))
        return vals[0]
    symtab=unique_dynamic_tag(6);strtab=unique_dynamic_tag(5)
    strsz=unique_dynamic_tag(10);syment=unique_dynamic_tag(11)
    if syment!=24 or not 0<strsz<=128*1024*1024:raise ValueError("invalid dynamic symbol layout")
    import_records=[]
    for slot in (0x4ae03f8,0x4ae0418):
        rr=rel.get(slot,{})
        if rr.get("table")!="JMPREL" or rr.get("type")!=1026:raise ValueError("sync import relocation drift")
        index=rr["symbol"]
        sb=matched(symtab+index*syment,syment)
        if sb is None:raise ValueError("dynamic symbol cross-check failed")
        no,info,other,shndx,value,size=struct.unpack("<IBBHQQ",sb)
        if not 0<=no<strsz:raise ValueError("invalid dynamic symbol name offset")
        name_bytes=bytearray()
        for p in range(no,min(strsz,no+1024)):
            b=matched(strtab+p,1)
            if b is None:raise ValueError("dynamic name cross-check failed")
            if b==bytes(1):break
            name_bytes.extend(b)
        else:raise ValueError("unterminated dynamic name")
        import_records.append({"slot":hex(slot),"symbol_index":index,
            "symbol_name":name_bytes.decode("utf-8"),"info":info,"section_index":shndx,
            "value":hex(value),"size":size})
    # Candidate caller/relocation inventory for the four known method entries.
    # The mode5 function entry has not yet been identified.
    entry_targets={e:f for f,_,_,_,_,e in registration_sync_specs if e is not None}
    entry_edges={f:[] for f in entry_targets.values()}
    entry_relocs={f:[] for f in entry_targets.values()}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*j;t=branch_target(w,a)
        if t in entry_targets:entry_edges[entry_targets[t]].append({"site":hex(a),"window":window(a-0x60,0xa0)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in entry_targets and ptr(a)==t:entry_relocs[entry_targets[t]].append(hex(a))
    # Mode7 has a straight-line method prefix from its prologue to publication.
    mode7_prefix=window(0x1b7286c,0x1b728ac-0x1b7286c)
    prefix_transfers=[q for q in mode7_prefix if q["instruction"].split()[0] in
        ("b","bl","blr","br","ret","cbz","cbnz","tbz","tbnz") or q["instruction"].startswith("b.")]
    if prefix_transfers:raise ValueError("mode7 registration prefix transfer drift")
    registration_sync_report={"schema":"acnh303-cache-registration-sync-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in sync_controls],
        "registrations":sync_rows,"import_symbols":import_records,
        "known_entry_direct_edges":entry_edges,"known_entry_relocations":entry_relocs,
        "mode7_straight_line_prefix":mode7_prefix,
        "local_queue_sync_covers_registration_stores":False,
        "external_admission_gate_proven":False,"mode5_function_entry_proven":False,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Publication order before the queue synchronization call is proven locally. Import names are extracted from authenticated dynamic symbols. Outer locks, dispatcher ordering, and interthread happens-before are not established. No claim of an actual reachable race or native request-generation counter."}
    (out/"arrival_cache_registration_sync.json").write_text(json.dumps(registration_sync_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_CACHE_REGISTRATION_SYNC",json.dumps({"checks":len(sync_controls),
        "imports":[x["symbol_name"] for x in import_records],"registrations":len(sync_rows),
        "direct_edges":{k:len(v) for k,v in entry_edges.items()}}))
    # ARRIVAL-441: authenticated ownership guards and unresolved third request body.
    owner_controls=((0xc6f5dc,"088c4ef8"),(0xc6f5e0,"e80000b4"),(0xc6f5e4,"090140f9"),
        (0xc6f5e8,"3f0100f1"),(0xc6f5ec,"201140fa"),(0xc6f5f0,"61000054"),
        (0xc6f5f4,"1f0000f9"),(0xc6f5f8,"1f0100f9"),(0xc6f5fc,"c0035fd6"),
        (0xc6f61c,"288d4ef8"),(0xc6f624,"e80000b4"),(0xc6f628,"0a0140f9"),
        (0xc6f62c,"5f0100f1"),(0xc6f630,"401149fa"),(0xc6f634,"61000054"),
        (0xc6f638,"3f0100f9"),(0xc6f63c,"1f0100f9"),(0xc6f874,"11773f14"),
        (0x103cc90,"007c0ea9"),(0x103cc98,"1f7c0fa9"),(0xc6f9f4,"c0035fd6"))
    for a,h in owner_controls:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("result owner guard drift "+hex(a))
    for off,t in ((0x10,0xc6f5d0),(0x18,0xc6f600),(0x40,0xc6f698),(0x48,0xc6f894),(0x50,0xc6f9f4)):
        if ptr(0x4851e58+off)!=t:raise ValueError("NetDemoLock owner slot drift")
    if branch_target(int.from_bytes(matched(0xc6f874,4),"little"),0xc6f874)!=0x1c4d4b8:
        raise ValueError("third request edge drift")
    request_targets={0x1c4d4b8:"third_request",0x1c4cda8:"leave_request",0x1cbeee0:"purge_request",
        0xc6f5d0:"destructor",0xc6f600:"deleting_destructor"}
    request_edges={n:[] for n in request_targets.values()}
    request_relocs={n:[] for n in request_targets.values()}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+4*j;t=branch_target(w,a)
        if t in request_targets:request_edges[request_targets[t]].append({"site":hex(a),"window":window(a-0x20,0x40)})
    for a in sorted(rel):
        t=rel[a].get("addend")
        if t in request_targets and ptr(a)==t:request_relocs[request_targets[t]].append(hex(a))
    # Exact owner-pointer offset patterns in bounded method windows only.
    # Object ownership of each access must be established separately.
    request_focus=[]
    for name,a,n in (("third_request",0x1c4d4b8,0x480),("leave_request",0x1c4cda8,0x300),
        ("purge_request",0x1cbeee0,0x300),("result_destructor",0xc6f5d0,0x30),
        ("result_deleting_destructor",0xc6f600,0x90),("action_consumer",0xc6f894,0x160)):
        rows=window(a,n)
        request_focus.append({"name":name,"rva":hex(a),"window":rows,
            "mailbox_offset_candidates":[q for q in rows if any(x in q["instruction"] for x in
                ("#0x3e0]","#0x3e4]","#0x3e8]","#0x3ec]","#0x3f0]","#0xe8]"))]})
    owner_report={"schema":"acnh303-result-owner-guard-v1","checks":[{"rva":hex(a),"bytes":h} for a,h in owner_controls],
        "destructor_guard":{"self_result_offset":0xe8,"compare":"0xc6f5ec","clear_self":"0xc6f5f4","clear_slot":"0xc6f5f8",
            "deleting_compare":"0xc6f630","deleting_clear_self":"0xc6f638","deleting_clear_slot":"0xc6f63c"},
        "third_request_entry":"0x1c4d4b8","direct_edges":request_edges,"relocation_references":request_relocs,"focus":request_focus,
        "runtime_verified":False,"production_eligible":False,
        "limits":"Bounded original windows can cross function boundaries. Ownership guard does not establish backlink lifetime or atomicity. No claim of global admission or actual map arrival."}
    (out/"arrival_result_owner_guard.json").write_text(json.dumps(owner_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_RESULT_OWNER_GUARD",json.dumps({"checks":len(owner_controls),"third_request_edges":len(request_edges["third_request"])}))
    # ARRIVAL-443: narrow byte-selector audit plus known Registry class methods.
    backend_gate_controls=((0x25f5064,"a0020054"),(0x25f5084,"fb3c6494"),
        (0x25f50b8,"684e5139"),(0x25f50bc,"08010032"),(0x25f50c0,"684e1139"),
        (0x2569308,"094d5139"),(0x2569314,"09010037"),(0x2569338,"009940f9"),
        (0x1c966d0,"094d5139"),(0x1c966dc,"49010037"),(0x1c96708,"009940f9"),
        (0x275f39c,"094d5139"),(0x275f3a8,"09010037"),(0x275f3cc,"009940f9"))
    for a,h in backend_gate_controls:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("backend gate drift "+hex(a))
    # Offset-byte stores are candidates. Do not infer receiver ownership from offset.
    backend_gate_accesses=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if (w&0xffc00000) not in (0x39000000,0x39400000):continue
        if (w>>10)&0xfff!=0x453:continue
        a=start+4*j
        backend_gate_accesses.append({"site":hex(a),"kind":"load" if w&0x00400000 else "store",
            "base_register":(w>>5)&31,"value_register":w&31,"window":window(a-0x18,0x38)})
    if not any(x["site"]=="0x25f50c0" and x["kind"]=="store" for x in backend_gate_accesses):
        raise ValueError("backend gate store control missing")
    registry_gate_slots=((0x30,0x377fc24),(0x38,0x377fc4c),(0x40,0x377fc70),
        (0x48,0x3780204),(0x58,0x377e5d0),(0x78,0x377e994),
        (0x80,0x377ea24),(0x88,0x377eab4))
    registry_gate_methods=[]
    for off,t in registry_gate_slots:
        if ptr(0x4a60680+off)!=t:raise ValueError("registry consumer slot drift "+hex(off))
        registry_gate_methods.append({"slot":hex(off),"entry":hex(t),"window":window(t,0x140 if off==0x58 else 0x90)})
    backend_gate_report={"schema":"acnh303-arrival-backend-gate-v1",
        "checks":[{"rva":hex(a),"bytes":h} for a,h in backend_gate_controls],
        "gate_offset":0x453,"access_candidates":backend_gate_accesses,
        "registry_methods":registry_gate_methods,
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in (
            ("copy",0x25f5030,0xf0),("backend_compare",0x25692d0,0x154),
            ("external_compare_caller",0x1c9da80,0xc0),("player_copy",0x275f270,0x280))],
        "runtime_verified":False,"production_eligible":False,
        "limits":"Byte access candidates require receiver provenance; bounded method windows may cross boundaries. Registry slot offsets are not owner member offsets. Gate does not prove completed copy or a unique map epoch."}
    (out/"arrival_backend_gate_provenance.json").write_text(json.dumps(backend_gate_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_BACKEND_GATE_PROVENANCE",json.dumps({"checks":len(backend_gate_controls),
        "byte_access_candidates":len(backend_gate_accesses),"registry_slots":len(registry_gate_slots)}))
    # ARRIVAL-443H/I: resolve shared embedded selector via actual constructor GOT.
    selector_checks=[]
    for a in (0x11ca3c0,0x11c7338,0x11cf650):
        selector_checks.extend(((a,"28008052"),(a+4,"08900639"),(a+8,"089801b9"),
            (a+16,"083542f9"),(a+20,"08410091"),(a+24,"1fa018a9")))
        w=int.from_bytes(matched(a+12,4),"little")
        if adrp_target(w,a+12)!=0x4acb000 or w&31!=8:
            raise ValueError("selector GOT page drift")
    selector_checks.extend(((0x1159070,"80420691"),(0x1159078,"080540f9"),
        (0x1159084,"1f080071"),(0x1159090,"0131959a"),
        (0x1159364,"88924639"),(0x1159370,"287968f8"),(0x1159378,"809a01b9"),
        (0x11e46dc,"f60313aa"),(0x11e46f0,"c88e42f8"),(0x11e4784,"c8420691"),
        (0x11e4798,"2fc99594")))
    for a,h in selector_checks:
        if matched(a,4)!=bytes.fromhex(h):raise ValueError("selector provenance drift "+hex(a))
    selector_base=ptr(0x4acb468)
    if selector_base is None:raise ValueError("selector GOT relocation absent")
    selector_ap=selector_base+0x10
    selector_slots=[]
    for off in range(0,0x30,8):
        a=selector_ap+off;t=ptr(a)
        if off==8 and (t is None or not start<=t<end):raise ValueError("selector slot +8 absent")
        selector_slots.append({"offset":hex(off),"slot_rva":hex(a),"target":hex(t) if t is not None else None,
            "relocation":rel.get(a),"window":window(t,0x80) if t is not None and start<=t<end else []})
    selector_targets={int(q["target"],16) for q in selector_slots[:2] if q["target"] is not None}
    selector_edges=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        a=start+j*4;t=branch_target(w,a)
        if t in selector_targets:selector_edges.append({"site":hex(a),"target":hex(t),"window":window(a-0x10,0x24)})
    # Discover reference aliases, not inferred ownership or exact class boundary.
    selector_aliases=[hex(a) for a in sorted(rel) if rel[a].get("addend")==selector_base and ptr(a)==selector_base]
    selector_report={"schema":"acnh303-layer-selector-v1","checks":[{"rva":hex(a),"bytes":h} for a,h in selector_checks],
        "got":"0x4acb468","got_target":hex(selector_base),"address_point":hex(selector_ap),
        "got_aliases":selector_aliases,"slots":selector_slots,"direct_edges":selector_edges,
        "constructor_cache_initial":1,"constructor_method_index_initial":1,
        "bitmap_base_correction":{"register":"x22","layer_bias":0x28,"instruction_offset":0x190,"actual_member":0x1b8},
        "focus":[{"name":n,"rva":hex(a),"window":window(a,s)} for n,a,s in (
            ("snapshot_index",0x1159024,0x328),("cached_selector",0x115934c,0x11c),
            ("bitmap_allocator",0x3756c54,0x128),("work_init",0x11e4640,0x4c0))],
        "native_generation_proven":False,"runtime_verified":False,"production_eligible":False,
        "limits":"Slots beyond +8 are neighboring relocation candidates, not proven class extent. Bounded windows may cross method boundaries. No proof of monotonic cache value, active map identity or runtime generation."}
    (out/"arrival_layer_selector_provenance.json").write_text(json.dumps(selector_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_LAYER_SELECTOR_PROVENANCE",json.dumps({"checks":len(selector_checks),"address_point":hex(selector_ap),"direct_edges":len(selector_edges)}))
    # State name pointer audit, independent of behavioral registry decoding.
    # Session constructor registers 47 names into a separate 16-byte descriptor
    # table. Resolve literal address formation before each registration call.
    session_names=("cInvalid cStartup cCleanup cReady cSearchSession cBeginHost cEndHost cHost "
        "cCloseSession cOpenSession cConnect cDisconnect cWaitEntry cEntry cCancelEntry cJoinGame "
        "cVisitor cHostCheckAcceptVisitor cHostCancelAcceptVisitor cHostAcceptNewVisitor "
        "cVisitorSetupAcceptVisitor cVisitorAcceptNewVisitor cVisitorRequestLeave cVisitorCancelLeave "
        "cVisitorLeave cHostCheckLeaveVisitor cHostCancelLeaveVisitor cHostSeeOffLeaveVisitor "
        "cStayVisitorSetupSeeOffVisitor cVisitorSeeOffLeaveVisitor cHostRequestPurge cHostCancelPurge "
        "cHostPurgeSession cVisitorSetupPurge cVisitorPurgeSession cRollbackHost cRollbackVisitor "
        "cSelfError cError cVisitorRequestGymnastics cVisitorCancelGymnastics cVisitorSetupGymnastics "
        "cVisitorRadioGymnastics cHostCheckGymnastics cHostCancelGymnastics cHostRadioGymnastics "
        "cHostReturnFromCloudIsland").split()
    state_name_rows=[]
    state_name_segment=[]
    for state_ins in ins(0x1c41828,0x1a28):
        state_word=int.from_bytes(state_ins.bytes,"little")
        if state_ins.mnemonic=="bl" and branch_target(state_word,state_ins.address)==0x3dbaf40:
            state_idx=len(state_name_rows)
            if state_idx>=len(session_names):raise ValueError("extra online state name call")
            state_literal="State::"+session_names[state_idx]
            # Recover the stack descriptor's second word directly from its
            # preceding ADR/ADRP+ADD sequence; require authenticated NUL bytes.
            state_regmap={}
            state_matches=[]
            for si in state_name_segment:
                sw=int.from_bytes(si.bytes,"little")
                sa=adr_target(sw,si.address);spage=adrp_target(sw,si.address);sad=add_imm(sw)
                state_new={}
                if sa is not None:state_new[sw&31]=sa
                elif spage is not None:state_new[sw&31]=spage
                elif sad and sad["rn"] in state_regmap:
                    state_new[sad["rd"]]=state_regmap[sad["rn"]]+sad["imm"]
                if si.mnemonic=="stp" and si.op_str.endswith(", [sp, #8]") and len(si.operands)==3:
                    sr=idx(si,si.operands[1].reg)
                    target=state_regmap.get(sr)
                    if target is not None and matched(target,len(state_literal)+1)==state_literal.encode("ascii")+bytes(1):
                        state_matches.append({"literal_rva":hex(target),"descriptor_store_rva":hex(si.address)})
                try:
                    for sr in si.regs_access()[1]:state_regmap.pop(idx(si,sr),None)
                except Exception:state_regmap={}
                state_regmap.update(state_new)
            if len(state_matches)!=1:raise ValueError("online name descriptor unresolved "+state_literal)
            state_name_rows.append({"index":state_idx,"name":state_literal,
                **state_matches[0],"register_call_rva":hex(state_ins.address)})
            state_name_segment=[]
        else:state_name_segment.append(state_ins)
    if len(state_name_rows)!=47:raise ValueError("online state name count drift")
    name_desc_vbase=ptr(0x4ab2020)
    name_desc_ap=name_desc_vbase+0x10 if name_desc_vbase is not None else None
    name_desc_setter=ptr(name_desc_ap+0x10) if name_desc_ap is not None else None
    name_report={"schema":"acnh303-online-state-name-addresses-v1",
        "online_names":state_name_rows,"state_name_descriptor_got_rva":"0x4ab2020",
        "name_descriptor_address_point_rva":hex(name_desc_ap) if name_desc_ap is not None else None,
        "name_descriptor_setter_rva":hex(name_desc_setter) if name_desc_setter is not None else None,
        "setter_window":window(name_desc_setter,0x80) if name_desc_setter is not None and start<=name_desc_setter<end else [],
        "init_window":window(0x3dbac90,0x200),"register_window":window(0x3dbaf40,0x220),
        "runtime_verified":False,"production_eligible":False,
        "limits":"Authenticated literal registration addresses; runtime descriptor contents require setter and device verification. No game calls or writes."}
    (out/"arrival_online_state_names.json").write_text(json.dumps(name_report,indent=2)+chr(10),encoding="utf-8")
    print("ARRIVAL_ONLINE_STATE_NAMES",json.dumps({"names":len(state_name_rows),"setter":name_report["name_descriptor_setter_rva"]}))
    names=sorted(set(NAMES+STEPS)|{n.removeprefix("EventFlowAction").removeprefix("EventFlowQuery") for n in NAMES})
    literals=survey(elf,es,names,site_cap=64)
    refs,_=locate_xrefs(elf,es,literals,cap_per_term=64)
    bind=json.loads((root/"UnPack/1/EventFlow/Info/BindInfo.json").read_text("utf-8"))["tree"]["root"]
    aliases={k:[x for x in bind[k] if x.get("Key") in names or x.get("Value") in names]
             for k in ("ActionBindData","QueryBindData")}
    # Identify original step-string and integer-hash occurrences in matching NSO
    # mapped data; these are not confirmed enum values or state writers.
    occurrences=[]
    for h,ns in hashes.items():
        if not any(n["full_name"] in STEPS for n in ns):continue
        needle=struct.pack("<I",h);locations=[];total=0
        for a,data in mapped:
            pos=0
            while True:
                pos=data.find(needle,pos)
                if pos<0:break
                if (a+pos)%4==0 and matched(a+pos,4)==needle:
                    total+=1
                    if len(locations)<128:locations.append(va(a+pos))
                pos+=1
        occurrences.append({"hash":hex(h),"names":ns,"aligned_count":total,"locations":locations,"truncated":total>len(locations)})
    report={"schema":"acnh303-arrival-native-candidates-v1","elf_sha256":sha(elf),"nso_sha256":sha(nso),
            "build_id":nso[0x40:0x60].hex(),"elf_base":hex(elfbase),"ghidra_base":hex(BASE),
            "control_verified":True,"factory_candidates":factories,"constructors":constructors,
            "name_hashes":{hex(k):v for k,v in hashes.items()},"literal_locations":literals,
            "string_reference_candidates":dict(refs),"bind_aliases":aliases,"step_hash_candidates":occurrences,
            "callback_verified":False,"runtime_verified":False,
            "limits":"Hash collisions and record shape alone do not bind callbacks. Linear windows may cross functions; address stores and vtable slots are candidates. Step hashes are not enum values; string helper is capped and not full CFG dataflow."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"evidence.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    summary={"control_verified":True,"build_id":report["build_id"],
             "factory_counts":{n:sum(any(x["full_name"]==n for x in f["names"]) for f in factories) for n in NAMES},
             "constructors":len(constructors),"vtable_store_candidates":sum(len(x["vtable_store_candidates"]) for x in constructors),
             "callback_verified":False,"runtime_verified":False}
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path)
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    elif a.out is None:p.error("--out required")
    else:run(a.root.resolve(),a.out.resolve())
