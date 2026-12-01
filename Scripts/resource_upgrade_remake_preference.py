#!/usr/bin/env python3
"""Static remake counts and scoped original locale-name candidates; no runtime authorization."""
import argparse,hashlib,json,re,sqlite3
from collections import Counter,defaultdict
from pathlib import Path
from resource_upgrade_item_metadata import load
from resource_upgrade_enum_metadata import COLOR_ZH,fields
from resource_upgrade_full_metadata import export,compact
from resource_upgrade_inventory import sha256

BODY="Remake/STR_Remake_BodyColor.msbt"
FABRIC="Remake/STR_Remake_FabricColor.msbt"
ID="hash_54706054"
COUNT_FIELDS={"body":"B0304B0D","fabric":"0CB402A3"}
COLOR_MEMBERS=("STR_ItemColor.msbt","STR_Common_Color.msbt","STR_Common_Color_SetClothes.msbt")
def count(raw):
    n=raw&255
    signed=n if n<128 else n-256
    result=signed+1 if signed<8 else 0
    if not 0<=result<=8:raise ValueError("unknown selector count byte")
    return n,signed,result

def build(old,root,catalog,out,version):
    old,root,catalog,out=(p.resolve() for p in (old,root,catalog,out))
    if any(out.is_relative_to(p) or p.is_relative_to(out) for p in (old,root,catalog)):
        raise ValueError("output overlap")
    assert [count(n)[2] for n in (255,0,1,7,8)]==[0,1,2,8,0]
    loaded={n:load(old,root,n) for n in ("ItemParam","ItemRemake","ItemColor","NmlNpcParam","ItemRemakeCommonPattern","ItemRemakeCommonPatternCategory")}
    items=loaded["ItemParam"][1];rr=loaded["ItemRemake"][1];cr=loaded["ItemColor"][1];np=loaded["NmlNpcParam"][1]
    parents=defaultdict(list)
    for r in items:
        rid=int(r["hash_CB5EB33F"])
        if rid<32768:parents[rid].append(int(r[ID]))
    assert len({int(r[ID]) for r in rr})==len(rr)
    cm=json.loads((catalog.parent/"catalog-manifest.json").read_text("utf-8"))
    if cm["version"]!=version or cm["artifacts"].get(catalog.name)!=sha256(catalog):raise ValueError("catalog provenance")
    locales=cm["locales"]
    if len(locales)!=14 or len(set(locales))!=14:raise ValueError("locale coverage")
    text=defaultdict(dict)
    with sqlite3.connect(catalog.as_uri()+"?mode=ro",uri=True) as cat:
        for rel,d in cat.execute("SELECT path,sha256 FROM sources"):
            if sha256(root/rel)!=d:raise ValueError("catalog source drift")
        for l,m,k,i,p,e in cat.execute("SELECT locale,member,label,text_index,text_plain,malformed_controls FROM msbt WHERE member IN (?,?,?,?,?,?,?)",(BODY,FABRIC,*COLOR_MEMBERS,"Sp/STR_FashionTheme.msbt","Sp/STR_Favorite.msbt")):
            if k is None:raise ValueError("unlabelled source text")
            if l in text[m,k]:raise ValueError("duplicate locale label")
            text[m,k][l]=(i,p,e)
    lookup=defaultdict(list)
    for m,k in text:
        if m in (BODY,FABRIC) and set(text[m,k])!=set(locales):raise ValueError("remake locale key parity drift")
        match=re.fullmatch(r"(.+)_(\d{5})_(\d+)",k)
        if match and m in (BODY,FABRIC):
            lookup[m,int(match[2]),int(match[3])].append(k)
    profiles=[];slots=[];links=[];localized=[];coverage=Counter();used=defaultdict(set)
    for r in rr:
        rid=int(r[ID]);reverse=int(r["hash_FD9AF1E1"])
        a,b=(count(int(r["hash_"+COUNT_FIELDS[s]])) for s in ("body","fabric"))
        profiles.append(dict(remake_id=rid,source_row=int(r["_row_index"]),reverse_item_id_candidate=reverse,body_raw_u8=a[0],body_raw_s8=a[1],body_count=a[2],fabric_raw_u8=b[0],fabric_raw_s8=b[1],fabric_count=b[2],source_row_sha256=r["_row_sha256"],evidence="historical_3_0_3_native_count_reader",runtime_verified=0))
        for selector,n,member in (("body",a[2],BODY),("fabric",b[2],FABRIC)):
            for idx in range(n):
                matches=defaultdict(set)
                for item,basis in [(reverse,"reverse_item_id_candidate")]+[(p,"parent_item_id") for p in parents[rid]]:
                    for label in lookup[member,item,idx]:matches[label].add(basis)
                reverse_hits=[k for k,v in matches.items() if "reverse_item_id_candidate" in v]
                coverage[selector+"_reverse_"+("unique" if len(reverse_hits)==1 else "ambiguous" if reverse_hits else "missing")]+=1
                status="unique_candidate" if len(matches)==1 else "ambiguous" if matches else "missing"
                coverage[selector+"_"+status]+=1
                slots.append(dict(remake_id=rid,selector=selector,selector_index=idx,member=member,candidate_count=len(matches),status=status,unique_label_candidate=next(iter(matches)) if len(matches)==1 else None,source_row_sha256=r["_row_sha256"]))
                for label,basis in sorted(matches.items()):
                    used[selector].add(label)
                    links.append(dict(remake_id=rid,selector=selector,selector_index=idx,member=member,label=label,basis="+".join(sorted(basis)),runtime_verified=0))
                    for l in locales:
                        i,p,e=text[member,label][l]
                        localized.append(dict(remake_id=rid,selector=selector,selector_index=idx,member=member,label=label,locale=l,text_index=i,name=p if not e else None,status="label_candidate" if not e else "malformed_controls"))
    color_order={i:r for i,r in enumerate(cr)}
    color_ids={int(r[ID]):r for r in cr}
    if len(color_ids)!=len(cr):raise ValueError("duplicate ItemColor ID")
    npc=[];style=[];color_text=[]
    for i,r in enumerate(np):
        for fieldcode in ("34EB5DC3","265EF22D"):
            v=int(r["hash_"+fieldcode])
            for basis,idx in (("itemcolor_id",color_ids),("itemcolor_row_index",color_order)):
                match=idx.get(v);label=match["hash_87BF00E8"] if match else None
                npc.append(dict(source_index=i,res_name=r["hash_48EF0398"],field_crc32=fieldcode,raw_value=v,mapping_basis=basis,color_id=int(match[ID]) if match else None,label=label,label_zh=COLOR_ZH.get(label),status="candidate_only",source_row_sha256=r["_row_sha256"]))
        style.append(dict(source_index=i,res_name=r["hash_48EF0398"],field_5EF86F1F=int(r["hash_5EF86F1F"]),field_195815CF=int(r["hash_195815CF"]),source_row_sha256=r["_row_sha256"],status="six_value_fields_semantics_unknown"))
    for row,r in enumerate(cr):
        ident=int(r[ID]);label=r["hash_87BF00E8"]
        for member in COLOR_MEMBERS:
            for (m,k),values in text.items():
                if m!=member:continue
                bases=[]
                if k==label:bases.append("exact_label")
                if k.isdecimal() and int(k)==ident:bases.append("numeric_id_candidate")
                if k.isdecimal() and int(k)==row:bases.append("numeric_row_candidate")
                if not bases:continue
                for l in locales:
                    if l not in values:continue
                    i,p,e=values[l]
                    color_text.append(dict(color_id=ident,source_row=row,color_label=label,member=m,label=k,locale=l,text_index=i,text=p if not e else None,basis="+".join(bases),status="candidate_only"))
    # Reuse ADB-130/132/133 exact common-pattern joins; do not expand legal SKU combinations.
    import zlib
    crc=lambda s:zlib.crc32(s.encode("utf-8"))&0xffffffff
    colors_crc={crc(r["hash_87BF00E8"]):r for r in cr}
    category_rows=loaded["ItemRemakeCommonPatternCategory"][1]
    categories={crc(r["hash_87BF00E8"]):r for r in category_rows}
    if len(categories)!=len(category_rows) or len(colors_crc)!=len(cr):raise ValueError("domain collision")
    pattern_rows=[];category_out=[];pattern_text=[]
    for r in category_rows:
        category_out.append(dict(category_id=int(r[ID]),label=r["hash_87BF00E8"],label_crc32=crc(r["hash_87BF00E8"]),source_row=int(r["_row_index"]),raw_values_json=compact(r),source_row_sha256=r["_row_sha256"]))
    for r in loaded["ItemRemakeCommonPattern"][1]:
        i=int(r[ID])
        if i!=int(r["_row_index"]) or i!=int(r["hash_8FB1ED85"]):raise ValueError("pattern index drift")
        cat=categories[int(r["hash_90466AFD"])]
        a=colors_crc[int(r["hash_A6B1A7FD"])];b=colors_crc[int(r["hash_B7CCCD84"])]
        pattern_rows.append(dict(pattern_id=i,category_id=int(cat[ID]),category_label=cat["hash_87BF00E8"],resource_name=r["hash_5AEBBFB5"],color1_id=int(a[ID]),color1_label=a["hash_87BF00E8"],color2_id=int(b[ID]),color2_label=b["hash_87BF00E8"],source_row_sha256=r["_row_sha256"],raw_values_json=compact(r),runtime_verified=0))
    if len({r["resource_name"] for r in pattern_rows})!=len(pattern_rows):raise ValueError("duplicate pattern resource")
    with sqlite3.connect(catalog.as_uri()+"?mode=ro",uri=True) as cat:
        for l,m,k,i,v,e in cat.execute("SELECT locale,member,label,text_index,text_plain,malformed_controls FROM msbt WHERE member IN ('Remake/STR_Remake_CmnFabricCategory.msbt','Remake/STR_Remake_FabricColorCommon.msbt','Remake/STR_Remake_PartsCommon.msbt','Remake/STR_Remake_BodyColorCommon.msbt') ORDER BY locale,member,text_index"):
            pattern_text.append(dict(locale=l,member=m,label=k,text_index=i,text=v,malformed_controls=e))
    out.mkdir(parents=True,exist_ok=False);tables={}
    with sqlite3.connect(out/"remake_preference.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        sha=("source_row_sha256","原版行 SHA-256")
        specs=[
        ("remake_selector_profiles",fields(("remake_id","原版改造 ID"),("source_row","原版行索引"),("reverse_item_id_candidate","反向道具 ID 候选"),("body_raw_u8","Body 原始低字节"),("body_raw_s8","Body 有符号低字节"),("body_count","Body 静态有效槽数"),("fabric_raw_u8","Fabric 原始低字节"),("fabric_raw_s8","Fabric 有符号低字节"),("fabric_count","Fabric 静态有效槽数"),sha,("evidence","历史原版函数证据"),("runtime_verified","是否实机验证")),profiles,["remake_id"]),
        ("remake_active_slots",fields(("remake_id","改造 ID"),("selector","选择器类型"),("selector_index","静态有效槽索引"),("member","原版 MSBT 路径"),("candidate_count","名称候选数量"),("status","关联状态"),("unique_label_candidate","唯一标签候选"),sha),slots,["remake_id","selector","selector_index"]),
        ("remake_name_candidates",fields(("remake_id","改造 ID"),("selector","选择器类型"),("selector_index","槽索引"),("member","原版 MSBT 路径"),("label","原版标签"),("basis","匹配依据"),("runtime_verified","运行时是否验证")),links,["remake_id","selector","selector_index","member","label"]),
        ("remake_localized_candidates",fields(("remake_id","改造 ID"),("selector","选择器类型"),("selector_index","槽索引"),("member","原版 MSBT 路径"),("label","原版标签"),("locale","地区语言"),("text_index","原版文本索引"),("name","原版改造名称候选"),("status","关联证据")),localized,["remake_id","selector","selector_index","member","label","locale"]),
        ("npc_color_mapping_candidates",fields(("source_index","村民原版行"),("res_name","原版资源名"),("field_crc32","原版字段 CRC32"),("raw_value","颜色原始值"),("mapping_basis","候选编号域"),("color_id","原版颜色 ID"),("label","原版颜色标签候选"),("label_zh","中文译名候选"),("status","关联状态"),sha),npc,["source_index","field_crc32","mapping_basis"]),
        ("npc_six_value_fields",fields(("source_index","村民原版行"),("res_name","原版资源名"),("field_5EF86F1F","未知字段 5EF86F1F 原值"),("field_195815CF","未知字段 195815CF 原值"),sha,("status","语义待恢复")),style,["source_index"]),
        ("color_localized_candidates",fields(("color_id","原版颜色 ID"),("source_row","颜色原版行"),("color_label","原版颜色标签"),("member","原版 MSBT 路径"),("label","文本标签"),("locale","地区语言"),("text_index","原版文本索引"),("text","游戏内颜色文本候选"),("basis","候选匹配依据"),("status","关联状态")),color_text,["color_id","member","label","locale"])]
        specs.extend([
        ("common_pattern_categories",fields(("category_id","原版图案分类 ID"),("label","原版分类标签"),("label_crc32","标签 CRC32"),("source_row","原版行索引"),("raw_values_json","原版解析字段值"),("source_row_sha256","原版行 SHA-256")),category_out,["category_id"]),
        ("common_patterns",fields(("pattern_id","原版通用布料图案 ID"),("category_id","原版分类 ID"),("category_label","原版分类标签"),("resource_name","原版模型资源名"),("color1_id","颜色一原版 ID"),("color1_label","颜色一原版标签"),("color2_id","颜色二原版 ID"),("color2_label","颜色二原版标签"),("source_row_sha256","原版行 SHA-256"),("raw_values_json","原版解析字段值"),("runtime_verified","实机可选性是否验证")),pattern_rows,["pattern_id"]),
        ("common_pattern_original_text",fields(("locale","地区语言"),("member","原版 MSBT 路径"),("label","原版文本标签"),("text_index","原版文本索引"),("text","原版显示文本"),("malformed_controls","控制码异常数量")),pattern_text,["locale","member","text_index"])])
        for name,defs,rows,pk in specs:
            x=export(db,out,name,defs,rows,pk);tables[name]={"rows":x["rows"],"columns":x["columns"]}
        system=fields(("table_name","数据表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(system)))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("integrity")
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(j)) for t,i,k,z,j in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
        (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-remake-preference-v1",version=version,tables=tables,body_count=sum(p["body_count"] for p in profiles),fabric_count=sum(p["fabric_count"] for p in profiles),body_distribution=dict(Counter(p["body_count"] for p in profiles)),fabric_distribution=dict(Counter(p["fabric_count"] for p in profiles)),coverage=dict(coverage),distinct_candidate_labels={k:len(v) for k,v in used.items()},source_sha256={k:hashlib.sha256(v[2]).hexdigest() for k,v in loaded.items()},notes_zh="历史 3.0.3 读取公式仅为静态成功路径；新版本运行时未验证。多语言名称使用 ID 后缀候选，不证明显示选择。NPC 颜色同时保存 ID/行序映射，不推断偏好。六值域仍未知。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("old-romfs","new-romfs","catalog","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--version",required=True);a=p.parse_args();print(compact(build(a.old_romfs,a.new_romfs,a.catalog,a.out,a.version)))
if __name__=="__main__":main()
