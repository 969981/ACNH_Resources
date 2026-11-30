#!/usr/bin/env python3
"""Export original NPC localized text, with only exact, unique-label associations."""
import argparse,csv,json,sqlite3
from collections import Counter,defaultdict
from pathlib import Path
from resource_upgrade_inventory import sha256
from resource_upgrade_full_metadata import export,field,compact

TEXT="Npc/STR_NNpcPhrase.msbt"
SPECIAL="Npc/STR_SNpcName.msbt"

def build(catalog,out,version):
    catalog,out=catalog.resolve(),out.resolve()
    if out.is_relative_to(catalog.parent) or catalog.is_relative_to(out):
        raise ValueError("output must be separate from catalog")
    m=json.loads((catalog.parent/"catalog-manifest.json").read_text("utf-8"))
    if m["version"]!=version or m["artifacts"].get(catalog.name)!=sha256(catalog):
        raise ValueError("catalog hash/version mismatch")
    locales=m["locales"]
    if len(locales)!=14 or len(set(locales))!=14:raise ValueError("locale coverage")
    with sqlite3.connect(catalog.as_uri()+"?mode=ro",uri=True) as src:
        if src.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("catalog integrity")
        hashes=dict(src.execute("SELECT path,sha256 FROM sources"))
        rows=[]
        for l,member,idx,label,raw,plain,errors in src.execute("SELECT locale,member,text_index,label,text_raw,text_plain,malformed_controls FROM msbt WHERE member LIKE 'Npc/%' ORDER BY locale,member,text_index"):
            archive="Message/String_"+l+".sarc.zs"
            rows.append(dict(locale=l,member=member,text_index=idx,label=label,text_raw=raw,text_plain=plain,malformed_controls=errors,archive_path=archive,archive_sha256=hashes[archive]))
        npcs=list(src.execute("SELECT npc_type,source_index,res_name,npc_key FROM npc ORDER BY npc_type,source_index"))
    index=defaultdict(list)
    for r in rows:
        if r["label"] is not None:index[(r["locale"],r["member"],r["label"])].append(r)
    special_keys=Counter(r[2].removeprefix("NpcSp").lower() for r in npcs if r[0]=="special")
    links=[]
    for typ,i,res,key in npcs:
        member=TEXT if typ=="normal" else SPECIAL
        key=key if typ=="normal" else res.removeprefix("NpcSp").lower()
        for l in locales:
            matches=index.get((l,member,key),[])
            status="missing_exact_label";match=None
            if typ=="special" and special_keys[key]!=1:status="duplicate_resource_key_review"
            elif len(matches)>1:status="ambiguous_label"
            elif len(matches)==1:
                r=matches[0]
                if r["malformed_controls"]:status="malformed_controls"
                else:match=r;status="exact_label"
            links.append(dict(npc_type=typ,source_index=i,res_name=res,locale=l,text_role="default_catchphrase" if typ=="normal" else "special_name_candidate",text=match["text_plain"] if match else None,status=status,member=member,label=match["label"] if match else None,text_index=match["text_index"] if match else None))
    # Special-name exact key is a candidate, not a proven runtime display selection.
    for r in links:
        if r["npc_type"]=="special" and r["status"]=="exact_label":r["status"]="exact_label_candidate"
    out.mkdir(parents=True,exist_ok=False)
    defs=[field(k,z) for k,z in [("locale","原版地区语言"),("member","原版 MSBT 路径"),("text_index","原版文本索引"),("label","原版文本标签"),("text_raw","原版解析文本（含控制码）"),("text_plain","解析后的可读文本"),("malformed_controls","控制码解析异常计数"),("archive_path","原版语言包路径"),("archive_sha256","原版语言包 SHA-256")]]
    linkdefs=[field(k,z) for k,z in [("npc_type","NPC 类型"),("source_index","原版 NPC 行索引"),("res_name","原版资源名称"),("locale","地区语言"),("text_role","文本用途"),("text","原版关联文本"),("status","关联证据状态"),("member","原版 MSBT 路径"),("label","原版文本标签"),("text_index","原版文本索引")]]
    with sqlite3.connect(out/"npc_localized_text.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        a=export(db,out,"npc_original_text",defs,rows,["locale","member","text_index"])
        b=export(db,out,"npc_text_links",linkdefs,links,["npc_type","source_index","locale"])
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,k,z,compact(field(k,z))) for i,(k,z) in enumerate([("table_name","数据表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","字段中文说明"),("definition_json","字段定义 JSON")])))
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("output integrity")
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(j)) for t,i,k,z,j in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    counts=Counter(r["npc_type"]+"_"+r["status"] for r in links)
    report=dict(schema="acnh-npc-localized-text-v1",version=version,counts=dict(counts),original_text_rows=a["rows"],link_slots=b["rows"],member_counts=dict(Counter(r["member"] for r in rows)),notes_zh="仅导出原版文本，不翻译字段值；普通口头禅精确标签关联；特殊 NPC 名称为候选，重复资源名不猜测。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--version",required=True)
    a=p.parse_args();print(compact(build(a.catalog,a.out,a.version)))
if __name__=="__main__":main()
