#!/usr/bin/env python3
"""Scoped native enum joins, unknown field profiles, and remake selector evidence."""
import argparse,hashlib,json,sqlite3,zlib
from collections import Counter,defaultdict
from pathlib import Path
from resource_upgrade_item_metadata import load,CONFIG as ITEM_CONFIG
from resource_upgrade_villager_metadata import CONFIG as NPC_CONFIG
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256

# Field-specific domain pairs from ItemResourceCore V1.2, not a global hash inference.
DOMAINS={
 "5270EB75":("ItemKind","87BF00E8"),"E06FB090":("ItemSize","87BF00E8"),
 "348D7B06":("ItemMenuIcon","87BF00E8"),"DB1A2F07":("ItemFrom","87BF00E8"),
 "A6B1A7FD":("ItemColor","87BF00E8"),"B7CCCD84":("ItemColor","87BF00E8"),
 "690E3379":("ItemClothGroup","13AB5198"),"F1246E5F":("ItemAct","87BF00E8"),
 "EAD62C46":("ItemNpcRoomReplaceCategory","87BF00E8"),"7724BF93":("ItemOutfitInfo","87BF00E8"),
 "9FEB9DA6":("ItemPlayerTopsForm","13AB5198"),"010D74A6":("ItemUnitIcon","87BF00E8"),
 "8221388C":("ItemUIFurnitureCategory","13AB5198")}
