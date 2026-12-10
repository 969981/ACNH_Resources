#!/usr/bin/env python3
"""Read-only audit of scene classification and scripted player movement."""
import argparse,json,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_raw_types import require
from acnh303_eventflow_native_focus import walk
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_eventflow_layout_ir import digest

SLIDE=0x100000
BITS={4:3,5:7,14:17,16:14,17:23,18:25,21:21,32:31,35:32}
HASHES={6:0x1693a871,22:0xde45e2c6,23:0xe820ff3d,24:0x85a821af,25:0x868a4718,26:0xc1f6dfce,27:0x97565ce7,28:0x91045f65,31:0x11889761,33:0xdb5d97b8,38:0x3ee08254}
# Names from the original C registry export 02387054.c, previously
# archived in PlayerBehaviorStates.json, not a new runtime binding.
BEHAVIOR={15:"cDemoTalk",16:"cDemoSitSpeak",17:"cDemoBedSpeak",18:"cDemoSwimSpeak",19:"cDemoDiveSpeak"}

def scene_case(index,category,table):
    require(type(index)==int and -32768<=index<=32767,"signed stage index")
    require(type(category)==int and 0<=category<35 and len(table)==256,"classification bounds")
    if index==-1:return 1
    slot=index if 0<=index<256 else 0
    require(type(table[slot])==int and 0<=table[slot]<2**64,"classification row")
    return int(not (table[slot] & (1<<category)))

def demo_completion(valid,record_type,expected_type,behavior):
    return bool(valid and record_type==expected_type and 15<=behavior<=19)

