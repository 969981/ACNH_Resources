#!/usr/bin/env python3
"""VDB-038A: exact original model file inventory, not a runtime model selector."""
import argparse,collections,csv,hashlib,json,sqlite3,subprocess,zipfile
from pathlib import Path
BASE='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
MODEL='e10617820db06889e1638499478da0de_NCA/1/Model/'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def archive(p,digest,member):
 assert sha(p)==digest
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  return json.loads(z.read(member))
def build(root,base,inputs,out):
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3';assert not p.exists() and sha(base)==BASE;p.write_bytes(base.read_bytes())
 db=sqlite3.connect(p);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""
 CREATE TABLE room_model_asset_candidate(model_name TEXT NOT NULL,path TEXT NOT NULL,git_blob_sha TEXT NOT NULL,match_rule TEXT NOT NULL,PRIMARY KEY(model_name,path));
 CREATE TABLE room_item_model_status(item_id INTEGER PRIMARY KEY REFERENCES item(id),model_name TEXT,native_kind TEXT NOT NULL,status TEXT NOT NULL,exact_path_count INTEGER NOT NULL,related_path_count INTEGER NOT NULL);
 CREATE VIEW villager_room_model_catalog AS SELECT r.*,s.status AS model_status,s.exact_path_count,s.related_path_count FROM villager_room_preview_v1 r JOIN room_item_model_status s ON s.item_id=r.item_id;
 """)
 items=db.execute("SELECT DISTINCT i.id,i.model_name,c.native_kind FROM villager_room_item r JOIN item i ON i.id=r.item_id JOIN item_catalog c ON c.id=i.id ORDER BY i.id").fetchall()
 names={r['model_name'] for r in items if r['model_name']}
 tree=subprocess.check_output(['git','ls-tree','-r','HEAD','--',MODEL],cwd=root,text=True).splitlines()
 assert len(tree)==60166
 exact=collections.defaultdict(list);related=collections.defaultdict(list)
 for l in tree:
  meta,path=l.split('\t',1);mode,typ,blob=meta.split()
  if typ!='blob':continue
  stem=Path(path).name.split('.')[0]
  if stem in names:exact[stem].append((path,blob))
  # Prefix relation is a discovery hint, never an automatically selected asset.
  for j,c in enumerate(stem):
   if c=='_' and stem[:j] in names:related[stem[:j]].append((path,blob))
 for name in sorted(names):
  for rule,arr in [('exact_basename_stem',exact[name]),('underscore_prefix_candidate',related[name])]:
   db.executemany('INSERT OR IGNORE INTO room_model_asset_candidate VALUES(?,?,?,?)',[(name,path,blob,rule) for path,blob in arr])
 for r in items:
  n=r['model_name'];e=len(exact[n]);a=len(related[n])
  status='exact_unique' if e==1 else 'exact_multiple' if e>1 else 'related_only' if a else 'no_model_name' if not n else 'no_path_match'
  db.execute('INSERT INTO room_item_model_status VALUES(?,?,?,?,?,?)',(r['id'],n,r['native_kind'],status,e,a))
 assert db.execute('SELECT count(*) FROM villager_room_model_catalog').fetchone()[0]==6003
 assert db.execute('SELECT count(DISTINCT villager_id) FROM villager_room_model_catalog').fetchone()[0]==417
 def groups(sql):return [dict(x) for x in db.execute(sql)]
 counts=groups('SELECT model_status,count(*) AS placements,count(DISTINCT item_id) AS distinct_items FROM villager_room_model_catalog GROUP BY model_status')
 kind=groups('SELECT native_kind,model_status,count(*) AS placements,count(DISTINCT item_id) AS distinct_items FROM villager_room_model_catalog GROUP BY native_kind,model_status ORDER BY native_kind,model_status')
 roles=groups('SELECT r.role,s.status,count(*) AS links FROM villager_room_item r JOIN room_item_model_status s ON s.item_id=r.item_id GROUP BY r.role,s.status')
 missing=groups("SELECT item_id,model_name,name_cn,native_kind,model_status,count(*) AS placements FROM villager_room_model_catalog WHERE model_status!='exact_unique' GROUP BY item_id ORDER BY placements DESC,item_id")
 for filename,sql in [('room_model_placements.csv','SELECT * FROM villager_room_model_catalog ORDER BY villager_id,ordinal'),('room_model_assets.csv','SELECT * FROM room_model_asset_candidate ORDER BY model_name,match_rule,path'),('room_model_items.csv','SELECT * FROM room_item_model_status ORDER BY item_id')]:
  with (out/filename).open('w',encoding='utf-8-sig',newline='') as f:
   c=db.execute(sql);w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
 shader=archive(inputs/'shader.zip','ce7930606189f1ab382ca753bde57dceb07e2e276e5c94287717030fba481ae6','house_shader_report.json')
 tex=archive(inputs/'texture.zip','b6becbef930fc98960c05f8a373ebefe8c848ef1e1aabcbf7c2dafb6953ec165','house_texture_report.json')
 glass=[];tmap={r['path']:r for r in tex['rows']}
 for r in shader['rows']:
  tr=tmap[r['path']];assert tr['source_sha256']==r['source_sha256']
  for m in r['materials']:
   if not any('WindowGlass' in t for t in m['textures']):continue
   tm=[x for x in tr['materials'] if x['name']==m['name'] and x['model']==m['model']]
   assert len(tm)==1,(r['name'],m['name'])
   glass.append({'source':r['name'],'material':m['name'],'model':m['model'],'textures':m['textures'],'samplers':m['samplers'],'shader_assign':m['shader_assign'],'shader_params':tm[0]['shader_params']})
 options=collections.defaultdict(collections.Counter)
 for m in glass:
  for k,v in m['shader_assign']['options'].items():
   if any(x in k.lower() for x in ('alpha','blend','trans','refra','opacity','glass','depth')):options[k][v]+=1
 report={'materials':len(glass),'sources':len({x['source'] for x in glass}),'option_values':{k:dict(v) for k,v in sorted(options.items())},'runtime_transparency_verified':False,'rows':glass}
 (out/'glass_material_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
 summary={'placements':6003,'villagers':417,'distinct_room_items':len(items),'model_tree_entries':len(tree),'asset_candidates':db.execute('SELECT count(*) FROM room_model_asset_candidate').fetchone()[0],'placement_status':counts,'placement_by_kind':kind,'all_room_roles':roles,'missing_top20':missing[:20],'glass_materials':len(glass),'glass_options':report['option_values'],'runtime_verified':False,'geometry_decoded':False}
 db.commit();db.close();summary['db_sha256']=sha(p)
 (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--base',type=Path,required=True);a.add_argument('--inputs',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();build(x.root,x.base,x.inputs,x.out)