RAW_A="1B98FDF8 A3249A9D F45A96C6 4CE6F1A3 1F6D2DC5 A7D14AA0 F0AF46FB 4813219E 12735D82 AACF3AE7 FDB136BC 450D51D9 16868DBF AE3AEADA F944E681 41F881E4".split()
RAW_B="545F8769 ECE3E00C BB9DEC57 03218B32 50AA5754 E8163031 BF683C6A 07D45B0F 5DB42713 E5084076 B2764C2D 0ACA2B48 5941F72E E1FD904B B6839C10 0E3FFB75".split()
COLOR_ZH=dict(Red="红色",Orange="橙色",Pink="粉色",Purple="紫色",Blue="蓝色",LightBlue="浅蓝色",Green="绿色",Yellow="黄色",Beige="米色",Brown="棕色",Black="黑色",Gray="灰色",White="白色",Colorful="多彩",None_="无")
COLOR_ZH["None"]=COLOR_ZH.pop("None_")
def crc(x):return zlib.crc32(x.encode("utf-8"))&0xffffffff
def fields(*pairs):return [field(k,z) for k,z in pairs]
def build(old,root,catalog,out,version):
    old,root,catalog,out=(p.resolve() for p in (old,root,catalog,out))
    if any(out.is_relative_to(p) or p.is_relative_to(out) for p in (old,root,catalog)):
        raise ValueError("output overlap")
    ic=json.loads(ITEM_CONFIG.read_text("utf-8"));nc=json.loads(NPC_CONFIG.read_text("utf-8"))
    names={f["crc32"]:f for f in ic["fields"] if f["source_table"]=="ItemParam"}
    sources={}
    def table(n):
        if n not in sources:sources[n]=load(old,root,n)
        return sources[n]
    ds={};all_domains=[]
    for n,k in sorted(set(DOMAINS.values())):
        idx=defaultdict(list)
        for i,r in enumerate(table(n)[1]):
            label=r["hash_"+k]
            if not isinstance(label,str):raise ValueError("expected string domain label "+n)
            rec=dict(domain_table=n,source_row=i,domain_id=int(r["hash_54706054"]),label=label,label_crc32=crc(label),label_zh=COLOR_ZH.get(label) if n=="ItemColor" else None,source_row_sha256=r["_row_sha256"])
            idx[rec["label_crc32"]].append(rec);all_domains.append(rec)
        ds[n,k]=idx
    color_rows=[r for r in all_domains if r["domain_table"]=="ItemColor"]
    color_ids={r["domain_id"]:r for r in color_rows}
    if len(color_ids)!=len(color_rows):raise ValueError("duplicate color IDs")
    item_rows=table("ItemParam")[1];npc_rows=table("NmlNpcParam")[1];remake_rows=table("ItemRemake")[1]
    remake_ids={int(r["hash_54706054"]):r for r in remake_rows}
    if len(remake_ids)!=len(remake_rows):raise ValueError("duplicate remake ID")
    stats=Counter();joins=[];profile=[];npc_colors=[];remakes=[];channels=[]
    for r in item_rows:
        uid=int(r["hash_54706054"])
        for key,(n,k) in DOMAINS.items():
            v=int(r["hash_"+key]);matches=ds[n,k].get(v,[])
            labels={x["label"] for x in matches}
            status="exact_crc" if len(matches)==1 else "ambiguous_crc" if matches else "unresolved"
            match=matches[0] if status=="exact_crc" else {}
            joins.append(dict(item_id=uid,field_crc32=key,field_name=names[key]["original_name"],value_crc32=v,domain_table=n,label=match.get("label"),domain_id=match.get("domain_id"),label_zh=match.get("label_zh"),status=status,source_row_sha256=r["_row_sha256"]))
            stats["item_"+names[key]["original_name"]+"_"+status]+=1
        rid=int(r["hash_CB5EB33F"]);rid=rid-65536 if rid>=32768 else rid
        status="exact_id" if rid in remake_ids else "negative_sentinel" if rid<0 else "unresolved"
        remakes.append(dict(item_id=uid,remake_id_raw_s16=rid,remake_source_row=int(remake_ids[rid]["_row_index"]) if status=="exact_id" else None,status=status,source_row_sha256=r["_row_sha256"]))
        stats["remake_"+status]+=1
    for i,r in enumerate(npc_rows):
        for k,name in (("34EB5DC3","Color1"),("265EF22D","Color2")):
            v=int(r["hash_"+k]);match=color_ids.get(v)
            status="numeric_id_candidate" if match else "unresolved"
            npc_colors.append(dict(source_index=i,res_name=r["hash_48EF0398"],field_crc32=k,field_name=name,raw_value=v,domain_id=match["domain_id"] if match else None,label=match["label"] if match else None,label_zh=match["label_zh"] if match else None,status=status,source_row_sha256=r["_row_sha256"]))
            stats["npc_color_"+status]+=1
    for rid,r in sorted(remake_ids.items()):
        for channel,keys in (("body",RAW_A),("fabric",RAW_B)):
            for index in range(8):
                a,b=keys[2*index:2*index+2]
                va,vb=int(r["hash_"+a]),int(r["hash_"+b])
                channels.append(dict(remake_id=rid,selector=channel,selector_index=index,channel_a_crc32=a,channel_b_crc32=b,channel_a=va,channel_b=vb,source_row_sha256=r["_row_sha256"],evidence="historical_native_selector_pair",runtime_legal=None))
    for n,conf in (("ItemParam",ic),("NmlNpcParam",nc)):
        meta,rs,raw=table(n)
        for f in conf["fields"]:
            if f["source_table"]!=n or f.get("original_name"):continue
            off,w=f["offset"],f["width_hint"]
            values=Counter()
            for r in rs:
                start=int(r["_row_offset_raw"])+off
                v=raw[start:start+w].hex()
                values[v]+=1
            for v,count in sorted(values.items()):
                profile.append(dict(source_table=n,field_crc32=f["crc32"],offset=off,width_hint=w,raw_hex=v,occurrences=count,distinct_values=len(values),name_candidate="NpcReleaseType" if n=="NmlNpcParam" and f["crc32"]=="1C57897D" else None,hashed_string_candidate="NpcReleaseType u32" if n=="NmlNpcParam" and f["crc32"]=="1C57897D" else None,evidence="raw_value_profile_not_semantic_proof"))
            stats[n+"_unknown_fields"]+=1
    assert crc("NpcReleaseType u32")==0x1C57897D
    cm=json.loads((catalog.parent/"catalog-manifest.json").read_text("utf-8"))
    if cm["version"]!=version or cm["artifacts"].get(catalog.name)!=sha256(catalog):raise ValueError("catalog provenance")
    with sqlite3.connect(catalog.as_uri()+"?mode=ro",uri=True) as cat:
        source_hashes=dict(cat.execute("SELECT path,sha256 FROM sources"))
        for rel,hashval in source_hashes.items():
            if sha256(root/rel)!=hashval:raise ValueError("catalog source drift")
        texts=[]
        for l,m,i,k,r,p,e in cat.execute("SELECT locale,member,text_index,label,text_raw,text_plain,malformed_controls FROM msbt WHERE member IN ('STR_ItemColor.msbt','STR_Common_Color.msbt','STR_Common_Color_SetClothes.msbt','Sp/STR_FashionTheme.msbt','Sp/STR_Favorite.msbt') OR member LIKE 'Remake/%' OR member LIKE 'Outfit/GroupColor/%' ORDER BY locale,member,text_index"):
            texts.append(dict(locale=l,member=m,text_index=i,label=k,text_raw=r,text_plain=p,malformed_controls=e,archive_sha256=source_hashes["Message/String_"+l+".sarc.zs"]))
    out.mkdir(parents=True,exist_ok=False);tables={}
    db=sqlite3.connect(out/"native_enum_metadata.sqlite3")
    try:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
          ("enum_domain_rows",fields(("domain_table","原版枚举表"),("source_row","原版行索引"),("domain_id","原版枚举 ID"),("label","原版枚举标签"),("label_crc32","标签 CRC32"),("label_zh","中文说明（人工译名）"),("source_row_sha256","原版行 SHA-256")),all_domains,["domain_table","source_row"]),
          ("item_enum_links",fields(("item_id","道具 ID"),("field_crc32","原版字段 CRC32"),("field_name","原版字段名"),("value_crc32","原版枚举值 CRC32"),("domain_table","限定枚举域"),("label","匹配的原版标签"),("domain_id","原版枚举 ID"),("label_zh","中文说明"),("status","关联证据"),("source_row_sha256","原版行 SHA-256")),joins,["item_id","field_crc32"]),
          ("npc_color_candidates",fields(("source_index","村民原版行索引"),("res_name","原版资源名"),("field_crc32","字段 CRC32"),("field_name","字段名"),("raw_value","原版数值"),("domain_id","颜色 ID 候选"),("label","颜色标签候选"),("label_zh","颜色中文候选"),("status","关联证据（不证明偏好语义）"),("source_row_sha256","原版行 SHA-256")),npc_colors,["source_index","field_crc32"]),
          ("item_remake_links",fields(("item_id","道具 ID"),("remake_id_raw_s16","原版改造 ID 有符号值"),("remake_source_row","改造表关联行"),("status","关联状态"),("source_row_sha256","原版行 SHA-256")),remakes,["item_id"]),
          ("remake_selector_channels",fields(("remake_id","改造 ID"),("selector","选择器通道"),("selector_index","候选索引"),("channel_a_crc32","通道 A 字段 CRC32"),("channel_b_crc32","通道 B 字段 CRC32"),("channel_a","通道 A 原始数值"),("channel_b","通道 B 原始数值"),("source_row_sha256","原版行 SHA-256"),("evidence","历史原版读取证据"),("runtime_legal","组合是否合法（未知）")),channels,["remake_id","selector","selector_index"]),
          ("unknown_field_values",fields(("source_table","原版表"),("field_crc32","原版字段 CRC32"),("offset","字节偏移"),("width_hint","字段区段宽度"),("raw_hex","原版字段完整字节"),("occurrences","出现次数"),("distinct_values","不同值数"),("name_candidate","字段名称候选"),("hashed_string_candidate","CRC 输入候选"),("evidence","证据等级")),profile,["source_table","field_crc32","raw_hex"]),
          ("original_localized_text",fields(("locale","地区语言"),("member","原版 MSBT 路径"),("text_index","文本索引"),("label","文本标签"),("text_raw","原版解析文本"),("text_plain","可读文本"),("malformed_controls","控制码异常数"),("archive_sha256","原版语言包 SHA-256")),texts,["locale","member","text_index"])]
        for name,defs,rows,pk in specs:
            x=export(db,out,name,defs,rows,pk);tables[name]={"rows":x["rows"],"columns":x["columns"]}
        system=fields(("table_name","数据表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(system)))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("integrity")
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(j)) for t,i,k,z,j in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
        (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    finally:db.close()
    report=dict(schema="acnh-native-enum-metadata-v1",version=version,tables=tables,counts=dict(stats),source_sha256={n:hashlib.sha256(raw).hexdigest() for n,(m,rs,raw) in sources.items()},notes_zh="道具限定域 CRC 关联不等同于运行时功能；NPC 颜色数字 ID 仅候选；原版多语言文本不强行绑定；改造选择器保留全部 8 槽，不推断实际合法组合；NpcReleaseType 为 CRC 候选，未提升正式实名。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("old-romfs","new-romfs","catalog","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--version",required=True);a=p.parse_args()
    print(compact(build(a.old_romfs,a.new_romfs,a.catalog,a.out,a.version)))
if __name__=="__main__":main()
