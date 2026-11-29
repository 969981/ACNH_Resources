"""Audit raw BCSV references; do not infer runtime semantics from hashes."""
import argparse, collections, json, hashlib, zlib, csv
from pathlib import Path
from acnh303_item_capability_core import load_table, ID, NAME, KIND, NCA, DEC
def run(root,out):
    ir,ih=load_table(root,"ItemParam",11178,548,{ID:2,NAME:"text",KIND:"text","hash_CB5EB33F":2,"hash_7724BF93":4})
    rr,rh=load_table(root,"ItemRemake",1306,120,{ID:2,"hash_0CB402A3":2})
    target={int(x[ID]):x for x in rr}
    rows=[]
    missing=[]
    for x in ir:
        key=int(x["hash_CB5EB33F"])
        if key==65535:continue
        y=target.get(key)
        if y is None:missing.append({"item_id":int(x[ID]),"remake_id":key});continue
        raw=int(y["hash_0CB402A3"])
        low=raw&255
        signed=low if low<128 else low-256
        rows.append({"item_id":int(x[ID]),"internal_name":x[NAME],"original_kind":x[KIND],
            "remake_id":key,"remake_selector_raw_u16":raw,"selector_signed_low_byte":signed,
            "native_selector_candidate":signed+1 if signed<8 else 0,
            "source_item_sha256":x["_row_sha256"],"source_remake_sha256":y["_row_sha256"],
            "runtime_verified":False})
    hits=[]
    for p in sorted((root/"UnPack/1/Bcsv").glob("*.json")):
        try:m=json.loads(p.read_text("utf-8"))
        except (ValueError,UnicodeError):continue
        cols=[c for c in m.get("columns",[]) if c.get("crc32") in ("C89FB7AF","0CB402A3","CB5EB33F","42AD246A")]
        if cols or m.get("row_count")==162:
            hits.append({"table":p.stem,"row_count":m.get("row_count"),"columns":cols})
    # 01ADAB50 consumes a u16 at C89FB7AF; the inferred CSV width is
    # five bytes because it includes trailing padding, so read raw bytes.
    outfit,oh=load_table(root,"ItemOutfitInfo",162,148,{ID:2,"hash_87BF00E8":"text","hash_036E8EBE":"text"})
    raw=(root/NCA/"ItemOutfitInfo.bcsv").read_bytes()
    op=[]
    for x in outfit:
        off=int(x["_row_offset_raw"])+143
        b=raw[off:off+5]
        mask=int.from_bytes(b[:2],"little")
        decoded=x["hash_C89FB7AF"]
        # The generic CSV decoder treats these bytes as NUL-terminated text
        # when printable. Bytes after NUL are lost in CSV, not in original BCSV.
        if decoded.startswith("hex:"):
            assert bytes.fromhex(decoded[4:])==b
            csv_lossy=False
        else:
            assert b.split(bytes(1),1)[0].decode("utf-8")==decoded
            csv_lossy=decoded.encode("utf-8").ljust(5,bytes(1))!=b
        assert len(b)==5
        op.append({"row_index":int(x["_row_index"]),"outfit_id":int(x[ID]),
            "english":x["hash_87BF00E8"],"japanese":x["hash_036E8EBE"],
            "raw_u16":mask,"native_mask":mask&0xfffe,"raw_5_bytes":b.hex(),"csv_lossy":csv_lossy,
            "set_bits":[j for j in range(1,16) if mask&(1<<j)],
            "source_row_sha256":x["_row_sha256"],"runtime_verified":False})
    # 01A7AF84/88, 01A7B098 and 01A7B588 prove the 7724BF93 consumer.
    # Row order awaits independent ELF string-table comparison; join by unique label CRC.
    label_index={zlib.crc32(x["english"].encode("utf-8"))&0xffffffff:x for x in op}
    assert len(label_index)==162
    item_outfit=[]
    for x in ir:
        key=int(x["hash_7724BF93"])
        y=label_index[key]
        item_outfit.append({"item_id":int(x[ID]),"field_crc32":key,"outfit_id":y["outfit_id"],
            "bcsv_outfit_row_index":y["row_index"],"outfit_label":y["english"],"native_mask":y["native_mask"],
            "source_item_sha256":x["_row_sha256"],"source_outfit_sha256":y["source_row_sha256"],
            "evidence":"NATIVE_FIELD_AND_STATIC_CRC_JOIN","native_enum_order_verified":False,"runtime_verified":False})
    assert len(item_outfit)==11178
    # Original ELF six_type_b/six_type_a extracted by run 46223009595.
    type_labels=[("None","なし"),("Ftr","家具"),("Tool","道具"),("Smartphone","スマホ"),("Fence","柵"),("SettingLadder","設置ハシゴ")]
    types=[{"native_index":i,"english":en,"japanese":jp,
        "english_crc32":zlib.crc32(en.encode("utf-8"))&0xffffffff,
        "japanese_crc32":zlib.crc32(jp.encode("utf-8"))&0xffffffff,
        "runtime_verified":False} for i,(en,jp) in enumerate(type_labels)]
    by_crc={x["english_crc32"]:x for x in types}
    kinds,kh=load_table(root,"ItemKind",189,152,{ID:2,"hash_87BF00E8":"text","hash_6B749E8A":4})
    kind_types=[]
    for x in kinds:
        y=by_crc[int(x["hash_6B749E8A"])]
        kind_types.append({"kind_label":x["hash_87BF00E8"],"kind_id":int(x[ID]),
            "native_type_index":y["native_index"],"source_row_sha256":x["_row_sha256"],"runtime_verified":False})
    assert collections.Counter(x["native_type_index"] for x in kind_types)=={0:166,1:8,2:11,3:2,4:1,5:1}
    # Candidate ItemParam CRC columns matching outfit labels. Do not promote
    # match rates to native joins without the writer/consumer field evidence.
    im=json.loads((root/DEC/"ItemParam.json").read_text("utf-8"))
    labels={zlib.crc32(x["english"].encode("utf-8"))&0xffffffff for x in op}
    jp={zlib.crc32(x["japanese"].encode("utf-8"))&0xffffffff for x in op}
    crc_columns=[]
    iraw=(root/NCA/"ItemParam.bcsv").read_bytes()
    for col in im["columns"]:
        if col["width_hint"]!=4:continue
        values=[int.from_bytes(iraw[int(x["_row_offset_raw"])+col["offset"]:int(x["_row_offset_raw"])+col["offset"]+4],"little") for x in ir]
        e=sum(v in labels for v in values);j=sum(v in jp for v in values)
        if e or j:crc_columns.append({"field":col["crc32"],"english_matches":e,"japanese_matches":j})
    crc_columns.sort(key=lambda x:max(x["english_matches"],x["japanese_matches"]),reverse=True)
    outfit_report={"row_count":len(op),"csv_lossy_count":sum(x["csv_lossy"] for x in op),"mask_counts":dict(collections.Counter(x["native_mask"] for x in op)),
        "bit_counts":dict(collections.Counter(b for x in op for b in x["set_bits"])),
        "item_param_crc_candidates":crc_columns,"native_field_join_count":len(item_outfit),"distinct_joined_outfit_count":len({x["outfit_id"] for x in item_outfit}),"outfit_label_counts":dict(collections.Counter(x["outfit_label"] for x in item_outfit)),"source_sha256":oh|kh,"native_kind_type_counts":dict(collections.Counter(x["native_type_index"] for x in kind_types)),"runtime_verified":False}
    report={"item_count":len(ir),"remake_count":len(rr),"sentinel_count":sum(int(x["hash_CB5EB33F"])==65535 for x in ir),
       "linked_count":len(rows),"missing":missing,"used_remake_count":len({x["remake_id"] for x in rows}),
       "selector_raw_counts":dict(collections.Counter(int(x["hash_0CB402A3"]) for x in rr)),
       "metadata_candidates":hits,"source_sha256":ih|rh,"runtime_verified":False}
    out.mkdir(parents=True,exist_ok=True)
    for name,obj in (("remake_reference_audit.json",report),("remake_reference_rows.json",rows),("outfit_mask_rows.json",op),("outfit_mask_audit.json",outfit_report),("item_outfit_reference_rows.json",item_outfit),("native_parameter_types.json",types),("kind_parameter_type_rows.json",kind_types)):
        (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print("ADB_OUTFIT_MASK",json.dumps(outfit_report,ensure_ascii=False,separators=(",",":")))
    assert report["sentinel_count"]+len(rows)+len(missing)==11178
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
