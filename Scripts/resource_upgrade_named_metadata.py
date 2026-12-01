#!/usr/bin/env python3
"""Typed original field exports and native DIY material relations; no inferred runtime values."""
import argparse,hashlib,json,math,sqlite3,struct,zlib
from collections import Counter
from pathlib import Path
from resource_upgrade_full_metadata import check_db,export,field,compact,AUX
from resource_upgrade_item_metadata import CONFIG as ITEM_CONFIG
from resource_upgrade_villager_metadata import CONFIG as NPC_CONFIG
from resource_upgrade_inventory import sha256

def typed(f,b):
    typ=f.get("original_type")
    if not typ or f.get("span_status")=="different_preserve_full_span":return b.hex()
    if typ=="hshCstringRef" and len(b)==4:return int.from_bytes(b,"little")
    if typ.startswith("string") and typ[6:].isdigit() and int(typ[6:])==len(b):
        try:return b.split(b"\x00",1)[0].decode("utf-8")
        except UnicodeDecodeError:return "hex:"+b.hex()
    if typ=="f32" and len(b)==4:
        v=struct.unpack("<f",b)[0];return v if math.isfinite(v) else "hex:"+b.hex()
    if typ in ("u8","s8","u16","s16","u32","s32","u64","s64") and int(typ[1:])==len(b)*8:
        n=int.from_bytes(b,"little",signed=typ[0]=="s")
        return n if -(2**63)<=n<2**63 else str(n)
    return b.hex()

def fields(conf,table):
    fs=[x for x in conf["fields"] if x["source_table"]==table]
    for f in fs:
        if f.get("original_name"):
            s=f.get("hashed_string")
            if not s or zlib.crc32(s.encode("utf-8"))&0xffffffff!=int(f["crc32"],16):
                raise ValueError("CRC name mismatch "+table+" "+f["crc32"])
    return fs

def named(db,src,out,table,fs):
    names=[f.get("original_name") or f["raw_field"] for f in fs]
    defs=[field(n,f["description_zh"],crc32=f["crc32"],original_type=f.get("original_type"),offset=f["offset"],width_hint=f["width_hint"],evidence=f["evidence"],hashed_string=f.get("hashed_string"),name_source=f.get("name_source"),span_status=f.get("span_status")) for n,f in zip(names,fs)]
    def records():
        for i,j,b in src.execute("SELECT row_index,values_json,raw_row FROM native_table_row WHERE source_table=? ORDER BY row_index",(table,)):
            r=json.loads(j)
            if int(r["_row_index"])!=i or any(f["offset"]+f["width_hint"]>len(b) for f in fs):raise ValueError("invalid source row")
            yield {"row_index":i,"row_offset":int(r["_row_offset_raw"]),"row_sha256":hashlib.sha256(b).hexdigest(),"raw_row_hex":b.hex(),**{n:typed(f,b[f["offset"]:f["offset"]+f["width_hint"]]) for n,f in zip(names,fs)}}
    return export(db,out,table+"_named",AUX+defs,records(),["row_index"])

