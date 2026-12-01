#!/usr/bin/env python3
"""InstanceColorResolver V1: normal-record static branch replay, never SKU legality."""
import argparse,hashlib,json,sqlite3,struct,zlib
from collections import Counter
from pathlib import Path
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE,candidates
from acnh303_round11_elf_xref import bl_target
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
NONE=14
EN=0x01a85690
JA=0x01a85c60
STORES=(("item_color1",0x01a6a028,0xa6b1a7fd),("item_color2",0x01a6a218,0xb7cccd84),("pattern_color1",0x01ab0a58,0xa6b1a7fd),("pattern_color2",0x01ab0c18,0xb7cccd84))
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def selectors(word,bc,fc):
    if not 0<=word<=65535 or not 0<=bc<=8 or not 0<=fc<=8:raise ValueError("range")
    b=word&7
    if b>=bc:b=0
    mode=(word>>3)&3 if fc else 0
    if mode==3:mode=0
    f=(word>>5)&255 if fc else 0
    if mode==0 and f>=max(1,fc):f=0
    return b,mode,f
def resolve(base,body,fabric,patterns,ability,word):
    """Assumes valid records, all referenced rows available, color row enum.
    No claim about availability/legality of word or live custom-design color.
    """
    bc,fc=len(body),len(fabric)
    b,mode,f=selectors(word,bc,fc)
    bodypair=body[b] if bc else (NONE,NONE)
    def fabric_value(channel):
        if not fc:return NONE,"no_fabric"
        if mode==0:return fabric[f][channel],"fabric_slot"
        if mode==1:
            if ability==2 and f in patterns and f<220:return patterns[f][channel],"common_pattern"
            return NONE,"pattern_not_resolved"
        return NONE,"mode2_no_native_color"
    if bodypair[0]!=NONE:c1,s1=bodypair[0],"body_slot"
    elif base[0]!=NONE:c1,s1=base[0],"base_color"
    else:c1,s1=fabric_value(0)
    if fc:c2,s2=fabric_value(1)
    elif bodypair[1]!=NONE:c2,s2=bodypair[1],"body_slot"
    else:c2,s2=base[1],"base_color"
    return dict(body_index=b,fabric_mode=mode,fabric_index=f,color1=c1,color2=c2,color1_source=s1,color2_source=s2)
