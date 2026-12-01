#!/usr/bin/env python3
"""Reproduce native gender and season enum converters from original code and data."""
import argparse,hashlib,json,re,sqlite3,struct,zlib
from collections import Counter
from pathlib import Path
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from acnh303_round11_elf_xref import bl_target
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
GENDER=("Free","Manly","Womanly")
GENDER_JA=("性別なし","男性向け","女性向け")
GENDER_ZH=("无性别限制","男性向","女性向")
SEASON_ZH={"AllYear":"全年","Spring":"春季","Summer":"夏季","Autumn":"秋季","Winter":"冬季"}
CALLS={0x01a6fe20:0x01a86d80,0x01a6fe38:0x01a87210,0x01a80840:0x01a86d80,0x01a80858:0x01a87210,0x01a81a80:0x01a8f6c0,0x01a81a98:0x01a8fb80}
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def recover_gender(source):
    regs={};out={}
    for line in source.splitlines():
        m=re.search(r"(uVar\d+) = crc32b\((0xffffffff|uVar\d+),0x([0-9a-f]+),0x4c11db7\);",line)
        if m:
            dst,src,val=m.groups()
            regs[dst]=(b"" if src=="0xffffffff" else regs[src])+bytes([int(val,16)])
        m=re.search(r"_?DAT_[0-9a-f]+ = \(ulong\)~(uVar\d+);",line)
        if m and m[1] in regs:out[0]=regs[m[1]].decode("utf-8")
        m=re.search(r"_?DAT_[0-9a-f]+ = CONCAT44\(([12]),~(uVar\d+)\);",line)
        if m and m[2] in regs:out[int(m[1])]=regs[m[2]].decode("utf-8")
    assert set(out)=={0,1,2}
    return tuple(out[i] for i in range(3))