def run(root,stage_path,control_path,out):
    out.mkdir(parents=True,exist_ok=False)
    st=json.loads((stage_path/"summary.json").read_text("utf-8"))
    co=json.loads((control_path/"summary.json").read_text("utf-8"))
    require(st["schema"]=="acnh303-eventflow-stage-fader-v1" and st["counts"]=={"stage_names":40,"stage_calls":287,"distinct_branch_targets":40,"branches_without_local_gaps":40},"V4.3 baseline")
    require(co["schema"]=="acnh303-eventflow-control-context-v1" and co["counts"]=={"interfaces":9,"calls":364,"candidate_slots":88,"unique_targets":70},"V4.2 baseline")
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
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
    def verified(f):
        result={}
        for i in f["instructions"]:
            b=readcode(i["rva"],4);require(b is not None and b.hex()==i["bytes"],"source instruction drift "+hex(i["rva"]))
            result[i["ghidra_va"]]=i["op"].strip()
        return result
    def check(ins,expected):
        require(all(ins.get(a)==v for a,v in expected.items()),"instruction anchor mismatch")
    rows=[]
    for x in st["stages"]:
        i=x["index"];va=x["target_ghidra_va"];ins=verified(x["cfg"])
        row={"index":i,"name":x["name"],"calls":x["calls"],"target_ghidra_va":va,"mode":"other_or_composite"}
        if i in BITS:
            check(ins,{va:"adrp x8, #0x4ab6000",va+4:"ldr x8, [x8, #0x298]",va+8:"ldrsh x8, [x8]",va+12:"cmn x8, #1",va+16:"b.eq #0xefe3a8",va+20:"mov w9, #"+(str(BITS[i]) if BITS[i]<10 else hex(BITS[i])),
                 0xffdc74:"cmp w9, #0x23",0xffdc80:"cmp w8, #0x100",0xffdc84:"ldr x9, [x9, #0x9f8]",0xffdc88:"add x10, x9, w8, uxtw #3",0xffdc8c:"csel x8, x10, x9, lo",0xffdc94:"asr w10, w9, #5",0xffdc98:"ldr w8, [x8, w10, sxtw #2]",0xffdc9c:"lsr w8, w8, w9",0xffdca0:"tbnz w8, #0, #0xefe3b0"})
            row.update(mode="classification_bit",bit=BITS[i])
        elif i in HASHES:
            h=HASHES[i]
            check(ins,{va:"adrp x8, #0x4ac3000",va+4:"mov w9, #"+hex(h&65535),va+8:"movk w9, #"+hex(h>>16)+", lsl #16",0xffdd8c:"ldr x8, [x8, #0xa80]",0xffdd90:"ldr w8, [x8, #0x38]",0xffdd94:"cmp w8, w9",0xffdd98:"b.eq #0xefe3b0"})
            row.update(mode="scene_symbol_u32",symbol=f"{h:08X}")
        rows.append(row)
    # Resolve GOT relocation targets, not runtime pointer contents.
    refs={}
    for role,a in (("stage_index",0x4ab6298),("classification",0x4ac39f8),("scene_symbol_object",0x4ac3a80)):
        p=ptr(a);require(p is not None and matched(a,8) is not None,"GOT relocation "+role)
        refs[role]={"slot_rva":a,"target_rva":p}
    # A file-backed immutable table may be recoverable. Do not treat zero
    # initialized or runtime storage as proven live scene classifications.
    t=matched(refs["classification"]["target_rva"],2048)
    table=None
    if t is not None:
        vals=struct.unpack("<256Q",t)
        table={"sha256":digest(t),"nonzero_rows":sum(bool(v) for v in vals),
               "rows":[{"index":i,"raw_u64":f"{v:016X}","observed_category_bits":[b for b in sorted(set(BITS.values())) if v&(1<<b)]} for i,v in enumerate(vals)],
               "runtime_contents_verified":False}
    fs={f["entry_ghidra_va"]:f for f in co["functions"]}
    init=verified(fs[0xc60b68]);poll=verified(fs[0xc60fcc])
    check(init,{0xc60f14:"ldr s5, [x19, #0x108]",0xc60f34:"scvtf s4, s5",0xc60f54:"fmov s2, #5.00000000",0xc60f58:"fmul s1, s1, s4",0xc60f5c:"fmul s0, s0, s4",0xc60f88:"fmul s1, s1, s2",0xc60f8c:"fmul s0, s0, s2",0xc60fac:"stp s1, s2, [sp, #0xc]",0xc60fb0:"str s0, [sp, #0x14]",0xc60fb4:"bl #0x24383c0"})
    check(poll,{0xc6100c:"mov w10, #0xd0",0xc61010:"umaddl x10, w9, w10, x8",0xc61018:"mov w9, #0x68",0xc6101c:"ldr w8, [x8, #0xd68]",0xc61020:"and x8, x8, #1",0xc61024:"umaddl x8, w8, w9, x10",0xc61028:"add x8, x8, #0x6e8",0xc6102c:"ldrb w9, [x8, #0x64]",0xc61060:"ldrh w10, [x8]",0xc61068:"cmp w10, w9",0xc61070:"ldr w8, [x8, #4]",0xc61074:"cmp w8, #0x148",0xc6107c:"sub w8, w8, #0xf",0xc61080:"cmp w8, #4",0xc61088:"mov w8, #1",0xc6108c:"str w8, [x0, #0xb0]"})
    known={f["entry_rva"] for f in co["functions"]}
    helpers={name:walk(va-SLIDE,readcode,cs,known) for name,va in (("request",0x25383c0),("position_record",0x251b3b0),("orientation_record",0x251bdc4))}
    require(len(co["resource_calls"]["EventFlowActionPlayerDemoMove"])==21,"resource count")
    counts={"classification_branches":sum(x["mode"]=="classification_bit" for x in rows),"symbol_branches":sum(x["mode"]=="scene_symbol_u32" for x in rows),"other_or_composite":sum(x["mode"]=="other_or_composite" for x in rows)}
    require(counts=={"classification_branches":9,"symbol_branches":11,"other_or_composite":20},"scene coverage")
    report={"schema":"acnh303-eventflow-scene-move-v1","elf_sha256":digest(elf),"nso_sha256":digest(nso),"counts":counts,"scene_branches":rows,"got":refs,"file_backed_table_candidate":table,
            "player_demo_move":{"calls":21,"parameters":co["parameter_frequencies"]["EventFlowActionPlayerDemoMove"],"completion_behavior_candidates":BEHAVIOR,"helpers":helpers},
            "runtime_verified":False,"production_eligible":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"counts":counts,"got":refs,"file_backed_table":None if table is None else {k:v for k,v in table.items() if k!="rows"},"helper_cfgs":{k:{"instructions":len(v["instructions"]),"gaps":v["gaps"]} for k,v in helpers.items()}},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--stage",type=Path,required=True);p.add_argument("--control",type=Path,required=True);p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-scene-move"));a=p.parse_args();run(a.root,a.stage,a.control,a.out)
