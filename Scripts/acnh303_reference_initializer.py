#!/usr/bin/env python3
"""META-099/101: verify bounded initializer constants and weighted selection predicate."""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_REG,CS_OP_IMM,CS_OP_MEM
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import adrp_target,adr_target
from acnh303_reference_instance_evidence import project_id
BASE=0x100000
GLOBALS={0x532a758:0,0x532a75c:12,0x532a760:13,0x532a764:14}

def inspect_init(cs,raw):
    start,end=0x1b17934,0x1b17958
    seq=list(cs.disasm(raw(start-BASE,end-start),start))
    regs={};stores={};trace=[]
    def reg(o):
        name=cs.reg_name(o.reg)
        return "x"+name[1:] if name.startswith("w") and name!="wzr" else name
    def val(o):
        if o.type==CS_OP_IMM:return o.imm<<o.shift.value
        if o.type==CS_OP_REG:
            r=reg(o)
            return 0 if r in ("wzr","xzr") else regs.get(r)
        return None
    for i in seq:
        o=i.operands;m=i.mnemonic
        trace.append(dict(va=hex(i.address),instruction=m+" "+i.op_str,raw_hex=i.bytes.hex()))
        if m in ("adr","adrp") and len(o)==2:
            w=int.from_bytes(i.bytes,"little")
            regs[reg(o[0])]=(adrp_target(w,i.address) if m=="adrp" else adr_target(w,i.address))
        elif m in ("mov","movz") and len(o)==2 and o[0].type==CS_OP_REG:
            regs[reg(o[0])]=val(o[1])
        elif m=="add" and len(o)==3:
            a,b=val(o[1]),val(o[2])
            regs[reg(o[0])]=None if a is None or b is None else a+b
        elif m=="stp" and len(o)==3 and o[2].type==CS_OP_MEM and not o[2].mem.index and not i.writeback:
            addr=regs.get(reg(type("O",(),{"reg":o[2].mem.base})()))
            if addr is not None:
                addr+=o[2].mem.disp
                width=4 if cs.reg_name(o[0].reg).startswith("w") else 8
                for k,v in enumerate(o[:2]):
                    a=addr+k*width
                    if a in GLOBALS:
                        assert width==4
                        stores[a]=dict(value=val(v),store_va=hex(i.address),register=cs.reg_name(v.reg))
        else:
            # Avoid assuming other instructions preserve tracked registers.
            for r in i.regs_access()[1]:
                name=cs.reg_name(r)
                regs.pop("x"+name[1:] if name.startswith("w") else name,None)
    assert {a:r["value"] for a,r in stores.items()}==GLOBALS,trace
    return trace,stores

def f32(v):
    try:return struct.unpack("<f",struct.pack("<f",v))[0]
    except OverflowError:return math.copysign(math.inf,v)

def native_random_fraction(word):
    if not 0<=word<=0xffffffff:raise ValueError("expected uint32")
    return struct.unpack("<f",struct.pack("<I",(word>>9)|0x3f800000))[0]-1.0

def select_scoped(weights,words):
    """Conditional reconstruction of 021E2300 selection loop, not candidate generator.
    Initial result None. Invalid scores rejected instead of guessing native edge behavior.
    """
    if len(weights)!=len(words):raise ValueError("one random word per eligible candidate")
    total=0.;selected=None
    for index,(weight,word) in enumerate(zip(weights,words)):
        weight=f32(weight)
        if not math.isfinite(weight) or weight<0:raise ValueError("unsupported score")
        total=f32(total+weight)
        if not math.isfinite(total):raise ValueError("unsupported total")
        if f32(total*native_random_fraction(word))<weight:
            selected=index
    return selected,total

def tests():
    assert native_random_fraction(0)==0
    assert native_random_fraction(0xffffffff)==1-2**-23
    assert select_scoped([0,0],[0,0])==(None,0)
    assert select_scoped([1,2],[0,0])==(1,3)
    assert select_scoped([1,2],[0,0xffffffff])==(0,3)
    assert select_scoped([1,0],[0,0])==(0,1)
    assert select_scoped([],[])==(None,0)

def build(root,out):
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,tags,rel=decode(root)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    trace,stores=inspect_init(cs,raw)
    croot=root/"derived/3.0.3/ghidra12.2/c"
    anchors={
      "6d/01b16d90.c":("DAT_0532a75c = 0xc;","DAT_0532a760 = 0xd;","DAT_0532a764 = 0xe;"),
      "36/01b03610.c":("DAT_0532a75c == param_1","DAT_0532a760 == param_1","DAT_0532a764 != param_1"),
      "23/021e2300.c":("fVar15 = fVar15 + fVar14;","uVar6 >> 9 | 0x3f800000","< fVar14","FUN_021df720(&local_860,param_2","uVar4 != 15000","param_2 + 0x1c","param_2 + 0x20")
    }
    sources={}
    for p,t in anchors.items():
        b=(croot/p).read_bytes()
        assert all(x.encode() in b for x in t),p
        sources[p]=hashlib.sha256(b).hexdigest()
    table17=list(struct.unpack("<17I",raw(0x04177938-BASE,68)))
    table4=list(struct.unpack("<4I",raw(0x04101d00-BASE,16)))
    values=tuple(stores[a]["value"] for a in (0x532a75c,0x532a760,0x532a764))
    projection=[dict(subtype=s,projected_id=project_id(struct.pack("<HBBI",1,0,4*s+3,0),table17,table4,values)) for s in range(16)]
    assert [projection[s]["projected_id"] for s in (10,11,12,13,14,15)]==[0x306,0x3a19,14042,14043,14044,13793]
    # Recover relocation entries pointing at the initializer, including any
    # init-array slots. Do not infer constructor execution or order.
    init_refs=[dict(slot=hex(a+BASE),type=r["type"],symbol=r["symbol"]) for a,r in rel.items()
               if r["symbol"]==0 and r["addend"]==0x1b16d90-BASE]
    init_array=tags.get(25,[]);init_size=tags.get(27,[])
    report=dict(schema="acnh-reference-initializer-v1",initializer_va="0x1b16d90",instructions=trace,
                stores={hex(k):v for k,v in stores.items()},mode3_projection=projection,
                initializer_relocation_refs=init_refs,dt_init_array=init_array,dt_init_arraysz=init_size,
                selection_model="conditional weighted reservoir; decompiled evidence",
                source_sha256={**sources,"ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest()},
                initialization_constants_verified=True,later_writes_excluded=False,
                exponent_reaching_definition_verified=False,runtime_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    (out/"reference_initializer.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("REFERENCE_INITIALIZER",json.dumps(report,ensure_ascii=False))

if __name__=="__main__":
    tests()
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();build(a.root,a.out)
