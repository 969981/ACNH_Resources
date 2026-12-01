#!/usr/bin/env python3
"""V3.1 tool resource index and native halfword update candidates; not a durability codec."""
import argparse,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_MEM,ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode("utf8")
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"flower_instance_v30.sqlite3")
    assert prev["schema"]=="acnh-flower-instance-v1.0"
    assert sha(src.read_bytes())==prev["database_sha256"]=="b33daa68502473f3876d8683da405167bb894edea5922d950ab79f4100b92a6b"
    k,kc,kr,_=table(root,"ItemKind");a,ac,ar,_=table(root,"ItemAct");ip,ic,ir,_=table(root,"ItemParam")
    assert blob(k)=="0541661b1409455962c73c9cc7e2ea4f13d709fd" and blob(a)=="bc59ebec02ddaaa5f2bdefbb9d5b8df19f366d85"
    assert sha(ip)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    names={"Axe":14,"Net":15,"FishingRod":16,"Shovel":17,"Slingshot":18,"Watering":19}
    kinds={}
    for j,r in enumerate(kr):
        name=s(r,kc,"87BF00E8")
        if name in names:
            assert u(r,kc,"54706054")==names[name]
            kinds[zlib.crc32(name.encode())&0xffffffff]=(name,j,names[name])
    assert len(kinds)==6
    acts={zlib.crc32(s(r,ac,"87BF00E8").encode())&0xffffffff:s(r,ac,"87BF00E8") for r in ar}
    tools=[]
    for j,r in enumerate(ir):
        h=u(r,ic,"5270EB75")
        if h not in kinds:continue
        name,idx,kid=kinds[h];act=u(r,ic,"F1246E5F")
        tools.append((u(r,ic,"54706054"),name,kid,idx,s(r,ic,"B8CC232C"),s(r,ic,"48EF0398"),act,acts.get(act),j,sha(r)))
    assert len({r[0] for r in tools})==len(tools) and {r[1] for r in tools}==set(names)
    # Do not assume item kind row index equals unique ID, or assign use limits by name.
    dest=out/"item_instance_v31.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE tool_resource(item_id INTEGER PRIMARY KEY,kind TEXT,kind_unique_id INTEGER,kind_row_index INTEGER,item_name TEXT,resource_name TEXT,action_hash INTEGER,action_name TEXT,source_row INTEGER,source_row_sha256 TEXT);")
        db.executemany("INSERT INTO tool_resource VALUES(?,?,?,?,?,?,?,?,?,?)",tools)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def window(p,back=0,forward=96):
        lo=max(start,p-back);hi=min(end,p+forward)
        return list(cs.disasm(code[lo-start:hi-start],lo))
    def serial(xs):return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in xs]
    def reg(r):return cs.reg_name(r).replace("w","x",1)
    def writes(i):
        try:return {reg(r) for r in i.regs_access()[1]}
        except Exception:return {"unknown"}
    def regs(i):return [reg(o.reg) for o in i.operands if o.type==ARM64_OP_REG]
    def imms(i):return [o.imm for o in i.operands if o.type==ARM64_OP_IMM]
    # Full native text, unsigned immediate LDRH offsets +6 / +14. A bounded
    # straight-line def-use scan tracks copies/arithmetic and stores through unchanged base.
    counts=Counter();hits=[];tool_getter_calls=[];action_calls=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t==0x01AE4D10-BASE:tool_getter_calls.append(va(p))
        if t==0x022C22F4-BASE:action_calls.append(va(p))
        if w&0xffc00000!=0x79400000:continue
        off=((w>>10)&4095)*2
        if off not in (6,14):continue
        counts[str(off)]+=1
        rn=(w>>5)&31;rt=w&31
        if rn==31 or rt==31 or rn==rt:continue
        base_reg=f"x{rn}";tracked={f"x{rt}":False};ops=[];comparisons=[]
        for i in window(p+4,0,96):
            if i.mnemonic.startswith(("b","cb","tb","ret")):break
            rr=regs(i);wr=writes(i)
            if base_reg in wr or "unknown" in wr:break
            if i.mnemonic=="cmp" and any(x in tracked for x in rr):comparisons.append(va(i.address))
            if i.mnemonic=="strh" and rr and tracked.get(rr[0],False) and any(o.type==ARM64_OP_MEM and reg(o.mem.base)==base_reg and o.mem.disp==off for o in i.operands):
                hits.append({"load":va(p),"store":va(i.address),"offset":off,"base":base_reg,"arithmetic":ops[:],"comparisons":comparisons[:],"context":serial(window(p,32,i.address-p+40)),"base_identity_verified":False});break
            new=None
            if i.mnemonic=="mov" and len(rr)>=2 and rr[1] in tracked:new=(rr[0],tracked[rr[1]])
            elif i.mnemonic in ("add","sub") and len(rr)>=2 and rr[1] in tracked and imms(i)==[1]:
                new=(rr[0],True);ops.append({"site":va(i.address),"instruction":i.mnemonic+" "+i.op_str})
            elif i.mnemonic in ("uxth","sxth") and len(rr)>=2 and rr[1] in tracked:new=(rr[0],tracked[rr[1]])
            for x in wr:tracked.pop(x,None)
            if new:tracked[new[0]]=new[1]
            if not tracked:break
    assert len(action_calls)==26
    # Retain immediate action footprints separately from tool durability; no inference
    # from proximity. Output bounded contexts for original conditional tool param getter.
    getter_contexts=[{"site":p,"context":serial(window(int(p,16)-BASE,48,96))} for p in tool_getter_calls]
    print("TOOL_CATALOG",json.dumps([{"item_id":r[0],"kind":r[1],"name":r[4],"resource":r[5],"action":r[7]} for r in tools],ensure_ascii=False))
    print("TOOL_HALFWORD_CANDIDATES",json.dumps([{k:v for k,v in h.items() if k!="context"} for h in hits][:200]))
    print("TOOL_GETTER_CALLS",json.dumps(getter_contexts[:60]))
    dump(out/"tool_v31_native_evidence.json",{"code_sha256":sha(code),"halfword_load_counts":dict(counts),"increment_decrement_store_candidates":hits,"conditional_tool_parameter_getter_calls":getter_contexts,"flower_action_calls":action_calls,"tool_durability_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.1","tool_kind_count":len(kinds),"tool_kind_counts":dict(Counter(r[1] for r in tools)),"tool_item_count":len(tools),"item_action_resolved_count":sum(r[7] is not None for r in tools),"halfword_load_counts":dict(counts),"arithmetic_store_candidates":len(hits),"tool_getter_direct_calls":len(tool_getter_calls),"flower_action_direct_calls":len(action_calls),"database_sha256":sha(dest.read_bytes()),"tool_use_count_offset_verified":False,"tool_max_uses_verified":False,"tool_break_path_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
