#!/usr/bin/env python3
"""META-102/103: relocation-backed callback inventory and scoped wrapper RNG."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from bisect import bisect_right
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_MEM,CS_OP_IMM
from acnh303_r100_nso_decode import decode
from acnh303_reference_initializer import native_random_fraction
BASE=0x100000
SLOTS={0x04a77090:"category_12_filter",0x04a77068:"category_10_filter",
       0x04a77018:"category_9_first_filter",0x04a77040:"category_9_second_filter",
       0x049ff448:"category_bitmap_builder"}
MASK=0xffffffff

def rng_step(state):
    if len(state)!=4 or any(not 0<=x<=MASK for x in state):
        raise ValueError("expected four uint32 state words")
    a,b,c,d=state
    t=(a^(a<<11))&MASK
    return b,c,d,(t^(t>>8)^d^(d>>13))&MASK

def seed_state(tick):
    n=tick&MASK;state=[]
    for i in range(1,5):
        n=((n^(n>>30))*0x6c078965+i)&MASK
        state.append(n)
    return tuple(state)

def tests():
    assert rng_step((1,2,3,4))==(2,3,4,2061)
    assert seed_state(0)==(1,1812433255,1900727105,1208447044)
    assert rng_step(seed_state(0))[-1]==1208301686
    assert rng_step(seed_state(1))[-1]==1405320848
    assert rng_step(seed_state(0xffffffff))[-1]==3257878638
    assert rng_step(seed_state(0x12345678))[-1]==1270766920
    assert native_random_fraction(0xffffffff)==1-2**-23

def build(root,out):
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,tags,rel=decode(root)
    start,code=mapped[0]
    text_lo,text_hi=start+BASE,start+BASE+len(code)
    listing=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c"],cwd=root,text=True)
    files={int(m.group(1),16):line for line in listing.splitlines() if (m:=re.search(r"/([0-9a-f]{8})\.c$",line))}
    starts=sorted(files)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def entry(slot):
        off=slot-BASE
        r=rel.get(off)
        q=struct.unpack("<Q",raw(off,8))[0]
        target=None
        if r is not None and r["symbol"]==0 and r["type"] in ("RELR",1027):
            addend=r["addend"]
            if addend is not None and text_lo<=addend+BASE<text_hi:
                target=addend+BASE
        return dict(slot=hex(slot),raw_pointer=hex(q),relocation=r,
                    target=hex(target) if target is not None else None)
    callbacks=[];bodies={}
    for slot,role in SLOTS.items():
        row=entry(slot)
        row["role"]=role
        if row["target"] is not None:
            target=int(row["target"],16)
            k=bisect_right(starts,target)
            end=starts[k] if k<len(starts) else text_hi
            exact=target in files
            stop=min(end,target+0x3000,text_hi)
            seq=list(cs.disasm(raw(target-BASE,stop-target),target))
            def ins(i):
                return dict(va=hex(i.address),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex())
            calls=[];stores=[];indirect=[];branches=[]
            for i in seq:
                m=i.mnemonic
                if m=="bl" and i.operands and i.operands[0].type==CS_OP_IMM:
                    d=i.operands[0].imm
                    calls.append({**ins(i),"target":hex(d),"decompiled_path":files.get(d)})
                if m.startswith(("st","cas","swp","ldadd","ldclr","ldeor","ldset")):
                    stores.append(ins(i))
                if m in ("br","blr","braa","brab","blraa","blrab"):
                    indirect.append(ins(i))
                if m=="b" and i.operands and i.operands[0].type==CS_OP_IMM:
                    d=i.operands[0].imm
                    if not target<=d<stop:
                        branches.append({**ins(i),"target":hex(d),"decompiled_path":files.get(d)})
            bodies[row["target"]]=dict(start=hex(target),end=hex(stop),exact_decompiled_start=exact,
                                      decoded_bytes=len(seq)*4,complete_linear_window=(len(seq)*4==stop-target and stop==end and exact),
                                      instructions=[ins(i) for i in seq],direct_calls=calls,
                                      store_candidates=stores,indirect_transfers=indirect,external_branches=branches)
            row.update(decompiled_path=files.get(target),instructions=len(seq),
                       direct_calls=len(calls),store_candidates=len(stores),
                       indirect_transfers=len(indirect),external_branches=branches[:8],
                       head=[ins(i) for i in seq[:12]])
        callbacks.append(row)
    # Verify constructor relocation belongs to the actual init array.
    init_base=tags[25][0];init_len=tags[27][0]
    slot=0x482f090-BASE
    assert init_base<=slot<init_base+init_len and (slot-init_base)%8==0
    assert rel[slot]["addend"]==0x1b16d90-BASE
    init=dict(array_start=hex(init_base+BASE),array_bytes=init_len,slot=hex(slot+BASE),
              index=(slot-init_base)//8,entry_count=init_len//8,initializer="0x1b16d90")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    wrapper=(croot/"23/021e2300.c").read_bytes()
    scorer=(croot/"f7/021df720.c").read_bytes()
    assert all(f"PTR_FUN_{slot:08x}".encode() in wrapper for slot in SLOTS)
    for s in (b"lStack_838 = param_2",b"DAT_05594b4c",b"DAT_05582b70",b"DAT_05582b74",
              b"DAT_05582b78",b"DAT_05582b7c",b"uVar6 >> 8 ^ DAT_05582b7c >> 0x13",
              b"0x6c078965",b"uVar6 >> 9 | 0x3f800000"):
        assert s in wrapper,s
    early_zero=scorer.count(b"return 0.0;")
    assert early_zero==8 and b"powf(" in scorer
    report=dict(schema="acnh-reference-callbacks-v1",callbacks=callbacks,init_array=init,
                wrapper_rng=dict(state_addresses=["05582B70","05582B74","05582B78","05582B7C"],state_gate="05594B4C",scope="021E2300 only"),
                scorer_early_zero_returns=early_zero,
                source_sha256={"ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest(),
                               "021e2300.c":hashlib.sha256(wrapper).hexdigest(),"021df720.c":hashlib.sha256(scorer).hexdigest()},
                callback_mutation_excluded=False,exponent_reaching_definition_verified=False,runtime_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    (out/"reference_callbacks.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    (out/"callback_bodies.json").write_text(json.dumps(bodies,ensure_ascii=False,indent=2)+"\n")
    print("REFERENCE_CALLBACKS",json.dumps(report,ensure_ascii=False))
    assert all(x["target"] is not None for x in callbacks),"unresolved original callback slot"

if __name__=="__main__":
    tests()
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();build(a.root,a.out)
