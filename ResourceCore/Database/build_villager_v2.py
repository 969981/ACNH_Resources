#!/usr/bin/env python3
"""VillagerCore V2 static preview; no inferred runtime permission."""
import argparse,csv,gzip,hashlib,json,sqlite3,zlib
from pathlib import Path
from collections import Counter
from build_villager_phrase import build as phrases,LOCALES,SHA
BASE='7e123dfb12a82d0f60923912856299e66efa7ee0c3d1eafcf72926491c52ad76'
SOURCES={'ItemColor.csv':'7394a092bf46edbbd10a97921e95db9806f002e7','NpcLooksParam.csv':'735439f76dd2e2fae5747b1de480187129288ceb','AmiiboData.csv':'3331730319cdd63ddce8fbda330b4e4e6bfc9931','EventFlagsNpcMemoryParam.csv':'75be10cf81ee28870b14c8e638e581e0638fe2bc','EventFlagsNpcSaveParam.csv':'5a43d8cfac18799f064a66dd1ed8b463ec4ded48','EventFlagsNpcTempParam.csv':'7b70c559ec94f443f0cb9a25cb149e6dfb35ae4b'}
ROLES={'photo':'71BF253B','poster':'0F640691','default_outfit':'870F1E29','umbrella':'BB9C816E','rain_hat':'03200971','rain_wear':'1D69405F'}
PREFS={'color_1':'34EB5DC3','color_2':'265EF22D','style_1':'5EF86F1F','style_2':'195815CF','tag_1':'A54F92FD','tag_2':'E2EFE82D'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def packed(x):return int(x).to_bytes(8,'little').rstrip(b'\0').decode('ascii')
def table(root,name):
 p=root/'UnPack/1/Bcsv'/name;b=p.read_bytes()
 assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==SOURCES[name],name
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def build(root,artifact,out):
 out.mkdir(parents=True,exist_ok=True)
 base=root/'ResourceCore/Database/image-recruitment-output/ACNHResourceCore.sqlite3.gz'
 p=out/'ACNHResourceCore.sqlite3'
 assert not p.exists()
 p.write_bytes(gzip.decompress(base.read_bytes()));assert digest(p)==BASE
 phrases(artifact,out)
 db=sqlite3.connect(p);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""
 CREATE TABLE villager_v2_source(name TEXT PRIMARY KEY, git_blob_sha TEXT NOT NULL);
 CREATE TABLE villager_v2_profile(villager_id INTEGER PRIMARY KEY REFERENCES villager(id),label TEXT UNIQUE NOT NULL,species_code TEXT NOT NULL,looks_key TEXT NOT NULL,looks_id INTEGER NOT NULL,gender_group TEXT NOT NULL,initial_remake_raw INTEGER NOT NULL,talk_type_raw INTEGER NOT NULL,npc_color_raw INTEGER NOT NULL,wall_type_raw INTEGER NOT NULL,floor_type_raw INTEGER NOT NULL);
 CREATE TABLE villager_default_phrase(villager_id INTEGER NOT NULL REFERENCES villager(id),locale TEXT NOT NULL,default_phrase TEXT NOT NULL,raw_text TEXT NOT NULL,source_id TEXT NOT NULL,member TEXT NOT NULL,text_index INTEGER NOT NULL,PRIMARY KEY(villager_id,locale),FOREIGN KEY(villager_id,locale) REFERENCES villager_locale(villager_id,locale));
 CREATE TABLE villager_color_enum(id INTEGER PRIMARY KEY,key TEXT UNIQUE NOT NULL,name_ja TEXT NOT NULL);
 CREATE TABLE villager_preference(villager_id INTEGER NOT NULL REFERENCES villager(id),role TEXT NOT NULL,source_hash TEXT NOT NULL,raw_value INTEGER NOT NULL,color_id_candidate INTEGER REFERENCES villager_color_enum(id),evidence TEXT NOT NULL,PRIMARY KEY(villager_id,role));
 CREATE TABLE villager_item_relation(villager_id INTEGER NOT NULL REFERENCES villager(id),role TEXT NOT NULL,item_id INTEGER NOT NULL REFERENCES item(id),source_hash TEXT NOT NULL,evidence TEXT NOT NULL,PRIMARY KEY(villager_id,role));
 CREATE TABLE villager_amiibo_source(source_row INTEGER PRIMARY KEY,packed_label TEXT NOT NULL,character_code_raw INTEGER NOT NULL,card_index_raw INTEGER NOT NULL,type_raw INTEGER NOT NULL,raw_json TEXT NOT NULL);
 CREATE TABLE villager_amiibo_link(source_row INTEGER PRIMARY KEY REFERENCES villager_amiibo_source(source_row),villager_id INTEGER NOT NULL REFERENCES villager(id),evidence TEXT NOT NULL,can_invite INTEGER CHECK(can_invite IS NULL));
 CREATE TABLE villager_house_template(villager_id INTEGER PRIMARY KEY REFERENCES villager(id),room_resource_candidate TEXT NOT NULL,wall_type_raw INTEGER NOT NULL,floor_type_raw INTEGER NOT NULL,layout_status TEXT NOT NULL,music_item_id INTEGER REFERENCES item(id),music_status TEXT NOT NULL);
 CREATE TABLE villager_flag_definition(scope TEXT NOT NULL,unique_id INTEGER NOT NULL,key TEXT NOT NULL,description_ja TEXT NOT NULL,raw_json TEXT NOT NULL,PRIMARY KEY(scope,unique_id));
 CREATE INDEX villager_v2_species ON villager_v2_profile(species_code);
 CREATE INDEX villager_v2_looks ON villager_v2_profile(looks_key);
 CREATE INDEX villager_preference_lookup ON villager_preference(role,raw_value);
 CREATE INDEX villager_item_relation_item ON villager_item_relation(item_id);
 CREATE INDEX villager_amiibo_villager ON villager_amiibo_link(villager_id);
 CREATE VIEW villager_catalog_v2 AS SELECT v.id,v.res_name,p.label,p.species_code,p.looks_key,p.looks_id,p.gender_group,v.hobby_candidate,v.birthday,v.collaboration_group,l.locale,l.name,t.default_phrase,p.initial_remake_raw,p.talk_type_raw,p.npc_color_raw,p.wall_type_raw,p.floor_type_raw,v.can_adopt,v.can_invite,v.can_amiibo_invite,h.layout_status,h.music_status,h.music_item_id FROM villager v JOIN villager_v2_profile p ON p.villager_id=v.id JOIN villager_locale l ON l.villager_id=v.id JOIN villager_default_phrase t ON t.villager_id=v.id AND t.locale=l.locale JOIN villager_house_template h ON h.villager_id=v.id;
 """)
 db.executemany('INSERT INTO villager_v2_source VALUES(?,?)',SOURCES.items())
 colors=table(root,'ItemColor.csv');assert len(colors)==15
 db.executemany('INSERT INTO villager_color_enum VALUES(?,?,?)',[(int(r['hash_54706054']),r['hash_87BF00E8'],r['hash_977ADFCE']) for r in colors])
 looks={}
 for r in table(root,'NpcLooksParam.csv'):
  k=r['hash_87BF00E8'];code=zlib.crc32((k[0].upper()+k[1:]).encode())&0xffffffff
  looks[code]=(k,int(r['hash_54706054']))
 assert len(looks)==8
 labels={}
 for v in db.execute('SELECT * FROM villager ORDER BY id').fetchall():
  raw=json.loads(v['raw_json']);g=lambda h:int(raw['hash_'+h]);i=v['id'];label=packed(g('2F1B930D'))
  assert label not in labels and v['res_name'].lower()=='npcnml'+label.lower()
  labels[label]=i;k,ki=looks[g('04F52F6A')]
  wall,floor=g('DA63A0CC'),g('0B52F5BB')
  db.execute('INSERT INTO villager_v2_profile VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i,label,label[:-2],k,ki,k.split('_')[0],g('566F1D31'),g('33AF13E1'),g('41977699'),wall,floor))
  for role,h in ROLES.items():db.execute('INSERT INTO villager_item_relation VALUES(?,?,?,?,?)',(i,role,g(h),h,'original_nmlnpcparam_exact_item_id'))
  for role,h in PREFS.items():
   value=g(h);c=value if role.startswith('color') else None
   assert 0<=value<(15 if c is not None else 7 if role.startswith('style') else 51)
   db.execute('INSERT INTO villager_preference VALUES(?,?,?,?,?,?)',(i,role,h,value,c,'itemcolor_uniqueid_candidate_native_comparison' if c is not None else 'native_raw_enum_label_unresolved'))
  db.execute('INSERT INTO villager_house_template VALUES(?,?,?,?,?,?,?)',(i,'Param/NpcRoom/'+v['res_name']+'.byml',wall,floor,'expected_resource_unresolved',None,'unresolved_no_room_source'))
 with (out/'villager_default_phrases.csv').open(encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):
   assert labels[r['label']]==int(r['villager_id'])
   db.execute('INSERT INTO villager_default_phrase VALUES(?,?,?,?,?,?,?)',(r['villager_id'],r['locale'],r['default_phrase'],r['raw_text'],r['source_id'],r['member'],r['text_index']))
 amiibo=table(root,'AmiiboData.csv');assert len(amiibo)==581
 for r in amiibo:
  row=int(r['_row_index']);label=packed(r['hash_34C8EED5'])
  db.execute('INSERT INTO villager_amiibo_source VALUES(?,?,?,?,?,?)',(row,label,int(r['hash_C7AD2FDF']),int(r['hash_04A47035']),int(r['hash_AC4A3345']),json.dumps(r,ensure_ascii=False,sort_keys=True)))
  if label in labels:db.execute('INSERT INTO villager_amiibo_link VALUES(?,?,?,NULL)',(row,labels[label],'exact_packed_label_match_only'))
 for scope,n in [('Memory',167),('Save',65),('Temp',72)]:
  rows=table(root,'EventFlagsNpc'+scope+'Param.csv');assert len(rows)==n
  for r in rows:db.execute('INSERT INTO villager_flag_definition VALUES(?,?,?,?,?)',(scope.lower(),int(r['hash_54706054']),r['hash_45F320F2'],r['hash_85CF1615'],json.dumps(r,ensure_ascii=False,sort_keys=True)))
 counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ['item','villager','villager_v2_profile','villager_default_phrase','villager_color_enum','villager_preference','villager_item_relation','villager_amiibo_source','villager_amiibo_link','villager_house_template','villager_flag_definition','villager_catalog_v2']}
 assert counts=={'item':11178,'villager':417,'villager_v2_profile':417,'villager_default_phrase':5838,'villager_color_enum':15,'villager_preference':2502,'villager_item_relation':2502,'villager_amiibo_source':581,'villager_amiibo_link':473,'villager_house_template':417,'villager_flag_definition':304,'villager_catalog_v2':5838},counts
 assert db.execute('SELECT count(DISTINCT villager_id) FROM villager_amiibo_link').fetchone()[0]==417
 assert db.execute('SELECT count(DISTINCT species_code) FROM villager_v2_profile').fetchone()[0]==35
 assert db.execute('SELECT count(*) FROM villager WHERE can_adopt IS NOT NULL OR can_invite IS NOT NULL OR can_amiibo_invite IS NOT NULL').fetchone()[0]==0
 assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 records=[]
 for r in db.execute("SELECT * FROM villager_catalog_v2 WHERE locale='CNzh' ORDER BY id"):
  i=r['id'];record=dict(r)
  record['locales']=[dict(x) for x in db.execute('SELECT l.locale,l.name,p.default_phrase FROM villager_locale l JOIN villager_default_phrase p USING(villager_id,locale) WHERE l.villager_id=? ORDER BY l.locale',(i,))]
  record['default_items']=[dict(x) for x in db.execute('SELECT a.role,a.item_id,c.resource_name,c.name_cn,c.item_image_path FROM villager_item_relation a JOIN item_image_catalog c ON c.id=a.item_id WHERE a.villager_id=? ORDER BY a.role',(i,))]
  record['preferences']=[dict(x) for x in db.execute('SELECT p.role,p.raw_value,p.evidence,c.key AS color_key_candidate FROM villager_preference p LEFT JOIN villager_color_enum c ON c.id=p.color_id_candidate WHERE p.villager_id=? ORDER BY p.role',(i,))]
  record['images']=[dict(x) for x in db.execute('SELECT family,path FROM villager_image WHERE villager_id=? ORDER BY family,path',(i,))]
  record['amiibo_records']=[dict(x) for x in db.execute('SELECT s.source_row,s.character_code_raw,s.card_index_raw,s.type_raw,l.evidence,l.can_invite FROM villager_amiibo_link l JOIN villager_amiibo_source s USING(source_row) WHERE l.villager_id=? ORDER BY s.source_row',(i,))]
  assert len(record['locales'])==14 and len(record['default_items'])==6 and len(record['preferences'])==6 and len(record['images'])==4
  records.append(record)
 db.commit();db.close()
 (out/'villager_catalog_v2.json').write_text(json.dumps(records,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
 summary={'schema':'acnh-resource-core-villager-v2-preview','counts':counts,'amiibo_matched_villagers':417,'house_layout_verified':0,'music_verified':0,'runtime_verified':False,'integrity':'ok','foreign_key_violations':0,'base_sha256':BASE,'r84_sha256':SHA,'files_sha256':{x.name:digest(x) for x in sorted(out.iterdir()) if x.is_file()}}
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--artifact',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.root,a.artifact,a.out)
