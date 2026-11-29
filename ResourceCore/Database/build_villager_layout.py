#!/usr/bin/env python3
"""Decode typed original BYML fields; preserve raw coordinate and item words."""
import argparse,csv,hashlib,json,sqlite3,zlib,collections
from pathlib import Path
BASE='57951d499ac18ab4a550cdfb3cda0a5b37b4066ebdf83dae428184aa02b88750'
EXTERIOR={'wall':('mWall.u16','StructureHouseWallParam.csv'),'roof':('mRoof.u16','StructureHouseRoofParam.csv'),'door':('mDoor.u16','StructureHouseDoorParam.csv'),'shape':('mShape.u16','StructureHouseShapeParam.csv')}
SOURCES={'StructureHouseWallParam.csv':'70d91b79e2e5f2690556c67c5bff9066cd5efaaa','StructureHouseRoofParam.csv':'dddfebad1df360add6aed625a1c893f65bc93431','StructureHouseDoorParam.csv':'97e3c6f63f8fdca422fa394582fc3d28ca047fdc','StructureHouseShapeParam.csv':'48b4315513acfea33916ee8b56ef41581718ee47'}
FIELDS={'mUnitX.u8':'e8e3d950','mUnitZ.u8':'42ea11db','mLayer.u8':'ec86704a','mFtrList[]':'b3a97a50','mItemSaveParam':'d1541039','mItemNameParam.u64':'5bc12308','mFloorRotate.u8':'e954c311','mWall.u16':'1c37a23','mRoof.u16':'d5386515','mDoor.u16':'fa8c6cfb','mShape.u16':'e343733b','mCurtain.u16':'5ba5def0','mDeco':'6e37c6ed','mWall':'3503db35','mFloor':'bc0eb310','mMusic':'cf194774','mDIYWorkbench':'3b0c4ece','mKitchen':'96be42d5'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def crc(s):return format(zlib.crc32(s.encode()),'x')
def build(root,base,out):
 assert all(crc(k)==v for k,v in FIELDS.items())
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3';assert not p.exists() and sha(base)==BASE;p.write_bytes(base.read_bytes())
 db=sqlite3.connect(p);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""
 CREATE TABLE villager_byml_field_dictionary(name TEXT PRIMARY KEY,hash TEXT NOT NULL,evidence TEXT NOT NULL);
 CREATE TABLE villager_exterior_enum(role TEXT NOT NULL,unique_id INTEGER NOT NULL,resource_name TEXT,raw_json TEXT NOT NULL,source_blob TEXT NOT NULL,PRIMARY KEY(role,unique_id));
 CREATE TABLE villager_exterior_part(villager_id INTEGER NOT NULL REFERENCES villager(id),role TEXT NOT NULL,unique_id INTEGER NOT NULL,PRIMARY KEY(villager_id,role),FOREIGN KEY(role,unique_id) REFERENCES villager_exterior_enum(role,unique_id));
 CREATE TABLE villager_house_layout(villager_id INTEGER PRIMARY KEY REFERENCES villager(id),curtain_raw INTEGER NOT NULL,deco_packed_hex TEXT NOT NULL,floor_rotate_raw INTEGER NOT NULL);
 CREATE TABLE villager_room_item_bits(villager_id INTEGER NOT NULL,role TEXT NOT NULL,ordinal INTEGER NOT NULL,unit_x INTEGER,unit_z INTEGER,layer INTEGER,system_param INTEGER NOT NULL,additional_param INTEGER NOT NULL,free_param_u32 INTEGER NOT NULL,rotation_candidate INTEGER NOT NULL,body_candidate INTEGER,pattern_source_candidate INTEGER,pattern_choice_candidate INTEGER,PRIMARY KEY(villager_id,role,ordinal),FOREIGN KEY(villager_id,role,ordinal) REFERENCES villager_room_item(villager_id,role,ordinal));
 CREATE VIEW villager_room_layout_v2 AS SELECT r.*,b.unit_x,b.unit_z,b.layer,b.system_param,b.additional_param,b.free_param_u32,b.rotation_candidate,b.body_candidate,b.pattern_source_candidate,b.pattern_choice_candidate FROM villager_room_item r JOIN villager_room_item_bits b USING(villager_id,role,ordinal);
 """)
 db.executemany('INSERT INTO villager_byml_field_dictionary VALUES(?,?,?)',[(n,h,'native_constructor_string_crc32') for n,h in FIELDS.items()])
 for role,(field,name) in EXTERIOR.items():
  f=root/'UnPack/1/Bcsv'/name;b=f.read_bytes();assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==SOURCES[name]
  with f.open(encoding='utf-8-sig',newline='') as stream:
   for row in csv.DictReader(stream):
    db.execute('INSERT INTO villager_exterior_enum VALUES(?,?,?,?,?)',(role,int(row['hash_54706054']),row.get('hash_39B5A93D') or None,json.dumps(row,ensure_ascii=False,sort_keys=True),SOURCES[name]))
 for i,r in db.execute("SELECT villager_id,root_json FROM villager_house_byml WHERE family='NpcHouse'").fetchall():
  h=next(iter(json.loads(r).values()))
  for role,(field,_) in EXTERIOR.items():db.execute('INSERT INTO villager_exterior_part VALUES(?,?,?)',(i,role,h[crc(field)]))
  room=next(iter(json.loads(db.execute("SELECT root_json FROM villager_house_byml WHERE villager_id=? AND family='NpcRoom'",(i,)).fetchone()[0]).values()))
  db.execute('INSERT INTO villager_house_layout VALUES(?,?,?,?)',(i,h[crc('mCurtain.u16')],f"{h[crc('mDeco')][crc('mItemNameParam.u64')]:016x}",room[crc('mFloorRotate.u8')]))
 for r in db.execute('SELECT r.*,c.native_kind,c.remake_id FROM villager_room_item r JOIN item_catalog c ON c.id=r.item_id').fetchall():
  w=int(r['packed_item_hex'],16);assert w&65535==r['item_id'];sys=(w>>16)&255;add=(w>>24)&255;free=(w>>32)&0xffffffff
  # NHSE bit interpretation only, restricted to furniture with remake relation.
  custom=r['native_kind']=='Ftr' and r['remake_id'] is not None
  db.execute('INSERT INTO villager_room_item_bits VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['villager_id'],r['role'],r['ordinal'],r['raw_coord_b'],r['raw_coord_a'],r['raw_coord_c'],sys,add,free,sys&3,free&7 if custom else None,(free>>3)&3 if custom else None,free>>5 if custom else None))
 counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('villager_exterior_enum','villager_exterior_part','villager_house_layout','villager_room_item_bits','villager_byml_field_dictionary')}
 assert counts['villager_exterior_part']==1668 and counts['villager_house_layout']==417 and counts['villager_room_item_bits']==8088
 assert not db.execute('PRAGMA foreign_key_check').fetchall() and db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 for name,sql in [('room_layout.csv','SELECT * FROM villager_room_layout_v2 ORDER BY villager_id,role,ordinal'),('house_exterior.csv','SELECT p.*,e.resource_name FROM villager_exterior_part p JOIN villager_exterior_enum e USING(role,unique_id) ORDER BY villager_id,role')]:
  with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
   c=db.execute(sql);w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
 stats={'counts':counts,'exterior_distinct':dict(db.execute('SELECT role,count(DISTINCT unique_id) FROM villager_exterior_part GROUP BY role')),'rotation_placement':dict(db.execute("SELECT rotation_candidate,count(*) FROM villager_room_item_bits WHERE role='placement' GROUP BY 1")),'remake_candidates':db.execute('SELECT count(*) FROM villager_room_item_bits WHERE body_candidate IS NOT NULL').fetchone()[0],'runtime_verified':False,'coordinate_names_verified':True,'world_scale_verified':False,'rotation_evidence':'NHSE Item.SystemParam low2; raw native item copy confirmed, room render consumer pending','variant_evidence':'NHSE bit candidate on Ftr with remake relation; valid combination not verified'}
 db.commit();db.close();stats['db_sha256']=sha(p);(out/'summary.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--base',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();build(x.root,x.base,x.out)
