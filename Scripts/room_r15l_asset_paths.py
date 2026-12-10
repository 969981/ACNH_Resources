#!/usr/bin/env python3
"""R15L: exact original model-tree identity inventory; no fuzzy aliases promoted."""
import argparse, collections, hashlib, json, re, sqlite3, subprocess
from pathlib import Path
ROOT="e10617820db06889e1638499478da0de_NCA/1/Model"
TREE="ca01708ede6aa6f1b4aa9250d334732ad8a91d20"
SUFFIX=".Nin_NX_NVN.zs"
PINS={"model_requirements.json":"bce2c735b024361a62974a9e21309e5b62cea701e90dd657964db3d478090d81","surface_requirements.json":"2f7d86ef5b433bc69d47b88eb169a11a9a3be1900ac4a0ec5fb21e3dfbd749e9","room_requirements.json":"5e01adcfcbd4e5f8c49d930207b42d2ce0c3c68f8a213736b500d34dce98b745"}
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(["git",*args])
def load(p):
 b=p.read_bytes();assert sha(b)==PINS[p.name],p;return json.loads(b)
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def main(inp,color,out):
 out.mkdir(parents=True,exist_ok=True)
 models,surfaces,rooms=[load(inp/n) for n in PINS]
 assert (len(models),len(surfaces),len(rooms))==(965,407,417)
 assert git("rev-parse","HEAD:"+ROOT).decode().strip()==TREE
 raw=git("ls-tree","-r","-z","HEAD","--",ROOT)
 records=[]
 for entry in raw.split(b"\0"):
  if not entry:continue
  meta,path=entry.decode().split("\t",1);mode,kind,blob=meta.split()
  if kind!="blob" or not path.endswith(SUFFIX):continue
  stem=Path(path).name[:-len(SUFFIX)];records.append(dict(stem=stem,path=path,git_blob=blob))
 exact=collections.defaultdict(list);lower=collections.defaultdict(list);variants=collections.defaultdict(list)
 for r in records:
  n=r["stem"];exact[n].append(r);lower[n.casefold()].append(r)
  m=re.fullmatch(r"(.+?)(ReBody|ReFabric|RePattern|ReColor|Body|Fabric|Pattern|Color)([0-9]+)(?:_[A-Za-z0-9]+)?",n)
  if m:variants[m[1]].append(dict(r,variant_kind=m[2],variant_index=int(m[3])))
 prior={r["model"] for r in json.loads(color.read_text()) if r["status"]=="albedo_preview_validated"}
 assert len(prior)==40
 rows=[]
 for role,group in [("placement",models),("surface",[r for r in surfaces if r["role"]!="music"])]:
  for r in group:
   n=r["model"];bases=exact[n];vs=variants[n];case=[p for p in lower[n.casefold()] if p["stem"]!=n]
   status="exact_base" if len(bases)==1 else "ambiguous_base" if bases else "variant_only" if vs else "case_candidate" if case else "no_exact_source"
   q=dict(role=role,item_id=r["item_id"],model=n,kind=r["kind"] if role=="placement" else r["role"],instance_count=len(r["instances"]) if role=="placement" else len(r["rooms"]),status=status,base_sources=bases,variant_candidates=vs,case_candidates=case,prior_pilot_geometry=n in prior,runtime_verified=False)
   rows.append(q)
 assert len(rows)==1272 and len({(r["role"],r["item_id"]) for r in rows})==1272
 assert all(r["status"]=="exact_base" for r in rows if r["prior_pilot_geometry"])
 summary=dict(model_tree=TREE,tree_entries=len(records),requirements=len(rows),placement_count=965,surface_count=307,by_role={role:dict(collections.Counter(r["status"] for r in rows if r["role"]==role)) for role in ("placement","surface")},by_kind={kind:dict(collections.Counter(r["status"] for r in rows if r["kind"]==kind)) for kind in sorted({r["kind"] for r in rows})},prior_pilot_models=len(prior),prior_pilot_geometry_instance_count=sum(r["instance_count"] for r in rows if r["role"]=="placement" and r["prior_pilot_geometry"]),runtime_verified=False)
 # Frequency-first batch, selected by original requirements, not successful extraction.
 targets=sorted((r for r in rows if r["role"]=="placement" and r["kind"]=="Ftr" and not r["prior_pilot_geometry"]),key=lambda r:(-r["instance_count"],r["item_id"]))[:32]
 assert sum(r["instance_count"] for r in targets)==997
 surfaces_first=[]
 for kind in ("floor","wall"):
  surfaces_first+=sorted((r for r in rows if r["role"]=="surface" and r["kind"]==kind),key=lambda r:(-r["instance_count"],r["item_id"]))[:12]
 candidates=[r for r in records if r["stem"] in ("IdrObjOfficeClock","IdrObjWherearenOffice00Clock","IdrObjWherearenOffice01Clock") or r["stem"].startswith("Layout_FtrIcon_FtrOfficeClock_")]
 paths={p["path"]:p for r in targets+surfaces_first for p in r["base_sources"]+r["variant_candidates"]}
 for p in candidates:paths[p["path"]]=p
 batch=dict(targets=targets,surfaces=surfaces_first,clock_candidates=candidates,selected_paths=sorted(paths.values(),key=lambda r:r["path"]),runtime_verified=False)
 save(out/"OriginalRoomAssetPathCore.v1.json",rows);save(out/"path_report.json",summary);save(out/"batch01.json",batch)
 save(out/"unresolved.json",[r for r in rows if r["status"]!="exact_base"])
 save(out/"music_requirements.json",[r for r in surfaces if r["role"]=="music"])
 db=sqlite3.connect(out/"OriginalRoomAssetPathCore.v1.sqlite3")
 db.execute("CREATE TABLE asset(role TEXT,item_id INTEGER,model TEXT,kind TEXT,status TEXT,instance_count INTEGER,record_json TEXT,PRIMARY KEY(role,item_id))")
 db.executemany("INSERT INTO asset VALUES(?,?,?,?,?,?,?)",[(r["role"],r["item_id"],r["model"],r["kind"],r["status"],r["instance_count"],json.dumps(r,ensure_ascii=False,separators=(",",":"))) for r in rows])
 db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok";assert db.execute("SELECT COUNT(*) FROM asset").fetchone()[0]==1272;db.close()
 (out/"selected_paths.txt").write_text("".join("/"+p+"\n" for p in sorted(paths)))
 print(json.dumps(summary,ensure_ascii=False));print("batch",len(targets),len(surfaces_first),len(paths))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--inputs",type=Path,required=True);p.add_argument("--color",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.inputs,a.color,a.out)
