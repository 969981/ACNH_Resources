#!/usr/bin/env python3
"""Recover scorer argument provenance and original outfit rule inputs."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
RULES={"NpcEquipRule":26,"WherearenNpcEquipRule":10,"WherearenNpcFieldEquipRule":5}
def signed(v):
    v=int(v)&0xffffffff
    return v if v<2**31 else v-2**32
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    paths={
    "07/021e0730.c":("0x1f401b52","0x79be959d","-0x5c2383b4","local_f8 = (float)iVar17","local_f4 = (float)iVar17","local_f0 = (float)iVar17","local_ec = 0;","FUN_00a8c014","local_d0 = CONCAT44(uVar9,uVar13)","local_c8 = CONCAT44(uVar9,uVar13)","local_c0 = CONCAT44(uVar9,uVar13)","PTR_DAT_04bb9bf8","PTR_DAT_04bb6a50","local_d4 = local_104 < 4;","-0x78f0e1d7","-0x189a4aac","FUN_021e2300(&local_140,&local_100"),
    "2f/021e2fb0.c":("0x1f401b52","0x79be959d","-0x5c2383b4","local_ec = 0;","FUN_00a8c014","FUN_021e2300(&local_120,&local_100"),
    "4a/021e4ac0.c":("0x1f401b52","0x79be959d","-0x5c2383b4","local_ec = 0;","FUN_00a8c014","FUN_021e2300(&local_118,&local_100"),
    "b5/0269b5c0.c":("0x1f401b52","0x79be959d","-0x5c2383b4","local_e4 = 0;","FUN_00a8c014"),
    "23/021e2300.c":("FUN_021df720(&local_860,param_2","fVar15 = fVar15 + fVar14","< fVar14"),
    "f7/021df720.c":("param_2[0x12]","param_2[0xb]","param_2[0xc]","param_2[0xd]","param_2[0xe]","param_2[0xf]","param_2[0x10]","param_2[0x11]","param_2[6]","powf(","param_2[5]"),
    "c0/00a8c014.c":("FUN_00a8ae20","ToPosixTimeFromUtc","-0x15180"),
    "ae/00a8ae20.c":("0x651b0","0x65204","0x287db05d","-0x2a96d401")}
    evidence=[]
    for p,need in paths.items():
        b=(croot/p).read_bytes();assert all(x.encode() in b for x in need),p
        evidence.append(dict(path=p,source_sha256=hashlib.sha256(b).hexdigest(),anchors_json=compact(need)))
    # The original decompilation's stack layout gives byte offsets. In
    # particular +0x14 is NOT automatically the BCSV float-looking field.
    layout=[
    (0,"rule_row_index","u32","caller param_4","local_100 low32","context selector","direct"),
    (4,"target_tag","u32","NpcEquipRule E765B554","local_100 high32","AITag getter param_2+1","direct"),
    (8,"tag_weight","f32","rule 1F401B52 (signed int -> float)","local_f8","tag contribution","direct"),
    (12,"season_weight","f32","rule 79BE959D (signed int -> float)","local_f4","season contribution","direct"),
    (16,"appearance_weight","f32","rule A3DC7C4C (signed int -> float)","local_f0","appearance contribution","direct"),
    (20,"exponent_slot","unknown32","zero in decompilation","local_ec","powf exponent operand","assembly_verification_required"),
    (24,"season_context","u32","FUN_00A8C014","local_e8 low32","season switch 0..3","direct"),
    (28,"reference_item_word0","u32","NmlNpcParam 870F1E29 candidate","local_e8 high32","reference item comparison","direct_hash"),
    (32,"reference_item_word1","u32","FUN_0277D4AC item construction","local_e0","reference item continuation","direct"),
    (36,"gender_weight_context","u32","GOT PTR_DAT_04BB9BF8 converted row","local_dc low32","0/1/other -> 6/3/0","cache_binding_pending"),
    (40,"personality_context","u16","GOT PTR_DAT_04BB6A50 converted row","local_dc high bits","range 0..7","cache_binding_pending"),
    (44,"gender_filter_flag","u8","converted personality <4","local_d4","gender gate","direct_predicate"),
    (48,"color1","u32","NmlNpcParam 34EB5DC3 byte","local_d0 low32","color pair","direct"),
    (52,"color2","u32","NmlNpcParam 265EF22D byte","local_d0 high32","color pair","direct"),
    (56,"style1","u32","NmlNpcParam 5EF86F1F","local_c8 low32","style pair","direct"),
    (60,"style2","u32","NmlNpcParam 195815CF","local_c8 high32","style pair","direct"),
    (64,"tag1","u32","NmlNpcParam A54F92FD","local_c0 low32","direct tag candidate","direct"),
    (68,"tag2","u32","NmlNpcParam E2EFE82D","local_c0 high32","direct tag candidate","direct"),
    (72,"reference_flag","u8","local_b8 initially zero","local_b8 low byte","reference equality gate","context_unresolved")]
    fields=[dict(offset=o,word_index=o//4,name=n,storage=t,source=s,caller_local=l,consumer=c,status=v) for o,n,t,s,l,c,v in layout]
    rule_rows=[];source_hash={}
    for name,expected in RULES.items():
        meta,rows,blob=load(rom,rom,name);assert len(rows)==expected
        source_hash[name]=hashlib.sha256(blob).hexdigest()
        cols={c["crc32"]:c["offset"] for c in meta["columns"]}
        for h in ("1F401B52","79BE959D","A3DC7C4C","E765B554","CBBE9D2D"):assert h in cols
        for r in rows:
            raw=int(r["hash_CBBE9D2D"])&0xffffffff
            f=struct.unpack("<f",struct.pack("<I",raw))[0]
            tag=int(r["hash_E765B554"]);assert 0<=tag<51
            a,b,c=(signed(r["hash_"+h]) for h in ("1F401B52","79BE959D","A3DC7C4C"))
            rule_rows.append(dict(source_table=name,source_index=int(r["_row_index"]),unique_id=int(r["hash_54706054"]),label=r.get("hash_87BF00E8"),label_ja=r.get("hash_036E8EBE"),target_tag=tag,tag_weight=a,season_weight=b,appearance_weight=c,raw_CBBE9D2D_hex=f"{raw:08X}",float_CBBE9D2D_candidate=f,exponent_verified=None,source_row_sha256=r["_row_sha256"]))
    assert len(rule_rows)==41
    elf,nso,_,_,raw,_,rel=decode(root)
    aliases=[]
    for name,va in (("gender_weight_context",0x04bb9bf8),("personality_context",0x04bb6a50)):
        r=rel[va-BASE];assert r["type"] in ("RELR",1027) and r["symbol"]==0
        aliases.append(dict(name=name,got_slot_va=hex(va),descriptor_va=hex(r["addend"]+BASE),status="original_relocation_target"))
    # Bounded disassembly of scorer (up to next known function entry 021E0120).
    # Retain every direct load of the suspected weight/exponent offsets and
    # conversion instruction; do not infer base register identity from offset.
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    ins=list(cs.disasm(raw(0x021df720-BASE,0x021e0120-0x021df720),0x021df720))
    opcode=[]
    for i in ins:
        if i.mnemonic in ("scvtf","ucvtf","fmov","fmul","fmadd","fadd","bl") or (i.mnemonic.startswith(("ldr","ldur","ldp")) and any("#"+x in i.op_str for x in ("8]","0xc]","0x10]","0x14]"))):
            opcode.append(dict(va=hex(i.address),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex(),status="bounded_scorer_opcode"))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    tables={}
    with sqlite3.connect(out/"preference_context.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("scorer_parameter_layout",defs(("offset","结构字节偏移"),("word_index","32位字索引"),("name","研究字段名称"),("storage","静态存储类型"),("source","参数来源证据"),("caller_local","调用者局部变量"),("consumer","评分器用途"),("status","证据状态")),fields,["offset"]),
        ("native_equip_rules",defs(("source_table","原版规则表"),("source_index","原版行索引"),("unique_id","原版规则ID"),("label","原版英文名称（若存在）"),("label_ja","原版日文名称（若存在）"),("target_tag","目标AITag编号"),("tag_weight","目标标签权重"),("season_weight","季节权重"),("appearance_weight","外观权重"),("raw_CBBE9D2D_hex","未知原版字段字节"),("float_CBBE9D2D_candidate","按float解释候选"),("exponent_verified","指数实际绑定未知"),("source_row_sha256","原版行SHA-256")),rule_rows,["source_table","source_index"]),
        ("context_cache_aliases",defs(("name","研究用途"),("got_slot_va","GOT槽地址"),("descriptor_va","原版转换描述符地址"),("status","证据状态")),aliases,["name"]),
        ("scorer_opcode_evidence",defs(("va","原版指令地址"),("instruction","原版反汇编"),("raw_hex","原版机器码"),("status","证据等级")),opcode,["va"]),
        ("context_source_evidence",defs(("path","反编译路径"),("source_sha256","来源SHA-256"),("anchors_json","原版证据锚点")),evidence,["path"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);tables[n]={"rows":v["rows"],"columns":v["columns"]}
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    report=dict(schema="acnh-preference-context-v1",tables=tables,source_sha256={**source_hash,"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest()},cache_aliases=aliases,rule_rows=rule_rows,exponent_verified=False,runtime_verified=False,notes_zh="规则表权重与调用者局部变量静态关联；指数槽与浮点候选不同，不生成最终分数。性格缓存、季节日期表和完整参数字节布局尚待指令级验证。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("PREFERENCE_CONTEXT",compact(report))
    print("SCORER_TAIL",compact([r for r in opcode if int(r["va"],16)>=0x021e0080]))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