def effective_gender(primary,fallback):
    # (ushort)(uVar4-3) > 0xfffd accepts exactly 1 and 2.
    if primary in (1,2):return primary
    return fallback if 0<=fallback<3 else 0
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    croot=root/"derived/3.0.3/ghidra12.2/c"
    paths=("6d/01a86d80.c","72/01a87210.c","f6/01a8f6c0.c","fb/01a8fb80.c","58/01ae58b0.c","01/021e0120.c")
    sources={p:(croot/p).read_bytes() for p in paths}
    en=recover_gender(sources[paths[0]].decode());ja=recover_gender(sources[paths[1]].decode())
    assert en==GENDER and ja==GENDER_JA
    assert tuple(crc(s) for s in en)==(0xed1c6ef6,0x4703f09a,0xc25c9d4b)
    assert all(x in sources[paths[4]] for x in (b"0xfffd < (ushort)(uVar4 - 3)",b"uVar4 < 3",b"DAT_05326d30",b"PTR_DAT_04bc0198"))
    assert all(x in sources[paths[2]] for x in (b"PTR_s_AllYear_04a32440",b"lVar15 != 5",b"= (int)lVar15;"))
    assert all(x in sources[paths[3]] for x in (b"PTR_DAT_04a32480",b"lVar15 != 5",b"= (int)lVar15;"))
    def pointer(va):
        r=rel.get(va-BASE,{})
        assert r.get("type") in ("RELR",1027) and r.get("symbol")==0
        return r["addend"]+BASE
    def string(va):
        a=va-BASE
        for start,b in mapped[1:]:
            if start<=a<start+len(b):
                p=a-start;k=b.find(b"\0",p,min(len(b),p+256))
                if k>=p:return b[p:k].decode("utf-8")
        raise ValueError("missing original string")
    season_en=tuple(string(pointer(0x04a32440+i*8)) for i in range(5))
    season_ja=tuple(string(pointer(0x04a32480+i*8)) for i in range(5))
    assert set(season_en)==set(SEASON_ZH) and len(set(season_ja))==5
    assert season_en[0]=="AllYear"
    assert pointer(0x04bc0080)==0x05326d28 and pointer(0x04bc0198)==0x05326d38 and pointer(0x04bc01b0)==0x053271b0
    call_rows=[]
    for site,target in CALLS.items():
        b=raw(site-BASE,4);assert bl_target(struct.unpack("<I",b)[0],site)==target
        call_rows.append(dict(call_va=hex(site),converter_va=hex(target),instruction_hex=b.hex()))
    domains=[]
    for domain,english,japanese,zh,ea,ja_va in (("gender",en,ja,GENDER_ZH,0x01a86d80,0x01a87210),("season",season_en,season_ja,[SEASON_ZH[s] for s in season_en],0x01a8f6c0,0x01a8fb80)):
        for i,(e,j,z) in enumerate(zip(english,japanese,zh,strict=True)):
            domains.append(dict(domain=domain,enum_index=i,label=e,label_ja=j,description_zh=z,crc32_en=f"{crc(e):08X}",crc32_ja=f"{crc(j):08X}",english_converter_va=hex(ea),japanese_converter_va=hex(ja_va),evidence="original_crc_initializer" if domain=="gender" else "relocation_backed_string_order"))
    im,items,ib=load(rom,rom,"ItemParam")
    assert hashlib.sha256(ib).hexdigest()=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert ib[11]==1 # original BCSV flag selects English converter
    g={crc(s):i for i,s in enumerate(en)};se={crc(s):i for i,s in enumerate(season_en)}
    rows=[];counts=Counter();primary_counts=Counter();fallback_counts=Counter();season_counts=Counter();override=0;missing=0
    for r in items:
        a=int(r["hash_F80E9FEE"]);b=int(r["hash_8392798C"]);c=int(r["hash_0E6CA0D4"])
        assert a in g and (b==0 or b in g) and c in se
        ai=g[a];bi=g.get(b,0);ci=se[c];eff=effective_gender(bi,ai)
        missing+=b==0;override+=bi in (1,2)
        counts[en[eff]]+=1;primary_counts[en[bi]]+=1;fallback_counts[en[ai]]+=1;season_counts[season_en[ci]]+=1
        rows.append(dict(item_id=int(r["hash_54706054"]),source_index=int(r["_row_index"]),item_gender_crc32=f"{a:08X}",item_gender_index=ai,item_gender_label=en[ai],npc_gender_crc32=f"{b:08X}",npc_gender_index=bi,npc_gender_label=en[bi],npc_gender_status="unmapped_zero_default" if b==0 else "exact_crc",effective_gender_index=eff,effective_gender_label=en[eff],effective_gender_source="NpcGender" if bi in (1,2) else "ItemGender",seasonality_crc32=f"{c:08X}",season_index=ci,season_label=season_en[ci],season_label_ja=season_ja[ci],source_row_sha256=r["_row_sha256"],runtime_verified=0))
    assert len(rows)==len({r["item_id"] for r in rows})==11178 and missing==10870 and override==308
    assert sum(counts.values())==11178
    tests=[dict(primary_value=a,fallback_value=b,effective_value=effective_gender(a,b)) for a in range(4) for b in range(4)]
    assert [effective_gender(a,2) for a in range(4)]==[2,1,2,2]
    rank_weights=struct.unpack("<3f",raw(0x04179cb8-BASE,12))
    assert rank_weights==(6.,3.,2.)
    scores=[]
    for param,va in enumerate((0x04179cc4,0x04179cd8,0x04179cec,0x04130b8c)):
        for i,r in enumerate(struct.unpack("<5I",raw(va-BASE,20))):
            assert 0<=r<=4
            scores.append(dict(season_parameter=param,item_season_index=i,item_season_label=season_en[i],rank_index=r,score=rank_weights[r] if r<3 else 0.,source_va=hex(va+i*4)))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    tables={}
    with sqlite3.connect(out/"season_gender_metadata.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("native_enum_labels",defs(("domain","原版枚举域"),("enum_index","原版转换编号"),("label","原版英文标签"),("label_ja","原版日文标签"),("description_zh","中文说明"),("crc32_en","英文标签 CRC32"),("crc32_ja","日文标签 CRC32"),("english_converter_va","英文转换函数地址"),("japanese_converter_va","日文转换函数地址"),("evidence","原版证据")),domains,["domain","enum_index"]),
        ("converter_calls",defs(("call_va","原版 BL 地址"),("converter_va","原版转换函数地址"),("instruction_hex","原版指令字节")),call_rows,["call_va"]),
        ("item_season_gender",defs(("item_id","道具 ID"),("source_index","原版行索引"),("item_gender_crc32","ItemGender 原值"),("item_gender_index","普通性别编号"),("item_gender_label","普通性别原版标签"),("npc_gender_crc32","NpcGender 原值"),("npc_gender_index","NPC 性别转换编号"),("npc_gender_label","NPC 性别转换标签"),("npc_gender_status","原始值映射状态"),("effective_gender_index","正常记录路径最终性别编号"),("effective_gender_label","正常记录路径最终性别标签"),("effective_gender_source","最终值来源字段"),("seasonality_crc32","Seasonality 原始 CRC"),("season_index","季节转换编号"),("season_label","原版英文季节标签"),("season_label_ja","原版日文季节标签"),("source_row_sha256","原版行 SHA-256"),("runtime_verified","是否实机验证")),rows,["item_id"]),
        ("gender_fallback_cases",defs(("primary_value","首选转换值"),("fallback_value","回退转换值"),("effective_value","正常路径返回值")),tests,["primary_value","fallback_value"]),
        ("season_score_matrix",defs(("season_parameter","原版评分输入参数（语义待绑定）"),("item_season_index","道具季节转换编号"),("item_season_label","道具原版季节名称"),("rank_index","原版等级"),("score","原版子评分"),("source_va","原版常量地址")),scores,["season_parameter","item_season_index"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);tables[n]={"rows":v["rows"],"columns":v["columns"]}
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-season-gender-v1",tables=tables,native_enum_labels=domains,gender_effective_counts=dict(counts),gender_primary_counts=dict(primary_counts),gender_fallback_counts=dict(fallback_counts),primary_override_rows=override,npc_gender_zero_default_rows=missing,season_counts=dict(season_counts),season_scores=scores,source_sha256={"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest(),"ItemParam":hashlib.sha256(ib).hexdigest(),**{p:hashlib.sha256(b).hexdigest() for p,b in sources.items()}},runtime_verified=False,notes_zh="原版英文/日文转换器及正常记录路径静态重建；0 原始 CRC 未命中回退0，不是 Free 标签 CRC。评分输入季节参数含义未绑定，不证明实机数组或好感度。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("SEASON_GENDER_REPORT",compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