def build(root,source,out):
    root,source,out=(p.resolve() for p in (root,source,out))
    if out.is_relative_to(source.parent) or source.is_relative_to(out):raise ValueError("overlap")
    manifest=json.loads((source.parent/"manifest.json").read_text("utf-8"))
    assert manifest["schema"]=="acnh-instance-color-v1" and manifest["artifacts"][source.name]==sha256(source)
    elf,nso,_,_,raw,_,rel=decode(root)
    assert manifest["source_sha256"]["NSO"]==hashlib.sha256(nso).hexdigest()
    croot=root/"derived/3.0.3/ghidra12.2/c"
    sources={p:(croot/p).read_text() for p in ("56/01a85690.c","5c/01a85c60.c","02/01ab0230.c","32/01ae3210.c","3b/01ae3bc0.c","3a/01ae3a80.c","ee/01afee38.c")}
    assert all(x in sources["56/01a85690.c"] for x in ("PTR_s_Orange_04bb6b30","lVar20 * 8 + 0x60","= (int)lVar20;","lVar20 != 0xf"))
    assert all(x in sources["5c/01a85c60.c"] for x in ("PTR_DAT_04a17c60","= (int)lVar15;","lVar15 != 0xf"))
    assert all(x in sources["02/01ab0230.c"] for x in ("-0x594e5803","-0x4833327c","FUN_01a85c60(uVar6)","FUN_01a85690(uVar6,0)","PTR_DAT_04bc0300 + 8","PTR_DAT_04bc0308 + 8"))
    r=rel[0x04bb6b30-BASE];assert r["type"] in ("RELR",1027) and r["symbol"]==0
    assert r["addend"]+BASE+0x60==0x04938100
    proof=[]
    for name,va,key in STORES:
        lo=va-0x240;blob=raw(lo-BASE,0x244)
        hits=[dict(call_va=hex(lo+4*i),converter_va=hex(t),instruction_hex=struct.pack("<I",w).hex()) for i,(w,) in enumerate(struct.iter_unpack("<I",blob)) if (t:=bl_target(w,lo+4*i)) in (EN,JA)]
        hashhits=[dict(movz_va=hex(lo+a),movk_va=hex(lo+b),hash=f"{k:08X}") for k,_,a,b in candidates(blob,{key,(-key)&0xffffffff})]
        word=struct.unpack("<I",blob[-4:])[0]
        from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
        inst=next(iter(Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(blob[-4:],va)))
        assert inst.mnemonic=="strh"
        both={int(x["converter_va"],16) for x in hits}=={EN,JA}
        proof.append(dict(cache=name,field_crc32=f"{key:08X}",store_va=hex(va),store_instruction=inst.mnemonic+" "+inst.op_str,store_hex=blob[-4:].hex(),converter_calls_json=compact(hits),field_hash_candidates_json=compact(hashhits),both_converters_in_window=int(both),window_sha256=hashlib.sha256(blob).hexdigest(),status="native_c_initializer_and_opcode_window" if name.startswith("pattern") else "bounded_opcode_window"))
    # A synthetic branch fixture uses intentionally distinct channel values.
    pat={0:(5,6),219:(8,9)}
    def case(name,base,bod,fab,ab,w,expected):
        actual=resolve(base,bod,fab,pat,ab,w)
        assert (actual["color1"],actual["color2"])==expected,(name,actual,expected)
        return dict(case_name=name,parameter_word=w,base_json=compact(base),body_json=compact(bod),fabric_json=compact(fab),ability=ab,**actual)
    fixtures=[
        case("base_only",(1,2),[],[],0,0,(1,2)),
        case("body_first",(1,2),[(3,4)],[],0,0,(3,4)),
        case("body_none_fallback",(1,2),[(14,14)],[],0,0,(1,2)),
        case("fabric_asymmetry",(1,2),[(3,4)],[(5,6)],2,0,(3,6)),
        case("fabric_none_no_channel2_fallback",(1,2),[(3,4)],[(5,14)],2,0,(3,14)),
        case("fabric_channel1_after_none",(14,2),[(14,4)],[(5,6)],2,0,(5,6)),
        case("pattern",(14,2),[],[(3,4)],2,8,(5,6)),
        case("pattern_219",(14,2),[],[(3,4)],2,8|(219<<5),(8,9)),
        case("pattern_220_invalid",(14,2),[],[(3,4)],2,8|(220<<5),(14,14)),
        case("pattern_wrong_ability",(14,2),[],[(3,4)],1,8,(14,14)),
        case("mode2",(14,2),[],[(3,4)],2,16,(14,14)),
        case("mode2_base_channel1",(1,2),[],[(3,4)],2,16,(1,14)),
        case("mode3_normalized",(14,2),[],[(3,4)],2,24,(3,4)),
        case("body_index_out_of_range",(1,2),[(3,4)],[],0,7,(3,4)),
        case("fabric_index_out_of_range",(14,2),[],[(3,4)],0,255<<5,(3,4))]
    for w in range(65536):
        b,m,f=selectors(w,3,4)
        assert 0<=b<3 and m in (0,1,2) and 0<=f<256 and (m!=0 or f<4)
    with sqlite3.connect(source.as_uri()+"?mode=ro",uri=True) as db:
        db.row_factory=sqlite3.Row
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        labels={r["color_row_index"]:r["label"] for r in db.execute("SELECT * FROM color_domain")}
        pattern={r["pattern_id"]:(r["color1_row_candidate"],r["color2_row_candidate"]) for r in db.execute("SELECT * FROM pattern_colors")}
        slots={}
        for r in db.execute("SELECT * FROM remake_color_slots WHERE active_static_slot=1 ORDER BY remake_id,selector,selector_index"):
            slots.setdefault((r["remake_id"],r["selector"]),[]).append((r["color1_raw"],r["color2_raw"]))
        parents={r["item_id"]:dict(r) for r in db.execute("SELECT * FROM remake_color_parents")}
        ability={f"{crc(n):08X}":i for i,n in enumerate(("None","MyDesign","CommonAndMyDesign"))}
        rows=[]
        for r in db.execute("SELECT * FROM item_base_colors ORDER BY item_id"):
            p=parents.get(r["item_id"])
            rid=p["remake_id"] if p else None
            bod=slots.get((rid,"body"),[]);fab=slots.get((rid,"fabric"),[])
            ab=ability[p["ability_crc32"]] if p else 0
            if p:assert len(bod)==p["body_count"] and len(fab)==p["fabric_count"]
            v=resolve((r["color1_row_candidate"],r["color2_row_candidate"]),bod,fab,pattern,ab,0)
            rows.append(dict(item_id=r["item_id"],remake_id=rid,parameter_word=0,**v,color1_label_candidate=labels[v["color1"]],color2_label_candidate=labels[v["color2"]],source_row_sha256=r["source_row_sha256"],runtime_verified=0,sku_verified=0))
    assert len(rows)==11178
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    shared=(("body_index","主体索引"),("fabric_mode","布料模式"),("fabric_index","布料或图案索引"),("color1","通道一静态计算编号"),("color2","通道二静态计算编号"),("color1_source","通道一来源"),("color2_source","通道二来源"))
    tables={}
    with sqlite3.connect(out/"instance_color_resolver.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("color_converter_evidence",defs(("cache","转换缓存"),("field_crc32","原版字段CRC"),("store_va","原版写入地址"),("store_instruction","原版写入指令"),("store_hex","原版机器码"),("converter_calls_json","转换器调用证据"),("field_hash_candidates_json","字段常量候选"),("both_converters_in_window","是否同时存在两种转换器调用"),("window_sha256","指令窗口SHA-256"),("status","静态证据状态")),proof,["cache"]),
        ("resolver_branch_fixtures",defs(("case_name","合成测试场景"),("parameter_word","改造参数"),("base_json","输入基础颜色"),("body_json","输入主体颜色"),("fabric_json","输入布料颜色"),("ability","改造能力"),*shared),fixtures,["case_name"]),
        ("item_default_color_candidates",defs(("item_id","原版道具ID"),("remake_id","改造记录ID"),("parameter_word","原版参数字"),*shared,("color1_label_candidate","通道一标签候选"),("color2_label_candidate","通道二标签候选"),("source_row_sha256","原版道具行SHA-256"),("runtime_verified","实机验证"),("sku_verified","组合许可验证")),rows,["item_id"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);tables[n]={"rows":v["rows"],"columns":v["columns"]}
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-instance-color-resolver-v1",tables=tables,converter_evidence=proof,selector_words_tested=65536,branch_fixtures=len(fixtures),color1_sources=dict(Counter(r["color1_source"] for r in rows)),color2_sources=dict(Counter(r["color2_source"] for r in rows)),source_sha256={"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest(),"color_database":sha256(source),**{p:sha256(croot/p) for p in sources}},runtime_verified=False,notes_zh="正常有效记录路径的静态子算法；原版转换器表索引确认，基础缓存写入窗口非完整数据流。保留村民颜色绑定未验证；不是合法SKU或真实渲染/实机评分。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("INSTANCE_COLOR_RESOLVER",compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.source,a.out)
