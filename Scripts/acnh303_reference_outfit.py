#!/usr/bin/env python3
"""Static reference garment provenance and scorer caller stack-slot evidence."""
import argparse,hashlib,json,re,sqlite3,struct,subprocess,zlib
from collections import Counter
from bisect import bisect_right
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_REG,CS_OP_IMM,CS_OP_MEM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from acnh303_round11_elf_xref import bl_target
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
CALLERS={"021e0730":"07","021e2fb0":"2f","021e4ac0":"4a"}
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def rank(blob,off,t):
    return next((k for k,p in enumerate((305,284,291,298)) if int.from_bytes(blob[off+p:off+p+7],"little")>>t&1),4)
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    paths={f"{d}/{a}.c":("-0x78f0e1d7","FUN_0277d4ac","local_ec = 0;","FUN_021e2300(") for a,d in CALLERS.items()}
    paths.update({"d4/0277d4ac.c":("FUN_0277d6c4","FUN_0277f248","& 0x80"),"d7/0277d7b4.c":("FUN_0277d6c4(param_2)","FUN_0277d6c4(param_1)","FUN_01b032d0"),"d6/0277d6c4.c":("ushort *param_1","return (uint)uVar2"),"f7/021df720.c":("param_2 + 7","iVar5 == 1","FUN_007b0ea4(&local_d0,&local_c0)"),"23/021e2300.c":("FUN_021df720(&local_860,param_2","param_2 + 0x1c"),"c0/00a8c014.c":("-0x15180","FUN_00a8ae20"),"ae/00a8ae20.c":("0x287db05d","-0x2a96d401","param_1 + 0x65204")})
    hashes={}
    for p,t in paths.items():
        b=(croot/p).read_bytes();assert all(x.encode() in b for x in t),p;hashes[p]=hashlib.sha256(b).hexdigest()
    assert crc("Tops u16")==0x870f1e29
    nm,npcs,nb=load(rom,rom,"NmlNpcParam");im,items,ib=load(rom,rom,"ItemParam")
    assert any(c["crc32"]=="870F1E29" and c["offset"]==66 and c["width_hint"]==2 for c in nm["columns"])
    byid={int(r["hash_54706054"]):r for r in items};assert len(byid)==11178 and len(npcs)==417
    _,tags,tb=load(rom,rom,"AITag")
    assert len(tags)==51
    minor={int(r["_row_index"]):r["hash_87BF00E8"] for r in tags if int(r["hash_A8EACF70"])==crc("MinorSeries")}
    assert minor=={4:"China",10:"Japanese"}
    profiles=[];links=[]
    for r in npcs:
        ident=int(r["hash_870F1E29"]);item=byid.get(ident)
        profiles.append(dict(source_index=int(r["_row_index"]),res_name=r["hash_48EF0398"],tops_id=ident,item_join_status="exact_item_id" if item else "missing",item_source_index=int(item["_row_index"]) if item else None,item_kind_crc32=f'{int(item["hash_5270EB75"]):08X}' if item else None,npc_source_sha256=r["_row_sha256"],item_source_sha256=item["_row_sha256"] if item else None,normalized_word0=None,normalized_word1=None,runtime_verified=0))
        for bit,label in sorted(minor.items()):
            k=rank(ib,int(item["_row_offset_raw"]),bit) if item else None
            links.append(dict(source_index=int(r["_row_index"]),tops_id=ident,tag_bit=bit,tag_label=label,rank_index=k,reference_hit_candidate=None if k is None else int(k!=4)))
    assert len({r["tops_id"] for r in profiles})==301
    _,cal,cb=load(rom,rom,"SeasonCalendar");assert len(cal)==53
    calendar=[dict(source_index=int(r["_row_index"]),month_end_raw=int(r["hash_287DB05D"]),day_end_raw=int(r["hash_D5692BFF"]),raw_fields_json=compact(r),source_row_sha256=r["_row_sha256"]) for r in cal]
    # Original lookup order, not sorted or deduplicated: trailing Jan 1
    # records are retained. This is not a proof of runtime row activation.
    assert all(1<=r["month_end_raw"]<=12 and 1<=r["day_end_raw"]<=31 for r in calendar)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    paths_out=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c"],cwd=root,text=True)
    starts=sorted({int(m,16) for m in re.findall(r"/([0-9a-f]{8})\.c$",paths_out,re.M)})
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    callrows=[];stores=[]
    def insrow(i):return dict(va=hex(i.address),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex())
    for name in CALLERS:
        va=int(name,16);end=starts[bisect_right(starts,va)];assert end-va<0x10000
        blob=raw(va-BASE,end-va)
        seq=list(cs.disasm(blob,va))
        calls=[i for i in seq if i.mnemonic=="bl" and bl_target(struct.unpack("<I",i.bytes)[0],i.address)==0x021e2300]
        assert len(calls)==3,(name,len(calls),hex(end))
        for call in calls:
            pos=seq.index(call);base=None;setup=None
            for i in reversed(seq[max(0,pos-24):pos]):
                ops=i.operands
                if not ops or ops[0].type!=CS_OP_REG or i.reg_name(ops[0].reg)!="x1":continue
                if i.mnemonic=="add" and len(ops)==3 and ops[1].type==CS_OP_REG and ops[2].type==CS_OP_IMM and i.reg_name(ops[1].reg) in ("sp","x29"):
                    base=(i.reg_name(ops[1].reg),ops[2].imm);setup=i
                elif i.mnemonic=="mov" and len(ops)==2 and ops[1].type==CS_OP_REG and i.reg_name(ops[1].reg) in ("sp","x29"):
                    base=(i.reg_name(ops[1].reg),0);setup=i
                break
            # Nearby linear stack-slot stores are candidates only. No CFG
            # reaching-definition assertion, no assumption about SP changes.
            if base:
                off=base[1]+0x14
                for i in seq[:pos]:
                    if not i.mnemonic.startswith(("str","stur","stp")):continue
                    for o in i.operands:
                        if o.type!=CS_OP_MEM or i.reg_name(o.mem.base)!=base[0] or o.mem.index:continue
                        first=i.reg_name(i.operands[0].reg) if i.operands[0].type==CS_OP_REG else ""
                        width=16 if first.startswith("q") else 8 if first.startswith(("x","d")) else 4
                        if i.mnemonic.startswith("stp"):width*=2
                        if o.mem.disp<=off<o.mem.disp+width:
                            stores.append(dict(caller=name,call_va=hex(call.address),slot_offset=off,**insrow(i),status="linear_stack_overlap_candidate"))
            callrows.append(dict(caller=name,call_va=hex(call.address),target_va="0x021e2300",stack_base=base[0] if base else None,structure_offset=base[1] if base else None,exponent_offset=base[1]+20 if base else None,setup_va=hex(setup.address) if setup else None,window_json=compact([insrow(i) for i in seq[max(0,pos-24):pos+1]]),status="bounded_stack_argument_candidate" if base else "argument_base_unresolved"))
    assert len(callrows)==9
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    tables={}
    with sqlite3.connect(out/"reference_outfit.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("npc_reference_tops",defs(("source_index","村民原版行"),("res_name","原版资源名"),("tops_id","原版Tops u16"),("item_join_status","道具ID关联状态"),("item_source_index","道具原版行"),("item_kind_crc32","原版道具分类CRC"),("npc_source_sha256","村民原始行哈希"),("item_source_sha256","道具原始行哈希"),("normalized_word0","规范化实例字0（待完整恢复）"),("normalized_word1","规范化实例字1（待完整恢复）"),("runtime_verified","实机验证状态")),profiles,["source_index"]),
        ("reference_minor_series",defs(("source_index","村民原版行"),("tops_id","参考上衣ID"),("tag_bit","原版标签位"),("tag_label","原版名称"),("rank_index","参考道具静态标签等级"),("reference_hit_candidate","是否满足静态标签命中条件")),links,["source_index","tag_bit"]),
        ("season_calendar_raw",defs(("source_index","原版日历行序"),("month_end_raw","原版截止月份"),("day_end_raw","原版截止日期"),("raw_fields_json","原版全部字段"),("source_row_sha256","原版行SHA-256")),calendar,["source_index"]),
        ("scorer_caller_sites",defs(("caller","原版调用者"),("call_va","原版BL地址"),("target_va","原版目标地址"),("stack_base","参数栈基址候选"),("structure_offset","参数结构偏移候选"),("exponent_offset","指数槽偏移候选"),("setup_va","参数形成指令"),("window_json","原版指令窗口"),("status","证据状态")),callrows,["call_va"]),
        ("scorer_exponent_store_candidates",defs(("caller","原版调用者"),("call_va","原版调用地址"),("slot_offset","指数槽栈偏移"),("va","原版写入候选地址"),("instruction","原版指令"),("raw_hex","原版机器码"),("status","证据状态")),stores,["call_va","va"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);tables[n]={"rows":v["rows"],"columns":v["columns"]}
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    report=dict(schema="acnh-reference-outfit-v1",tables=tables,reference_unique_ids=len({r["tops_id"] for r in profiles}),item_join_counts=dict(Counter(r["item_join_status"] for r in profiles)),minor_reference_hits=dict(Counter(r["tag_label"] for r in links if r["reference_hit_candidate"]==1)),source_sha256={**hashes,"NmlNpcParam":hashlib.sha256(nb).hexdigest(),"ItemParam":hashlib.sha256(ib).hexdigest(),"AITag":hashlib.sha256(tb).hexdigest(),"SeasonCalendar":hashlib.sha256(cb).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest()},runtime_verified=False,exponent_reaching_definition_verified=False,artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("REFERENCE_OUTFIT_REPORT",compact(report))
    print("SCORER_CALL_SITES",compact([{k:v for k,v in r.items() if k!="window_json"} for r in callrows]))
    print("EXPONENT_STORE_CANDIDATES",compact(stores))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
