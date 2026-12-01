#!/usr/bin/env python3
"""Verify final scorer ABI, caller-specific exponent, and NPC context enum sources."""
import argparse,hashlib,json,sqlite3,struct,zlib,re
from collections import Counter
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    croot=root/"derived/3.0.3/ghidra12.2/c"
    evidence={
    "32/040032e0.c":("float powf(float __x,float __y)","PTR_powf_04be0128"),
    "b5/0269b5c0.c":("local_e4 = 0;","-0x344162d3","local_e4 = *(undefined4 *)","FUN_026b9500(&local_118,param_1,&local_f8"),
    "95/026b9500.c":("FUN_021df720(piVar1,param_3,local_cc[0],0,0,0)","param_3 + 7"),
    "15/016b158c.c":("local_140 = 0x3f80000000000000","local_138 = 0x3f80000040000000","FUN_021df720(&local_a0,&local_148,0,0,0,1)"),
    "07/021e0730.c":("local_ec = 0;","local_d4 = local_104 < 4;"),
    "2f/021e2fb0.c":("local_ec = 0;",),
    "4a/021e4ac0.c":("local_ec = 0;",),
    "71/020f7150.c":("-0x4157bade","0x4f52f6a","_DAT_053e687c = (ulong)~uVar12","DAT_053e6884 = CONCAT44(1,~uVar10)","DAT_053e688c = CONCAT44(2,~uVar13)","PTR_s_Boy_normal_04a743a8","PTR_DAT_04bb9bf8 + 8","PTR_DAT_04bb6a50 + 8")}
    sources={}
    for p,anchors in evidence.items():
        b=(croot/p).read_bytes();assert all(x.encode() in b for x in anchors),p
        sources[p]=hashlib.sha256(b).hexdigest()
    anchors=["ldp s0, s1, [x19, #8]","fmul s12, s10, s1","ldp s2, s1, [x19, #0x10]","fmadd s0, s9, s0, s12","fmadd s0, s8, s2, s0","bl #0x40032e0"]
    ins=list(Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(raw(0x021e00cc-BASE,24),0x021e00cc))
    assert [i.mnemonic+" "+i.op_str for i in ins]==anchors
    tail=[dict(va=hex(i.address),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex()) for i in ins]
    contexts=[dict(caller="0269B5C0",route="026B9500 -> 021DF720",exponent_source="CBBE9D2D raw f32",exponent_constant=None,status="direct_decompiled_field_path"),
    dict(caller="016B158C",route="021DF720",exponent_source="fixed f32",exponent_constant=1.,status="direct_decompiled_constant")]
    for c in ("021E0730","021E2FB0","021E4AC0"):
        contexts.append(dict(caller=c,route="021E2300 -> 021DF720",exponent_source="decompiler local_ec=0; machine-code assignment not resolved",exponent_constant=None,status="unresolved_caller_slot"))
    rules=[];source_hash={}
    for name,count in (("NpcEquipRule",26),("WherearenNpcEquipRule",10),("WherearenNpcFieldEquipRule",5)):
        _,rows,b=load(rom,rom,name);assert len(rows)==count;source_hash[name]=hashlib.sha256(b).hexdigest()
        for r in rows:
            bits=int(r["hash_CBBE9D2D"])&0xffffffff;e=struct.unpack("<f",struct.pack("<I",bits))[0]
            assert e in (2.,3.,4.)
            rules.append(dict(source_table=name,source_index=int(r["_row_index"]),rule_id=int(r["hash_54706054"]),label=r.get("hash_87BF00E8"),exponent_bits=f"{bits:08X}",exponent=e,applicable_path="0269B5C0",source_row_sha256=r["_row_sha256"]))
    def ptr(va):
        r=rel[va-BASE];assert r["type"] in ("RELR",1027) and r["symbol"]==0
        return r["addend"]+BASE
    def string(va):
        a=va-BASE
        for start,b in mapped[1:]:
            if start<=a<start+len(b):
                p=a-start;k=b.find(b"\0",p,min(len(b),p+256))
                if k>=p:return b[p:k].decode("utf-8")
        raise ValueError("missing string")
    writer=(croot/"71/020f7150.c").read_text()
    regs={}
    for dst,src,v in re.findall(r"(uVar\d+) = crc32b\((0xffffffff|uVar\d+),(0x[0-9a-f]+|\d+),0x4c11db7\);",writer.split("do {",1)[0]):
        regs[dst]=(b"" if src=="0xffffffff" else regs[src])+bytes([int(v,0)])
    gender=[regs[x].decode() for x in ("uVar12","uVar10","uVar13")]
    assert gender==["Prefer","Normal","Avoid"]
    personality=[string(ptr(0x04a743a8+i*8)) for i in range(8)]
    assert len(set(personality))==8
    _,npcs,nb=load(rom,rom,"NmlNpcParam");assert len(npcs)==417 and nb[11]==1
    source_hash["NmlNpcParam"]=hashlib.sha256(nb).hexdigest()
    g={crc(n):i for i,n in enumerate(gender)};p={crc(n):i for i,n in enumerate(personality)}
    profiles=[]
    for r in npcs:
        a=int(r["hash_BEA84522"]);b=int(r["hash_04F52F6A"])
        assert a in g and b in p
        profiles.append(dict(source_index=int(r["_row_index"]),res_name=r["hash_48EF0398"],gender_context_crc32=f"{a:08X}",gender_context_index=g[a],gender_context_label=gender[g[a]],personality_crc32=f"{b:08X}",personality_index=p[b],personality_label=personality[p[b]],gender_filter_flag=int(p[b]<4),source_row_sha256=r["_row_sha256"]))
    enums=[dict(domain=domain,enum_index=i,label=n,crc32=f"{crc(n):08X}") for domain,ns in (("gender_weight_context",gender),("personality",personality)) for i,n in enumerate(ns)]
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    tables={}
    with sqlite3.connect(out/"preference_exponent.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("scorer_tail",defs(("va","原版地址"),("instruction","原版指令"),("raw_hex","机器码")),tail,["va"]),
        ("exponent_caller_paths",defs(("caller","调用者"),("route","评分路径"),("exponent_source","指数来源"),("exponent_constant","固定指数"),("status","证据状态")),contexts,["caller"]),
        ("equip_rule_exponents",defs(("source_table","原版表"),("source_index","原版行"),("rule_id","规则ID"),("label","原版标签"),("exponent_bits","浮点原始字节"),("exponent","原版规则指数"),("applicable_path","已定位消费者"),("source_row_sha256","原版行哈希")),rules,["source_table","source_index"]),
        ("npc_context_enum",defs(("domain","转换域"),("enum_index","编号"),("label","原版名称"),("crc32","原版CRC32")),enums,["domain","enum_index"]),
        ("npc_context_profile",defs(("source_index","村民行"),("res_name","资源名"),("gender_context_crc32","三值字段CRC"),("gender_context_index","三值转换编号"),("gender_context_label","三值名称"),("personality_crc32","性格CRC"),("personality_index","性格编号"),("personality_label","原版性格名称"),("gender_filter_flag","原版小于4谓词"),("source_row_sha256","原版行哈希")),profiles,["source_index"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);tables[n]={"rows":v["rows"],"columns":v["columns"]}
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    report=dict(schema="acnh-preference-exponent-v1",tables=tables,caller_paths=contexts,exponent_counts=dict(Counter(r["exponent"] for r in rules)),enum_labels=enums,npc_context_counts=dict(Counter(r["gender_context_label"] for r in profiles)),personality_counts=dict(Counter(r["personality_label"] for r in profiles)),source_sha256={**source_hash,**sources,"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest()},runtime_verified=False,artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("PREFERENCE_EXPONENT",compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
