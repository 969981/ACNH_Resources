#!/usr/bin/env python3
"""Decode every matching original NpcHouse/NpcRoom BYML inside StaticParam.pack."""
import argparse,hashlib,json,sqlite3,sys,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Scripts'))
from acnh_formats import parse_sarc,parse_byml
BASE='d7d88191167e259b043745fe70d1043f65d710da14829cef46e9d0b99ebaa860'
PACK='e10617820db06889e1638499478da0de_NCA/1/Pack/StaticParam.pack'
def sha(b):return hashlib.sha256(b).hexdigest()
def build(root,base,out):
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3';assert not p.exists();b=base.read_bytes();assert sha(b)==BASE;p.write_bytes(b)
 db=sqlite3.connect(p);db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""CREATE TABLE villager_house_byml(villager_id INTEGER NOT NULL REFERENCES villager(id),family TEXT NOT NULL,member TEXT UNIQUE NOT NULL,member_sha256 TEXT NOT NULL,pack_sha256 TEXT NOT NULL,root_json TEXT NOT NULL,PRIMARY KEY(villager_id,family));""")
 labels=dict(db.execute('SELECT label,villager_id FROM villager_v2_profile'))
 pack=(root/PACK).read_bytes();_,members=parse_sarc(pack)
 index=dict(members);counts=collections.Counter();samples={};key_stats=collections.Counter()
 for label,i in sorted(labels.items()):
  for family in ('NpcRoom','NpcHouse'):
   name='Param/'+family+'/'+label+'.byml';raw=index[name];doc=parse_byml(raw);value=doc['root']
   assert isinstance(value,dict),(name,type(value))
   counts[family]+=1
   db.execute('INSERT INTO villager_house_byml VALUES(?,?,?,?,?,?)',(i,family,name,sha(raw),sha(pack),json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)))
   for key in value:key_stats[(family,key)]+=1
   if label in ('cat23','ant00','squ17','der12'):samples[name]=value
   if family=='NpcRoom':db.execute("UPDATE villager_house_template SET room_resource_candidate=?,layout_status='original_byml_decoded' WHERE villager_id=?",(name,i))
 assert counts=={'NpcRoom':417,'NpcHouse':417}
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
 db.commit();db.close()
 report={'pack_sha256':sha(pack),'pack_members':len(members),'decoded':dict(counts),'top_level_keys':{f+':'+k:v for (f,k),v in sorted(key_stats.items())},'samples':samples,'db_sha256':sha(p.read_bytes()),'runtime_verified':False}
 (out/'house_byml_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='samples'},ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.root,a.base,a.out)
