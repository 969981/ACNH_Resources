"""Audit raw BCSV references; do not infer runtime semantics from hashes."""
import argparse, collections, json, hashlib
from pathlib import Path
from acnh303_item_capability_core import load_table, ID, NAME, KIND
def run(root,out):
    ir,ih=load_table(root,"ItemParam",11178,548,{ID:2,NAME:"text",KIND:"text","hash_CB5EB33F":2})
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
    report={"item_count":len(ir),"remake_count":len(rr),"sentinel_count":sum(int(x["hash_CB5EB33F"])==65535 for x in ir),
       "linked_count":len(rows),"missing":missing,"used_remake_count":len({x["remake_id"] for x in rows}),
       "selector_raw_counts":dict(collections.Counter(int(x["hash_0CB402A3"]) for x in rr)),
       "metadata_candidates":hits,"source_sha256":ih|rh,"runtime_verified":False}
    out.mkdir(parents=True,exist_ok=True)
    for name,obj in (("remake_reference_audit.json",report),("remake_reference_rows.json",rows)):
        (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    assert report["sentinel_count"]+len(rows)+len(missing)==11178
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
