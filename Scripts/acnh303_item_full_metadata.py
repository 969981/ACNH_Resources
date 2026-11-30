#!/usr/bin/env python3
"""Export all native item metadata, 14-locale names, original bytes and size candidates."""
import argparse, csv, gzip, hashlib, json, re, sqlite3, struct, tempfile, zlib
from collections import Counter
from pathlib import Path
from acnh303_item_capability_core import load_table, rule_record, item_record, kind_crc_index, FLAGS

LOCALES="CNzh TWzh JPja KRko USen EUen USes EUes USfr EUfr EUde EUit EUnl EUru".split()
NCA="e10617820db06889e1638499478da0de_NCA/1"
def rows(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))
def crc(v):
    return zlib.crc32(v.encode("utf-8")) & 0xffffffff
def hx(n,w=4):
    return f"0x{n:0{w}X}"
def unique(records, key):
    result={key(r):r for r in records}
    if len(result)!=len(records): raise ValueError("duplicate index")
    return result
def load_names(path):
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        result={}
        for i,loc,name,status,member,label in db.execute("SELECT item_id,locale,display_name,association_status,source_member,source_label FROM item_locale"):
            key=(i,loc)
            if key in result: raise ValueError(key)
            result[key]={"name":name,"status":status,"member":member,"label":label}
        return result
def main(root,out,baseline):
    root=root.resolve();out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    dec=root/"UnPack/1/Bcsv"
    idf="hash_54706054"; label="hash_87BF00E8"
    from acnh303_item_capability_core import flag_hash
    kr,_=load_table(root,"ItemKind",189,152,{idf:2,label:"text","hash_036E8EBE":"text","hash_4C9BA961":2,**{flag_hash(n):1 for n in FLAGS}})
    ir,_=load_table(root,"ItemParam",11178,548,{idf:2,"hash_FC275E86":"text","hash_3FEBC642":"text","hash_5270EB75":4,"hash_718B024D":4})
    kinds={r[label]:rule_record(r) for r in kr}; kidx=kind_crc_index(kinds)
    sr,_=load_table(root,"ItemSize",28,80,{idf:2,label:"text","hash_16B8F524":1,"hash_BCB13DAF":1})
    sz=unique(sr,lambda r:crc(r[label]))
    icon_rows,_=load_table(root,"ItemMenuIcon",618,136,{idf:2,label:"text"})
    icons=unique(icon_rows,lambda r:crc(r[label]))
    fields=json.loads((dec/"ItemParam.json").read_text("utf-8"))["columns"]
    assert len(fields)==107
    raw=(root/NCA/"Bcsv/ItemParam.bcsv").read_bytes()
    counts=Counter(); kinds_used=Counter(); names_status=Counter()
    with tempfile.TemporaryDirectory() as tmp:
        if baseline.suffix==".zst":
            import zstandard
            local=Path(tmp)/"names.sqlite3"
            with baseline.open("rb") as f,local.open("wb") as g:
                zstandard.ZstdDecompressor().copy_stream(f,g)
        else: local=baseline.resolve()
        names=load_names(local)
    ids={int(r[idf]) for r in ir}
    assert len(ids)==11178 and set(names)=={(i,l) for i in ids for l in LOCALES}
    with (out/"items_complete.csv").open("w",encoding="utf-8-sig",newline="") as fc, gzip.open(out/"items_raw107_and_names.jsonl.gz","wt",encoding="utf-8") as fj:
        columns=["item_id","item_id_hex","id_le_hex","internal_name","original_kind","base_kind","native_kind_id","native_kind_id_hex","kind_crc32_hex","size_label","native_size_id","native_size_id_hex","size_crc32_hex","width_tiles","depth_or_height_tiles","surface","menu_icon_label","native_menu_icon_id","menu_icon_crc32_hex","stack_raw_s16","stack_candidate","quantity_model","nominal_amount","nominal_unit","price_raw_u32","price_raw_s32","source_row_offset","source_row_sha256"]+list(FLAGS)+["name_"+l for l in LOCALES]+["name_status_"+l for l in LOCALES]
        w=csv.DictWriter(fc,fieldnames=columns);w.writeheader()
        for r in sorted(ir,key=lambda r:int(r[idf])):
            x=item_record(r,kinds,kidx); i=x["item_id"]; k=kinds[x["base_kind"]]; kinds_used[x["base_kind"]]+=1
            off=int(r["_row_offset_raw"]); b=raw[off:off+548]
            sc=int.from_bytes(b[200:204],"little"); ic=int.from_bytes(b[132:136],"little")
            s=sz.get(sc); icon=icons.get(ic); counts["size_matched" if s else "size_unresolved"]+=1; counts["icon_matched" if icon else "icon_unresolved"]+=1
            surface=None
            if s: surface=s[label].rsplit("_",1)[-1] if s[label].endswith(("_Wall","_Rug","_Pillar")) else "Floor"
            record={"item_id":i,"item_id_hex":hx(i),"id_le_hex":struct.pack("<H",i).hex().upper(),"internal_name":x["internal_name"],"original_kind":x["original_kind"],"base_kind":x["base_kind"],"native_kind_id":k["kind_id"],"native_kind_id_hex":hx(k["kind_id"]),"kind_crc32_hex":hx(x["kind_label_crc32"],8),"size_label":s[label] if s else None,"native_size_id":int(s[idf]) if s else None,"native_size_id_hex":hx(int(s[idf])) if s else None,"size_crc32_hex":hx(sc,8),"width_tiles":int(s["hash_16B8F524"])/2 if s else None,"depth_or_height_tiles":int(s["hash_BCB13DAF"])/2 if s else None,"surface":surface,"menu_icon_label":icon[label] if icon else None,"native_menu_icon_id":int(icon[idf]) if icon else None,"menu_icon_crc32_hex":hx(ic,8),"stack_raw_s16":x["max_stack_raw_s16"],"stack_candidate":x["max_stack_candidate"],"quantity_model":x["quantity_model"],"nominal_amount":x["nominal_amount"],"nominal_unit":x["nominal_unit"],"price_raw_u32":int(r["hash_718B024D"]),"price_raw_s32":int.from_bytes(b[240:244],"little",signed=True),"source_row_offset":off,"source_row_sha256":hashlib.sha256(b).hexdigest(),**x["static_flags"]}
            lang={l:names[i,l] for l in LOCALES}
            for l,n in lang.items():
                record["name_"+l]=n["name"];record["name_status_"+l]=n["status"];names_status[str(n["status"])]+=1
            w.writerow(record)
            fj.write(json.dumps({"item":record,"names":lang,"raw_row_hex":b.hex(),"raw_field_hex":{c["name"]:b[c["offset"]:c["offset"]+c["width_hint"]].hex() for c in fields},"raw_values":{c["name"]:r[c["name"]] for c in fields}},ensure_ascii=False)+"\n")
    report={"schema":"acnh-item-resource-core-v1","item_count":len(ids),"native_kind_count":len(kinds),"used_kind_count":len(kinds_used),"native_size_count":len(sz),"native_icon_count":len(icons),"name_slots":len(names),"name_status":dict(names_status),"matches":dict(counts),"category_counts":dict(kinds_used),"runtime_verified":False,"note":"size and icon join by native label CRC32; unknowns stay null; sizes are nominal not collision shapes"}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--baseline",type=Path,default=Path("assets/evidence/rom-database/r82-acnh303-villager-provenance.sqlite3.zst"))
    a=p.parse_args();main(a.root,a.out,a.baseline)
