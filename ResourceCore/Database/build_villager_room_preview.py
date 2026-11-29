#!/usr/bin/env python3
"""Original ItemSize join + layer crosscheck + model inventory; no renderer proof."""
import argparse,csv,collections,hashlib,json,re,sqlite3,subprocess,zlib
from pathlib import Path
BASE='406e83fa3215e4c5e37977bb1bf4a9ef0fc98503d867817e377a1f09694627da'
SIZE_BLOB='47426a5706883547d5728acb163657c4972a4407'
MODEL='e10617820db06889e1638499478da0de_NCA/1/Model/'
LAYERS=('floor','supported','wall_north','wall_west','wall_south','wall_east','rugs','ceiling')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(root,base,out):
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3';assert not p.exists() and digest(base)==BASE;p.write_bytes(base.read_bytes())
 db=sqlite3.connect(p);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""
 CREATE TABLE item_size_enum(size_crc INTEGER PRIMARY KEY,unique_id INTEGER UNIQUE NOT NULL,label TEXT UNIQUE NOT NULL,width_half_units INTEGER NOT NULL,depth_or_height_half_units INTEGER NOT NULL,surface_hint TEXT NOT NULL,raw_json TEXT NOT NULL);
 CREATE TABLE item_size_link(item_id INTEGER PRIMARY KEY REFERENCES item(id),size_crc INTEGER NOT NULL REFERENCES item_size_enum(size_crc));
 CREATE TABLE room_layer_crosscheck(layer INTEGER PRIMARY KEY,key TEXT UNIQUE NOT NULL,evidence TEXT NOT NULL);
 CREATE TABLE house_model_reference(role TEXT NOT NULL,unique_id INTEGER NOT NULL,resource_candidate TEXT NOT NULL,reference_field TEXT NOT NULL,PRIMARY KEY(role,unique_id,reference_field),FOREIGN KEY(role,unique_id) REFERENCES villager_exterior_enum(role,unique_id));
 CREATE TABLE house_model_asset_candidate(resource_candidate TEXT NOT NULL,path TEXT NOT NULL,git_blob_sha TEXT NOT NULL,match_rule TEXT NOT NULL,PRIMARY KEY(resource_candidate,path));
 CREATE VIEW villager_room_preview_v1 AS SELECT r.*,s.label AS size_label,s.width_half_units,s.depth_or_height_half_units,s.surface_hint,l.key AS layer_key,i.name_cn,i.model_name,c.native_kind FROM villager_room_layout_v2 r JOIN item_size_link j ON j.item_id=r.item_id JOIN item_size_enum s USING(size_crc) JOIN room_layer_crosscheck l ON l.layer=r.layer JOIN item i ON i.id=r.item_id JOIN item_catalog c ON c.id=r.item_id WHERE r.role='placement';
 """)
 size=root/'UnPack/1/Bcsv/ItemSize.csv';raw=size.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==SIZE_BLOB
 with size.open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   label=r['hash_87BF00E8'];w=int(r['hash_16B8F524']);h=int(r['hash_BCB13DAF'])
   surface='wall' if label.endswith('_Wall') else 'rug' if label.endswith('_Rug') else 'pillar' if label.endswith('_Pillar') else 'generic'
   db.execute('INSERT INTO item_size_enum VALUES(?,?,?,?,?,?,?)',(zlib.crc32(label.encode()),int(r['hash_54706054']),label,w,h,surface,json.dumps(r,ensure_ascii=False,sort_keys=True)))
 db.execute("INSERT INTO item_size_link SELECT id,CAST(json_extract(raw_fields_json,'$.hash_E06FB090') AS INTEGER) FROM item")
 db.executemany('INSERT INTO room_layer_crosscheck VALUES(?,?,?)',[(i,k,'NHSE_RoomLayerSurface_crosscheck_not_native_renderer') for i,k in enumerate(LAYERS)])
 refs=set()
 for r in db.execute('SELECT DISTINCT e.* FROM villager_exterior_part p JOIN villager_exterior_enum e USING(role,unique_id)').fetchall():
  raw=json.loads(r['raw_json'])
  for field in ('hash_D2C59675','hash_39B5A93D'):
   name=raw.get(field)
   if name:
    db.execute('INSERT INTO house_model_reference VALUES(?,?,?,?)',(r['role'],r['unique_id'],name,field));refs.add(name)
 tree=subprocess.check_output(['git','ls-tree','-r','HEAD','--',MODEL],cwd=root,text=True).splitlines()
 assert len(tree)>50000, len(tree)
 for line in tree:
  meta,path=line.split('\t',1);mode,kind,blob=meta.split()
  if kind!='blob':continue
  stem=Path(path).name.split('.')[0]
  if stem in refs:db.execute('INSERT INTO house_model_asset_candidate VALUES(?,?,?,?)',(stem,path,blob,'exact_basename_stem'))
 counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('item_size_enum','item_size_link','room_layer_crosscheck','villager_room_preview_v1','house_model_reference','house_model_asset_candidate')}
 assert counts['item_size_enum']==28 and counts['item_size_link']==11178 and counts['villager_room_preview_v1']==6003
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
 for file,sql in [('room_preview.csv','SELECT * FROM villager_room_preview_v1 ORDER BY villager_id,ordinal'),('item_sizes.csv','SELECT j.item_id,i.resource_name,i.name_cn,s.* FROM item_size_link j JOIN item_size_enum s USING(size_crc) JOIN item i ON i.id=j.item_id ORDER BY j.item_id'),('house_model_candidates.csv','SELECT * FROM house_model_asset_candidate ORDER BY resource_candidate,path')]:
  with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
   c=db.execute(sql);w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
 people=[]
 for v in db.execute("SELECT v.id,v.label,v.name FROM villager_catalog_v2 v WHERE locale='CNzh' ORDER BY v.id"):
  d=dict(v);d['placements']=[dict(x) for x in db.execute('SELECT ordinal,item_id,name_cn,native_kind,unit_x,unit_z,layer,layer_key,size_label,width_half_units,depth_or_height_half_units,rotation_candidate,packed_item_hex,model_name FROM villager_room_preview_v1 WHERE villager_id=? ORDER BY ordinal',(v['id'],))]
  people.append(d)
 (out/'villager_room_preview.json').write_text(json.dumps(people,ensure_ascii=False,separators=(',',':'))+'\n')
 summary={'counts':counts,'model_tree_entries':len(tree),'model_reference_names':len(refs),'exact_model_stem_matches':db.execute('SELECT count(DISTINCT resource_candidate) FROM house_model_asset_candidate').fetchone()[0],'layer_counts':dict(db.execute('SELECT layer,count(*) FROM villager_room_preview_v1 GROUP BY layer')),'runtime_verified':False,'room_render_verified':False,'size_semantics':'native_item_size_crc_exact','layer_evidence':'NHSE_crosscheck','model_asset_evidence':'tree_path_only_not_decoded'}
 db.commit();db.close();summary['db_sha256']=digest(p);(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--base',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();build(x.root,x.base,x.out)
