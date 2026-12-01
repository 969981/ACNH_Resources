#!/usr/bin/env python3
"""META-088/099 bounded control-flow and subtype global reference evidence.
No indirect-branch, pointer-escape, or interprocedural completeness claim.
"""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from bisect import bisect_right
from collections import deque
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_IMM,CS_OP_MEM,CS_OP_REG
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import adrp_target,adr_target,bl_target
BASE=0x100000
CALLERS={
  0x021e0730:(0x21e0d24,0x74,(0x21e18c0,0x21e1e98,0x21e22c4)),
  0x021e2fb0:(0x21e37b0,0x34,(0x21e4394,0x21e47a4,0x21e4aa4)),
  0x021e4ac0:(0x21e5294,0x34,(0x21e5e54,0x21e6238,0x21e6518)),
}
GLOBALS={0x0532a75c,0x0532a760,0x0532a764}

def reachable(graph,entry,blocked=None):
    seen=set()
    todo=deque([entry])
    while todo:
        a=todo.popleft()
        if a in seen or a==blocked or a not in graph:
            continue
        seen.add(a)
        todo.extend(graph[a])
    return seen

def inspect_caller(cs,raw,entry,end,zero,slot,calls):
    code=raw(entry-BASE,end-entry)
    seq=list(cs.disasm(code,entry))
    assert len(seq)*4==len(code),hex(entry)
    by={i.address:i for i in seq}
    assert by[zero].mnemonic=="str" and by[zero].op_str==f"wzr, [sp, #0x{slot:x}]"
    graph={};unknown=[]
    for i in seq:
        m=i.mnemonic
        dest=[o.imm for o in i.operands if o.type==CS_OP_IMM]
        succ=[i.address+4]
        if m=="b":
            succ=dest[-1:]
        elif m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz"):
            succ+=dest[-1:]
        elif m in ("ret","retaa","retab","br","braa","brab","eret","drps","udf","brk","hlt"):
            succ=[]
            if m.startswith("br") and m!="brk":
                unknown.append(i.address)
        # Calls are modeled as returning to the next instruction. Their side
        # effects (including stores through aliases) are deliberately unmodeled.
        if any(x not in by for x in succ):
            unknown.append(i.address)
        graph[i.address]=[x for x in succ if x in by]
    live=reachable(graph,entry); bypass=reachable(graph,entry,zero)
    def dump(i):
        return dict(va=hex(i.address),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex())
    result=[]
    for call in calls:
        i=by[call]
        assert bl_target(int.from_bytes(i.bytes,"little"),call)==0x021e2300
        # Identify argument formation and every reachable call instruction;
        # no attempt to certify that memory is unchanged after the zero store.
        context=[dump(x) for x in seq if call-32<=x.address<=call]
        result.append(dict(call_va=hex(call),zero_store_va=hex(zero),stack_offset=slot,
                           reachable=call in live,
                           zero_dominates_in_direct_graph=call in live and call not in bypass,
                           reachable_unmodeled_exits=[hex(x) for x in sorted(set(unknown)&live)],
                           argument_window=context,interprocedural_verified=False))
    return dict(caller=hex(entry),end=hex(end),instructions=len(seq),
                reachable_instructions=len(live),calls=result)

def scan_globals(cs,mapped,starts):
    start,code=mapped[0]
    refs=[];seen=set()
    pages={g&~0xfff for g in GLOBALS}
    for (w,),off in zip(struct.iter_unpack("<I",code[:len(code)//4*4]),range(0,len(code)//4*4,4)):
        pc=BASE+start+off
        page=adrp_target(w,pc)
        direct=adr_target(w,pc)
        if page not in pages and direct not in GLOBALS:
            continue
        seq=list(cs.disasm(code[off:off+64],pc))
        if not seq or not seq[0].operands or seq[0].operands[0].type!=CS_OP_REG:
            continue
        regs={seq[0].operands[0].reg:page if page is not None else direct}
        for i in seq[1:]:
            if i.mnemonic.startswith(("b","cb","tb","ret")):
                break
            ops=i.operands
            if not ops:
                continue
            hits=[]
            for o in ops:
                if o.type==CS_OP_MEM and o.mem.base in regs and not o.mem.index:
                    a=regs[o.mem.base]+o.mem.disp
                    # Paired W stores/loads may access two adjacent globals.
                    width=4 if ops[0].type==CS_OP_REG and i.reg_name(ops[0].reg).startswith("w") else 8
                    addresses=[a,a+width] if i.mnemonic.startswith(("stp","ldp")) else [a]
                    hits.extend(x for x in addresses if x in GLOBALS)
            for a in hits:
                key=(i.address,a)
                if key in seen:continue
                seen.add(key)
                j=bisect_right(starts,i.address)-1
                refs.append(dict(global_va=hex(a),adrp_or_adr_va=hex(pc),access_va=hex(i.address),
                                 instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex(),
                                 access_kind="store_candidate" if i.mnemonic.startswith("st") else "load_candidate" if i.mnemonic.startswith("ld") else "other_candidate",
                                 nearest_preceding_function=hex(starts[j]) if j>=0 else None))
            formed=None
            if i.mnemonic=="add" and len(ops)==3 and ops[0].type==CS_OP_REG and ops[1].type==CS_OP_REG and ops[1].reg in regs and ops[2].type==CS_OP_IMM:
                formed=(ops[0].reg,regs[ops[1].reg]+(ops[2].imm<<ops[2].shift.value))
            if i.mnemonic=="mov" and len(ops)==2 and ops[0].type==CS_OP_REG and ops[1].type==CS_OP_REG and ops[1].reg in regs:
                formed=(ops[0].reg,regs[ops[1].reg])
            try:
                _,writes=i.regs_access()
            except Exception:
                break
            for reg in writes:
                name=i.reg_name(reg)
                for key in list(regs):
                    old=i.reg_name(key)
                    if key==reg or (name[0:1] in ("w","x") and old[0:1] in ("w","x") and name[1:]==old[1:]):
                        regs.pop(key,None)
            if formed:regs[formed[0]]=formed[1]
            if not regs:break
    return sorted(refs,key=lambda r:(r["global_va"],r["access_va"]))

def build(root,out):
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,_=decode(root)
    listing=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c"],cwd=root,text=True)
    starts=sorted({int(x,16) for x in re.findall(r"/([0-9a-f]{8})\.c$",listing,re.M)})
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    callers=[inspect_caller(cs,raw,a,starts[bisect_right(starts,a)],*v) for a,v in CALLERS.items()]
    refs=scan_globals(cs,mapped,starts)
    tables=[list(struct.unpack("<17I",raw(0x04177938-BASE,68))),list(struct.unpack("<4I",raw(0x04101d00-BASE,16)))]
    assert tables==[list(range(7699,7715))+[13793],[0,14042,14043,14044]]
    result=dict(schema="acnh-reference-controlflow-v1",callers=callers,subtype_global_refs=refs,
                id_tables=tables,source_sha256={"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest()},
                exponent_reaching_definition_verified=False,global_initialization_verified=False,runtime_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    (out/"reference_controlflow.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("REFERENCE_CONTROLFLOW",json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    assert reachable({1:[2,3],2:[3],3:[]},1,2)=={1,3}
    assert reachable({1:[2],2:[3],3:[]},1,2)=={1}
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();build(a.root,a.out)
