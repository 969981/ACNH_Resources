#!/usr/bin/env python3
"""R15Z typed source extraction; permit homogeneous BFRES or BNTX batches without pretending both are present."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
from acnh303_media_l3 import find_leaf
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def main(batch,out):
 out.mkdir(parents=True,exist_ok=True);raw=out/"raw";raw.mkdir(exist_ok=True)
 b=json.loads(batch.read_text());results=[]
 for r in b["selected_paths"]:
  p=Path(r["path"]);data=p.read_bytes();assert gitsha(data)==r["git_blob"],p
  row=dict(**r,source_sha256=sha(data),source_bytes=len(data),leaves=[],runtime_verified=False)
  try:
   for i,l in enumerate(find_leaf(data,r["path"])):
    payload=l["data"];fmt=l["format"];m=dict(format=fmt,member=l["source_member"],sha256=sha(payload),size=len(payload),origin_type=l.get("origin_type"))
    if fmt in ("bfres","bntx"):
     assert payload[:4]==(b"FRES" if fmt=="bfres" else b"BNTX")
     assert struct.unpack_from("<I",payload,0x1c)[0]==len(payload)
     # Original multi-model count is structural evidence, not decoded geometry.
     if fmt=="bfres":
      m["model_count"]=struct.unpack_from("<H",payload,0xdc)[0]
     fn=f"{r['git_blob']}-{i}.{fmt}";(raw/fn).write_bytes(payload);m["file"]=fn
    row["leaves"].append(m)
   row["status"]="extracted"
  except Exception as exc:
   row["status"]="decode_error";row["error"]=repr(exc)
  results.append(row)
 summary=dict(sources=len(results),status=dict(collections.Counter(r["status"] for r in results)),leaf_formats=dict(collections.Counter(m["format"] for r in results for m in r["leaves"])),geometry_containers=sum(m.get("model_count",0)>0 for r in results for m in r["leaves"]),original_models=sum(m.get("model_count",0) for r in results for m in r["leaves"]),clock_candidates=[r for r in results if any(c["path"]==r["path"] for c in b["clock_candidates"])],runtime_verified=False)
 assert len(results)==len(b["selected_paths"]) and len({r["path"] for r in results})==len(results)
 assert all(r["status"]=="extracted" and any(m["format"] in ("bfres","bntx") for m in r["leaves"]) for r in results),summary
 save(out/"batch01_evidence.json",results);save(out/"batch01_report.json",summary);print(json.dumps({k:v for k,v in summary.items() if k!="clock_candidates"}))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--batch",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.batch,a.out)