def build(item,npc,out,version):
    item,npc,out=(p.resolve() for p in (item,npc,out))
    if any(out.is_relative_to(p.parent) or p.is_relative_to(out) for p in (item,npc)):raise ValueError("output overlap")
    ic=json.loads(ITEM_CONFIG.read_text("utf-8"));nc=json.loads(NPC_CONFIG.read_text("utf-8"))
    out.mkdir(parents=True,exist_ok=False)
    i,im=check_db(item,version);n,nm=check_db(npc,version)
    db=sqlite3.connect(out/"named_metadata.sqlite3")
    tables={};counts=Counter()
    try:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        for src,conf,table in ((i,ic,"ItemParam"),(i,ic,"RecipeCraftParam"),(n,nc,"NmlNpcParam"),(n,nc,"SpNpcParam")):
            fs=fields(conf,table)
            tables[table+"_named"]=named(db,src,out,table,fs)
            counts[table+"_named_fields"]=sum(bool(f.get("original_name")) for f in fs)
            counts[table+"_unknown_fields"]=sum(not f.get("original_name") for f in fs)
        item_ids={r[0] for r in i.execute("SELECT item_id FROM item_metadata")}
        source_names={(uid,l):(name,status) for uid,l,name,status in i.execute("SELECT item_id,locale,name,status FROM item_name")}
        locales=im["locales"]
        rs=[];ms=[];slots=[]
        recipe_ids=set()
        for rid,output,*vals in db.execute("SELECT UniqueID,Item,"+",".join("Material"+str(x)+",Amount"+str(x) for x in range(1,7))+",row_index,row_offset,row_sha256 FROM RecipeCraftParam_named ORDER BY row_index"):
            if rid in recipe_ids:raise ValueError("duplicate recipe ID")
            recipe_ids.add(rid)
            if output not in item_ids:raise ValueError("unknown recipe output item ID")
            ix,off,digest=vals[-3:];active=0
            for pos in range(6):
                material,quantity=vals[2*pos:2*pos+2]
                if material==65534 and quantity==0:status="empty"
                elif material in item_ids and quantity>0:status="material";active+=1
                else:raise ValueError("unresolved recipe slot "+str((rid,pos,material,quantity)))
                r=dict(recipe_id=rid,slot=pos+1,material_item_id=material,quantity=quantity,status=status,source_row=ix,source_offset=off,source_row_sha256=digest)
                slots.append(r)
                if status=="material":
                    ms.append({**r,"output_item_id":output})
            rs.append(dict(recipe_id=rid,output_item_id=output,material_slot_count=active,source_row=ix,source_offset=off,source_row_sha256=digest,output_quantity=None))
        common=[field("source_row","原版配方行索引"),field("source_offset","原版配方记录偏移"),field("source_row_sha256","原版配方记录 SHA-256")]
        outdefs=[field("recipe_id","原版配方 ID"),field("output_item_id","产出道具 ID"),field("material_slot_count","有效材料槽数量"),*common,field("output_quantity","实际产出数量（未验证）")]
        slotdefs=[field("recipe_id","原版配方 ID"),field("slot","原版材料槽序号 1–6"),field("material_item_id","原版材料道具 ID（空槽 65534）"),field("quantity","原版材料数量"),field("status","材料槽状态"),*common]
        tables["recipe_outputs"]=export(db,out,"recipe_outputs",outdefs,rs,["recipe_id"])
        tables["recipe_slots"]=export(db,out,"recipe_slots",slotdefs,slots,["recipe_id","slot"])
        tables["recipe_ingredients"]=export(db,out,"recipe_ingredients",slotdefs+[field("output_item_id","产出道具 ID")],ms,["recipe_id","slot"])
        # Actual game item names, not a translation of recipe fields.
        used={r["output_item_id"] for r in rs}|{r["material_item_id"] for r in ms}
        labels=[field("item_id","原版道具 ID"),field("locale","地区语言"),field("name","原版道具显示名称"),field("status","名称关联证据")]
        tables["recipe_item_names"]=export(db,out,"recipe_item_names",labels,(dict(item_id=uid,locale=l,name=source_names[uid,l][0],status=source_names[uid,l][1]) for uid in sorted(used) for l in locales),["item_id","locale"])
        counts.update(recipes=len(rs),material_slots=len(ms),empty_slots=len(slots)-len(ms))
        system=[("table_name","数据表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","中文说明"),("definition_json","字段定义 JSON")]
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",j,k,z,compact(field(k,z))) for j,(k,z) in enumerate(system)))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("SQLite integrity")
        schema=[dict(table_name=t,ordinal=j,column_name=k,description_zh=z,definition=json.loads(d)) for t,j,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
        for t in tables:
            cols=[r[1] for r in db.execute('PRAGMA table_info("'+t+'")')]
            assert cols==[x["column_name"] for x in schema if x["table_name"]==t]
        (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    finally:db.close();i.close();n.close()
    report=dict(schema="acnh-named-metadata-v1",version=version,counts=dict(counts),tables={k:{"rows":v["rows"],"columns":v["columns"]} for k,v in tables.items()},notes_zh="实名由历史名称 CRC32 和原版字段偏移验证；跨度不符及未知字段保留完整 Hex；DIY 空槽原样保留，产出数量未知。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("item","npc","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--version",required=True);a=p.parse_args()
    print(compact(build(a.item,a.npc,a.out,a.version)))
if __name__=="__main__":main()
