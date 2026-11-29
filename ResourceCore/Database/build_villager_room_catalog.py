#!/usr/bin/env python3
"""Normalize original room item words and validated Japanese ruby display."""
import argparse,csv,hashlib,json,sqlite3,struct
from pathlib import Path
BASE='dc4aeae5773f719421bc6a9f0c7b622aa213082982e50b235fa1332d03a93a58'
STYLE={1:'Simple',2:'Gorgeous',3:'Cool',4:'Cute',5:'Active',6:'Elegant'}
STYLE_EVIDENCE='community_crosscheck_412_of_413_not_native_enum'
ROLE_FIELDS={'wallpaper':'3503db35','flooring':'bc0eb310','room_music':'cf194774','workbench_candidate':'3b0c4ece','kitchen_candidate':'96be42d5'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ruby_plain(text):
 b=text.encode('utf-16-le');out=bytearray();i=0;tags=[]
 while i<len(b):
  c=int.from_bytes(b[i:i+2],'little')
  if c==14:
   assert i+8<=len(b);g,t,n=struct.unpack_from('<HHH',b,i+2);payload=b[i+8:i+8+n]
   assert (g,t)==(0,0) and len(payload)==n and n>=4
   base_len,ruby_len=struct.unpack_from('<HH',payload)
   assert ruby_len+4==n and base_len%2==ruby_len%2==0 and i+8+n+base_len<=len(b)
   tags.append({'text_offset_utf16':len(out)//2,'base':b[i+8+n:i+8+n+base_len].decode('utf-16-le'),'ruby':payload[4:].decode('utf-16-le')})
   i+=8+n
  else:
   assert c!=15 and (c>=32 or c in (9,10,13));out.extend(b[i:i+2]);i+=2
 return out.decode('utf-16-le'),tags
def build(base,out):
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3';assert not p.exists() and sha(base)==BASE;p.write_bytes(base.read_bytes())
 db=sqlite3.connect(p);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""CREATE TABLE villager_style_enum_candidate(raw_value INTEGER PRIMARY KEY,key TEXT NOT NULL UNIQUE,evidence TEXT NOT NULL);
 CREATE TABLE villager_style_crosscheck(villager_id INTEGER PRIMARY KEY REFERENCES villager(id),status TEXT NOT NULL);
 CREATE TABLE villager_room_item(villager_id INTEGER NOT NULL REFERENCES villager(id),role TEXT NOT NULL,ordinal INTEGER NOT NULL,item_id INTEGER NOT NULL REFERENCES item(id),packed_item_hex TEXT NOT NULL,raw_coord_a INTEGER,raw_coord_b INTEGER,raw_coord_c INTEGER,source_field TEXT NOT NULL,evidence TEXT NOT NULL,PRIMARY KEY(villager_id,role,ordinal));
 CREATE INDEX villager_room_item_lookup ON villager_room_item(item_id,role);
 CREATE TABLE villager_motto_ruby(villager_id INTEGER NOT NULL,locale TEXT NOT NULL,ruby_json TEXT NOT NULL,PRIMARY KEY(villager_id,locale),FOREIGN KEY(villager_id,locale) REFERENCES villager_motto(villager_id,locale));
 """)
 db.executemany('INSERT INTO villager_style_enum_candidate VALUES(?,?,?)',[(k,v,STYLE_EVIDENCE) for k,v in STYLE.items()])
 for i,label in db.execute('SELECT villager_id,label FROM villager_v2_profile').fetchall():
  status='community_uncovered' if label in ('der12','squ19','squ20','brd20') else 'community_conflict' if label=='mnk09' else 'community_agrees'
  db.execute('INSERT INTO villager_style_crosscheck VALUES(?,?)',(i,status))
 kinds=dict(db.execute('SELECT id,native_kind FROM item_catalog'))
 for row in db.execute("SELECT villager_id,root_json FROM villager_house_byml WHERE family='NpcRoom'").fetchall():
  i=row['villager_id'];r=next(iter(json.loads(row['root_json']).values()))
  def add(role,ordinal,raw,key):
   nested=raw['d1541039'] if 'd1541039' in raw else raw
   v=nested['5bc12308'];item=v&65535
   assert item in kinds,(i,role,item)
   expected={'wallpaper':'RoomWall','flooring':'RoomFloor','room_music':'Music','workbench_candidate':'Ftr','kitchen_candidate':'Ftr'}.get(role)
   if expected:assert kinds[item]==expected,(i,role,item,kinds[item])
   db.execute('INSERT INTO villager_room_item VALUES(?,?,?,?,?,?,?,?,?,?)',(i,role,ordinal,item,f'{v:016x}',raw.get('42ea11db'),raw.get('e8e3d950'),raw.get('ec86704a'),key,'original_byml_low16_item_id_kind_crosscheck'))
   return item
  for role,key in ROLE_FIELDS.items():
   item=add(role,0,r[key],key)
   if role=='room_music':db.execute("UPDATE villager_house_template SET music_item_id=?,music_status='original_room_music_item_candidate' WHERE villager_id=?",(item,i))
  for j,raw in enumerate(r['b3a97a50']):add('placement',j,raw,'b3a97a50')
  db.execute("UPDATE villager_house_template SET layout_status='original_byml_items_linked' WHERE villager_id=?",(i,))
 ruby=0
 for i,loc,label,text in db.execute("SELECT m.villager_id,m.locale,m.label,s.text_raw FROM villager_motto m JOIN villager_motto_source s USING(locale,label) WHERE s.text_plain IS NULL").fetchall():
  assert loc=='JPja'
  plain,tags=ruby_plain(text);assert tags and plain
  db.execute('UPDATE villager_motto_source SET text_plain=? WHERE locale=? AND label=?',(plain,loc,label))
  db.execute('INSERT INTO villager_motto_ruby VALUES(?,?,?)',(i,loc,json.dumps(tags,ensure_ascii=False,separators=(',',':'))));ruby+=1
 counts=dict(db.execute('SELECT role,count(*) FROM villager_room_item GROUP BY role'))
 assert counts=={'wallpaper':417,'flooring':417,'room_music':417,'workbench_candidate':417,'kitchen_candidate':417,'placement':6003},counts
 assert ruby==390 and db.execute('SELECT count(*) FROM villager_motto_catalog WHERE motto IS NOT NULL').fetchone()[0]==5838
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
 with (out/'villager_room_items.csv').open('w',encoding='utf-8-sig',newline='') as f:
  c=db.execute('SELECT r.*,i.name_cn,i.native_kind FROM villager_room_item r JOIN item_catalog i ON i.id=r.item_id ORDER BY villager_id,role,ordinal');w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
 with (out/'villager_mottos.csv').open('w',encoding='utf-8-sig',newline='') as f:
  c=db.execute('SELECT p.label,m.villager_id,m.locale,m.motto,m.member,m.control_count FROM villager_motto_catalog m JOIN villager_v2_profile p USING(villager_id) ORDER BY m.villager_id,m.locale');w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
 db.commit();db.close()
 proof={'room_item_counts':counts,'total_room_item_links':sum(counts.values()),'motto_displayable':5838,'ruby_rows':ruby,'style_candidates':STYLE,'style_crosscheck':{'matches':412,'conflicts':1,'uncovered':4,'comparison_source_blob':'62dae47bcfba4eb2dc33122ca2c3ab309fd45607','conflict':'mnk09','permutations_checked':720,'runner_up_matches':294},'db_sha256':sha(p),'runtime_verified':False}
 (out/'summary.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n');print(json.dumps(proof))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.base,a.out)
