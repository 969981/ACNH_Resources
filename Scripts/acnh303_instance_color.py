#!/usr/bin/env python3
"""Native color sources and asymmetric instance-reader branch evidence."""
import argparse,hashlib,json,re,sqlite3,struct,zlib
from collections import Counter
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE,candidates
from acnh303_round11_elf_xref import adrp_target,ldr_uimm
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_enum_metadata import RAW_A,RAW_B,COLOR_ZH
from resource_upgrade_inventory import sha256
SLOTS={0x04bc0028:("item_color1","A6B1A7FD"),0x04bc0030:("item_color2","B7CCCD84"),0x04bc0300:("pattern_color1","A6B1A7FD"),0x04bc0308:("pattern_color2","B7CCCD84")}
SOURCES={"32/01ae3210.c":("PTR_DAT_04bc0028","PTR_DAT_04bc0300","FUN_01ad7260","FUN_01afcfa0","uVar14 != 0xe"),"3b/01ae3bc0.c":("PTR_DAT_04bc0030","PTR_DAT_04bc0308","FUN_01ad7260","FUN_01afcfa0","uVar13 != 0"),"ee/01afee38.c":("iVar2 == 2","uVar6 == 1","uVar3 < 0xdc"),"3a/01ae3a80.c":("*puVar5 >> 5 & 0xff","*puVar5 >> 3 & 3"),"72/01ad7260.c":("0x4fcfb4f3",),"cf/01afcfa0.c":("0xcb402a3",)}
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def count(v):
    v=int(v)&255
    signed=v if v<128 else v-256
    result=signed+1 if signed<8 else 0
    if not 0<=result<=8:raise ValueError('unexpected native count byte')
    return result
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    def ptr(va):
        r=rel[va-BASE];assert r["type"] in ("RELR",1027) and r["symbol"]==0
        return r["addend"]+BASE
    def string(va):
        a=va-BASE
        for start,b in mapped[1:]:
            if start<=a<start+len(b):
                p=a-start;k=b.find(b"\0",p,min(len(b),p+256))
                if k>=p:return b[p:k].decode("utf-8")
        raise ValueError("original string absent")
    tables={n:load(rom,rom,n) for n in ("ItemColor","ItemParam","ItemRemake","ItemRemakeCommonPattern","NmlNpcParam")}
    colors=tables["ItemColor"][1];items=tables["ItemParam"][1];remakes=tables["ItemRemake"][1];patterns=tables["ItemRemakeCommonPattern"][1];npcs=tables["NmlNpcParam"][1]
    assert (len(colors),len(items),len(remakes),len(patterns),len(npcs))==(15,11178,1306,220,417)
    en=[string(ptr(0x04938100+i*8)) for i in range(15)]
    ja=[string(ptr(0x04a17c60+i*8)) for i in range(15)]
    assert en==[r["hash_87BF00E8"] for r in colors] and ja==[r["hash_977ADFCE"] for r in colors] and en[-1]=="None"
    ci={crc(n):i for i,n in enumerate(en)}
    ids={int(r["hash_54706054"]):i for i,r in enumerate(colors)}
    assert len(ci)==len(ids)==15
    domain=[dict(color_row_index=i,color_unique_id=int(r["hash_54706054"]),label=en[i],label_ja=ja[i],description_zh=COLOR_ZH[en[i]],english_crc32=f"{crc(en[i]):08X}",japanese_crc32=f"{crc(ja[i]):08X}",source_row_sha256=r["_row_sha256"]) for i,r in enumerate(colors)]
    evidence=[]
    for p,anchors in SOURCES.items():
        f=root/"derived/3.0.3/ghidra12.2/c"/p
        b=f.read_bytes()
        assert all(x.encode() in b for x in anchors),p
        evidence.append(dict(path=f.relative_to(root).as_posix(),sha256=hashlib.sha256(b).hexdigest(),anchors_json=compact(anchors)))
    meta=tables["ItemRemake"][0]
    offsets={c["crc32"]:c["offset"] for c in meta["columns"]}
    # Check actual switch case -> field hash in both getters.
    for channel,p in enumerate(("32/01ae3210.c","3b/01ae3bc0.c")):
        s=(root/"derived/3.0.3/ghidra12.2/c"/p).read_text()
        blocks=re.findall(r"switch\([^)]*\)\s*\{([\s\S]*?)default:",s)
        assert len(blocks)==2
        for fields,block in ((RAW_B,blocks[0]),(RAW_A,blocks[1])):
            cases=re.findall(r"case (\d+):([\s\S]*?)break;",block);assert len(cases)==8
            for idx,body in cases:
                hashes=[f"{int(x,16):08X}" for x in re.findall(r"=\s*(0x[0-9a-fA-F]+)\s*;",body) if int(x,16)>0xffff]
                assert hashes==[fields[2*int(idx)+channel]]
    rr={int(r["hash_54706054"]):r for r in remakes}
    base=[];parents=[]
    for r in items:
        item=int(r["hash_54706054"]);a=ci[int(r["hash_A6B1A7FD"])];b=ci[int(r["hash_B7CCCD84"])]
        rid=int(r["hash_CB5EB33F"]);rid=rid-65536 if rid>=32768 else rid
        base.append(dict(item_id=item,source_index=int(r["_row_index"]),color1_crc32=f'{int(r["hash_A6B1A7FD"]):08X}',color2_crc32=f'{int(r["hash_B7CCCD84"]):08X}',color1_row_candidate=a,color2_row_candidate=b,color1_unique_id=int(colors[a]["hash_54706054"]),color2_unique_id=int(colors[b]["hash_54706054"]),color1_label=en[a],color2_label=en[b],remake_id=rid if rid in rr else None,source_row_sha256=r["_row_sha256"],cache_binding_verified=0))
        if rid in rr:
            t=rr[rid];parents.append(dict(item_id=item,remake_id=rid,body_count=count(t["hash_B0304B0D"]),fabric_count=count(t["hash_0CB402A3"]),ability_crc32=f'{int(t["hash_35917E05"]):08X}',source_row_sha256=t["_row_sha256"]))
    assert len(parents)==1785
    slots=[];active=Counter()
    for rid,r in rr.items():
        for selector,fields,num in (("body",RAW_A,count(r["hash_B0304B0D"])),("fabric",RAW_B,count(r["hash_0CB402A3"]))):
            for i in range(8):
                a,b=(int(r["hash_"+fields[i*2+j]]) for j in range(2))
                assert 0<=a<=14 and 0<=b<=14
                h1,h2=fields[i*2:i*2+2]
                assert offsets[h1]==(83+2*i if selector=="body" else 101 if i==0 else 102+2*i) and offsets[h2]==offsets[h1]+1
                active[selector]+=i<num
                slots.append(dict(remake_id=rid,selector=selector,selector_index=i,active_static_slot=int(i<num),color1_field_crc32=h1,color2_field_crc32=h2,color1_offset=offsets[h1],color2_offset=offsets[h2],color1_raw=a,color2_raw=b,color1_row_label_candidate=en[a],color2_row_label_candidate=en[b],source_row_sha256=r["_row_sha256"]))
    assert len(slots)==20896 and active=={"body":6579,"fabric":1578}
    pattern_rows=[]
    for r in patterns:
        i=int(r["hash_54706054"]);assert i==int(r["_row_index"])==int(r["hash_8FB1ED85"])
        a=ci[int(r["hash_A6B1A7FD"])];b=ci[int(r["hash_B7CCCD84"])]
        pattern_rows.append(dict(pattern_id=i,resource_name=r["hash_5AEBBFB5"],color1_row_candidate=a,color2_row_candidate=b,color1_label=en[a],color2_label=en[b],source_row_sha256=r["_row_sha256"],cache_binding_verified=0))
    npc_rows=[]
    for r in npcs:
        a=int(r["hash_34EB5DC3"]);b=int(r["hash_265EF22D"])
        assert 0<=a<=14 and 0<=b<=14
        npc_rows.append(dict(source_index=int(r["_row_index"]),res_name=r["hash_48EF0398"],color1_raw=a,color2_raw=b,color1_row_label_candidate=en[a],color2_row_label_candidate=en[b],color1_id_label_candidate=en[ids[a]],color2_id_label_candidate=en[ids[b]],source_row_sha256=r["_row_sha256"],binding_verified=0))
    aliases=[dict(cache=n,field_crc32=k,got_slot_va=hex(s),descriptor_va=hex(ptr(s)),pointer_va=hex(ptr(s)+8)) for s,(n,k) in SLOTS.items()]
    start,code=mapped[0];cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    pages={s&~4095 for s in SLOTS};refs={}
    for va in range(max(start,0x01a50000-BASE),min(start+len(code),0x01ad0000-BASE),4):
        w=struct.unpack_from("<I",code,va-start)[0];page=adrp_target(w,va)
        if page is None or page+BASE not in pages:continue
        for q in range(va+4,min(va+64,start+len(code)),4):
            op=ldr_uimm(struct.unpack_from("<I",code,q-start)[0])
            if not op or op["rn"]!=w&31:continue
            slot=page+op["imm"]+BASE
            if slot not in SLOTS:continue
            n,k=SLOTS[slot]
            ins=list(cs.disasm(raw(q-16,112),q+BASE-16))
            stores=[hex(i.address) for i in ins if i.mnemonic=="strh" and i.address>=q+BASE]
            refs[(q,slot)]=dict(cache=n,got_access_va=hex(q+BASE),slot_va=hex(slot),descriptor_va=hex(ptr(slot)),nearby_strh_json=compact(stores),instructions_json=compact([[hex(i.address),i.mnemonic+" "+i.op_str] for i in ins]),status="bounded_reference_candidate")
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    reports={}
    with sqlite3.connect(out/"instance_color_metadata.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("color_domain",defs(("color_row_index","原版颜色表行索引"),("color_unique_id","原版颜色唯一 ID"),("label","原版英文标签"),("label_ja","原版日文标签"),("description_zh","中文说明"),("english_crc32","英文 CRC32"),("japanese_crc32","日文 CRC32"),("source_row_sha256","原版行 SHA-256")),domain,["color_row_index"]),
        ("item_base_colors",defs(("item_id","道具 ID"),("source_index","原版行索引"),("color1_crc32","基础颜色一原始 CRC"),("color2_crc32","基础颜色二原始 CRC"),("color1_row_candidate","颜色一行编号候选"),("color2_row_candidate","颜色二行编号候选"),("color1_unique_id","颜色一原版 ID"),("color2_unique_id","颜色二原版 ID"),("color1_label","颜色一原版标签"),("color2_label","颜色二原版标签"),("remake_id","关联改造 ID"),("source_row_sha256","原版行 SHA-256"),("cache_binding_verified","运行时缓存绑定是否验证")),base,["item_id"]),
        ("remake_color_parents",defs(("item_id","道具 ID"),("remake_id","改造 ID"),("body_count","静态主体数量"),("fabric_count","静态布料数量"),("ability_crc32","原版改造能力 CRC"),("source_row_sha256","改造原版行 SHA-256")),parents,["item_id"]),
        ("remake_color_slots",defs(("remake_id","改造 ID"),("selector","主体或布料"),("selector_index","原版选择索引"),("active_static_slot","静态有效槽"),("color1_field_crc32","颜色一字段 CRC"),("color2_field_crc32","颜色二字段 CRC"),("color1_offset","颜色一偏移"),("color2_offset","颜色二偏移"),("color1_raw","颜色一原始 byte"),("color2_raw","颜色二原始 byte"),("color1_row_label_candidate","行序标签候选"),("color2_row_label_candidate","行序标签候选"),("source_row_sha256","原版行 SHA-256")),slots,["remake_id","selector","selector_index"]),
        ("pattern_colors",defs(("pattern_id","通用图案 ID"),("resource_name","原版资源名"),("color1_row_candidate","颜色一行序候选"),("color2_row_candidate","颜色二行序候选"),("color1_label","颜色一标签"),("color2_label","颜色二标签"),("source_row_sha256","原版行 SHA-256"),("cache_binding_verified","缓存绑定是否验证")),pattern_rows,["pattern_id"]),
        ("npc_colors",defs(("source_index","村民原版行"),("res_name","村民资源名"),("color1_raw","颜色一原始编号"),("color2_raw","颜色二原始编号"),("color1_row_label_candidate","颜色一行序候选"),("color2_row_label_candidate","颜色二行序候选"),("color1_id_label_candidate","颜色一 UniqueID 候选"),("color2_id_label_candidate","颜色二 UniqueID 候选"),("source_row_sha256","原版行 SHA-256"),("binding_verified","编号域绑定是否验证")),npc_rows,["source_index"]),
        ("color_cache_aliases",defs(("cache","缓存名称"),("field_crc32","原版字段 CRC"),("got_slot_va","GOT 槽地址"),("descriptor_va","数组描述符地址"),("pointer_va","数组指针地址")),aliases,["cache"]),
        ("color_cache_reference_candidates",defs(("cache","缓存名称"),("got_access_va","原版访问地址"),("slot_va","GOT 槽地址"),("descriptor_va","数组描述符地址"),("nearby_strh_json","邻近写入指令候选"),("instructions_json","原版指令窗口"),("status","证据等级")),list(refs.values()),["got_access_va","slot_va"]),
        ("color_native_evidence",defs(("path","原版反编译路径"),("sha256","证据 SHA-256"),("anchors_json","原版逻辑锚点")),evidence,["path"])]
        for n,d,r,k in specs:
            v=export(db,out,n,d,r,k);reports[n]={"rows":v["rows"],"columns":v["columns"]}
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-instance-color-v1",tables=reports,active_static_slots=dict(active),color_cache_aliases=aliases,reference_counts=dict(Counter(r["cache"] for r in refs.values())),source_sha256={**{n:hashlib.sha256(v[2]).hexdigest() for n,v in tables.items()},"NSO":hashlib.sha256(nso).hexdigest(),"ELF":hashlib.sha256(elf).hexdigest()},runtime_verified=False,notes_zh="保留原版颜色行序、ID及原始改造byte。仅静态来源与原版读取路径；不推断可选组合、完整实例颜色、村民编号或实机评分。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("INSTANCE_COLOR_REPORT",compact(report))
    print("COLOR_REFERENCE_SITES",compact([{k:v for k,v in r.items() if k!="instructions_json"} for r in refs.values()]))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
