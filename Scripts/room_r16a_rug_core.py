#!/usr/bin/env python3
"""Audit original rug geometry, exact embedded base-color pixels and unresolved case candidates."""
import argparse,hashlib,io,json,sqlite3
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r15j_builder import parse
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main(plan,raw,converted,placement,out):
 out.mkdir(parents=True,exist_ok=True)
 plan=read(plan); ev={r['path']:r for r in read(raw/'batch01_evidence.json')};cat={r['model']:r for r in read(placement)}
 geo={r['model']:r for r in read(converted/'geometry.json')};vs={r['model']:r for r in read(converted/'color_variants.json')};fm=read(converted/'material_refs.json');tc=read(converted/'texture_catalog.json')
 rows=[]
 for r in plan['targets']:
  n=r['model'];assert r['kind']=='Rug' and len(r['base_sources'])==1
  e=ev[r['base_sources'][0]['path']];m,=[m for m in e['leaves'] if m['format']=='bfres'];b=(raw/'raw'/m['file']).read_bytes();g=geo[n];v=vs[n];assert sha(b)==m['sha256']==g['source_sha256'];assert v['status']=='color_preview'
  mats=[m for m in fm if m['source']==n];assert len(mats)==1 and mats[0]['texture_refs']==['mMain_Alb','mMain_Nrm','mMain_Mix']
  base=converted/'glb'/(n+'.glb');assert sha(base.read_bytes())==g['glb_sha256'];scene=trimesh.load(base,force='scene',process=False);assert np.isfinite(scene.bounds).all()
  data=(converted/'color'/v['file']).read_bytes();assert sha(data)==v['sha256'];d,blob=parse(data);assert len(d['images'])==1
  a,=v['albedo_candidates'];t=a['selected'];assert t['name']=='mMain_Alb' and t['source_stem']==n
  bv=d['bufferViews'][d['images'][0]['bufferView']];i=bv.get('byteOffset',0);png=blob[i:i+bv['byteLength']];assert sha(png)==t['png_sha256']
  im=Image.open(io.BytesIO(png));assert sha(im.tobytes())==t['pixel_sha256'];alpha=im.getchannel('A').getextrema();assert alpha==(255,255)
  rows.append(dict(item_id=r['item_id'],model=n,half_cells=cat[n]['half_cells'],bounds=scene.bounds.tolist(),triangles=sum(len(x.faces) for x in scene.geometry.values()),source_path=e['path'],source_sha256=m['sha256'],geometry_sha256=g['glb_sha256'],color_sha256=v['sha256'],texture=t['name'],pixel_sha256=t['pixel_sha256'],alpha=list(alpha),runtime_verified=False))
 assert len(rows)==64 and sum(r['triangles'] for r in rows)==30813
 cases=[]
 for r in plan['case_candidates']:
  s,=r['case_candidates'];e=ev[s['path']];ms=[x for x in fm if x['target']==s['stem']]
  cases.append(dict(item_id=r['item_id'],data_name=r['model'],candidate_stem=s['stem'],instance_count=r['instance_count'],source=e,model_names=sorted({x['model'] for x in ms}),material_refs=ms,decoded_textures=[x['name'] for x in tc if x['target']==s['stem']],mapping_accepted=False,runtime_verified=False))
 assert len(cases)==4 and sum(r['instance_count'] for r in cases)==29
 save(out/'RugResourceCore.v1.json',rows);save(out/'case_candidate_evidence.json',cases)
 db=sqlite3.connect(out/'RugResourceCore.v1.sqlite3');db.execute('DROP TABLE IF EXISTS rug');db.execute('CREATE TABLE rug(item_id INTEGER PRIMARY KEY,model TEXT,record_json TEXT)');db.executemany('INSERT INTO rug VALUES(?,?,?)',[(r['item_id'],r['model'],json.dumps(r,ensure_ascii=False)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(dict(rug_models=len(rows),triangles=sum(r['triangles'] for r in rows),embedded_pixel_hash_verified=len(rows),case_candidates=len(cases),case_mapping_accepted=0,runtime_verified=False)))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('plan','raw','converted','placement','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.plan,a.raw,a.converted,a.placement,a.out)
