#!/usr/bin/env python3
"""Extract native photograph motto text, and audit house resource coverage."""
import argparse,hashlib,json,sqlite3,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Scripts'))
from acnh_formats import decompress,parse_sarc,parse_msbt
LOCALES='CNzh TWzh JPja USen EUen KRko EUde EUfr EUes EUit EUnl EUru USes USfr'.split()
BASE='c97915fb05a76bb6c77748cad9d098c841f9136d884b6a088fd15dd96a32af55'
ROM='e10617820db06889e1638499478da0de_NCA/1'
def sha(b):return hashlib.sha256(b).hexdigest()
def visible(raw):
 # Decode in UTF-16 units, not Python Unicode scalar offsets.
 b=raw.encode('utf-16-le',errors='surrogatepass');i=0;out=bytearray();tags=0
 while i<len(b):
  c=int.from_bytes(b[i:i+2],'little')
  if c==14:
   assert i+8<=len(b)
   n=int.from_bytes(b[i+6:i+8],'little');assert n%2==0 and i+8+n<=len(b)
   i+=8+n;tags+=1;continue
  if c==15: # Closing tag has group/type, not text.
   assert i+6<=len(b);i+=6;tags+=1;continue
  if c!=0:out.extend(b[i:i+2])
  i+=2
 return out.decode('utf-16-le'),tags
def build(root,base,out):
 out.mkdir(parents=True,exist_ok=True);data=base.read_bytes();assert sha(data)==BASE
 p=out/'ACNHResourceCore.sqlite3';assert not p.exists();p.write_bytes(data)
 db=sqlite3.connect(p);db.execute('PRAGMA foreign_keys=ON')
 db.executescript("""CREATE TABLE villager_motto_source(locale TEXT NOT NULL,label TEXT NOT NULL,text_index INTEGER NOT NULL,text_raw TEXT NOT NULL,text_plain TEXT,control_count INTEGER NOT NULL,archive_sha256 TEXT NOT NULL,member_sha256 TEXT NOT NULL,member TEXT NOT NULL,PRIMARY KEY(locale,label));
 CREATE TABLE villager_motto(villager_id INTEGER NOT NULL REFERENCES villager(id),locale TEXT NOT NULL,label TEXT NOT NULL,PRIMARY KEY(villager_id,locale),FOREIGN KEY(locale,label) REFERENCES villager_motto_source(locale,label));
 CREATE VIEW villager_motto_catalog AS SELECT l.villager_id,l.locale,s.text_plain AS motto,s.text_raw,s.control_count,s.member,s.archive_sha256,s.member_sha256 FROM villager_motto l JOIN villager_motto_source s USING(locale,label);""")
 labels=dict(db.execute('SELECT label,villager_id FROM villager_v2_profile'))
 proof={}
 for loc in LOCALES:
  raw=(root/ROM/'Message'/('TalkSys_'+loc+'.sarc.zs')).read_bytes()
  _,members=parse_sarc(decompress(raw)[0]);matches=[(n,b) for n,b in members if n.rsplit('/',1)[-1]=='SYS_Motto.msbt'];assert len(matches)==1,(loc,[n for n,b in members])
  name,b=matches[0];entries=parse_msbt(b)['entries'];seen=set();linked=0
  for e in entries:
   label=e['label'];assert label and label not in seen;seen.add(label)
   text=e['text'];plain,tags=visible(text)
   # Keep raw control-bearing rows; avoid claiming lossless rendered text.
   db.execute('INSERT INTO villager_motto_source VALUES(?,?,?,?,?,?,?,?,?)',(loc,label,e['index'],text,plain if tags==0 and plain and '\ufffd' not in plain else None,tags,sha(raw),sha(b),name))
   if label in labels:db.execute('INSERT INTO villager_motto VALUES(?,?,?)',(labels[label],loc,label));linked+=1
  proof[loc]={'source_rows':len(entries),'linked':linked,'missing':sorted(set(labels)-seen),'archive_sha256':sha(raw),'member_sha256':sha(b)}
 paths=subprocess.check_output(['git','ls-tree','-r','--name-only','HEAD'],cwd=root,text=True).splitlines()
 room=[x for x in paths if '/NpcRoom/' in x or '/NpcHouse/' in x]
 pack=(root/ROM/'Pack/StaticParam.pack').read_bytes()
 _,members=parse_sarc(pack if pack[:4]==b'SARC' else decompress(pack)[0]);pack_matches=[n for n,b in members if 'NpcRoom' in n or 'NpcHouse' in n]
 # Music item catalog, not evidence of per-villager assignment.
 music=db.execute("SELECT count(*) FROM item_catalog WHERE native_kind='Music'").fetchone()[0]
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
 summary={'motto_locales':proof,'motto_links':db.execute('SELECT count(*) FROM villager_motto').fetchone()[0],'motto_displayable':db.execute('SELECT count(*) FROM villager_motto_catalog WHERE motto IS NOT NULL').fetchone()[0],'room_tree_paths':room,'pack_room_members':pack_matches,'pack_member_count':len(members),'music_catalog_native_kind_count':music,'runtime_verified':False}
 db.commit();db.close();summary['db_sha256']=sha(p.read_bytes())
 (out/'motto_room_audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.root,a.base,a.out)
