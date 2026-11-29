#!/usr/bin/env python3
"""Generate the 417-house preview catalog from pinned native evidence (no duplicate GLBs)."""
import argparse,collections,hashlib,json,sqlite3,zipfile
from pathlib import Path
DB_SHA='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
SK_SHA='1027a2a3d48b2a5e5d5f025dbc6c4756f064720805191a256ba1215580e69982'
def sha(b):return hashlib.sha256(b).hexdigest()
def load_skeleton(path):
 assert sha(path.read_bytes())==SK_SHA
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  r=json.loads(z.read('house_skeleton_full_report.json'))
 assert r['parsed_sources']==352 and r['errors']==0
 return {x['name']:x for x in r['rows']}
def build(dbpath,skeleton,template,out):
 assert sha(dbpath.read_bytes())==DB_SHA
 sources=load_skeleton(skeleton)
 out.mkdir(parents=True,exist_ok=True)
 with sqlite3.connect(dbpath) as db:
  names={i:(label,name) for i,label,name in db.execute("SELECT id,label,name FROM villager_catalog_v2 WHERE locale='CNzh'")}
  assert len(names)==417
  models={}
  for name,path,blob in db.execute('SELECT resource_candidate,path,git_blob_sha FROM house_model_asset_candidate'):
   r=sources[name];assert r['blob']==blob and r['path']==path
   models[name]={'resource':name,'source_path':path,'source_blob':blob,'source_sha256':r['source_sha256'],'preview_filename':name+'.glb'}
  assert len(models)==352
  houses=[]
  for i,(label,name) in sorted(names.items()):
   refs=db.execute("SELECT p.role,p.unique_id,h.resource_candidate,h.reference_field FROM villager_exterior_part p LEFT JOIN house_model_reference h USING(role,unique_id) WHERE p.villager_id=? ORDER BY p.role,h.reference_field",(i,)).fetchall()
   parts={role:{'id':uid,'resource':res} for role,uid,res,field in refs if field=='hash_39B5A93D' and role in ('wall','roof','door')}
   assert set(parts)=={'wall','roof','door'}
   assert all(v['resource'] in models for v in parts.values())
   shape=next(uid for role,uid,res,field in refs if role=='shape')
   wall=parts['wall']['resource'];s=sources[wall]['models'];assert len(s)==1
   anchors=[b for b in s[0]['skeleton']['bones'] if b['name']=='DoorModel0'];assert len(anchors)==1
   a=anchors[0]
   houses.append({'id':i,'label':label,'name':name,'shape_id':shape,'parts':parts,'door_anchor_native':{k:a[k] for k in ('name','position','rotation','scale')},'assembly_rule':'DoorModel0_translation_candidate','native_runtime_verified':False})
 assert len({h['label'] for h in houses})==417
 data={'schema':'acnh-house-preview-catalog-v1','source_db_sha256':DB_SHA,'skeleton_archive_sha256':SK_SHA,'models':models,'houses':houses,'shape_counts':dict(collections.Counter(str(h['shape_id']) for h in houses)),'runtime_verified':False}
 (out/'house_catalog.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 page=template.read_text(encoding='utf-8');assert page.count('__CATALOG_JSON__')==1
 (out/'house_browser.html').write_text(page.replace('__CATALOG_JSON__',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')),encoding='utf-8')
 print('CATALOG',len(houses),len(models),data['shape_counts'])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',type=Path,required=True);p.add_argument('--skeleton',type=Path,required=True);p.add_argument('--template',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.db,a.skeleton,a.template,a.out)
