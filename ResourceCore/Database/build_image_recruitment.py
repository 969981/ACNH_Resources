#!/usr/bin/env python3
"""ResourceCore image index and valid-actor recruitment static rules.
Git tree presence is not pixel or runtime selection verification.
"""
import argparse,collections,csv,gzip,hashlib,json,shutil,sqlite3,subprocess,zipfile
from pathlib import Path
BASE='df80db8a559f541d2126abde13fc4d3eb454d5a43a2eca70e53101012a4715ec'
ART='98874de045b29a4f937ee2c89b2264f47605d6bb5adac1496098ee0e02c38f1e'
DOCS={
'derived/3.0.3/npc_event_flags/r102/README.md':'ff7e4ffd6a21d82bb0feb9c088f8c35bcad3390c',
'derived/3.0.3/npc_event_flags/r103/README.md':'ec8a2147ed247a45f9ccf4e0b86ddce2377fbb75',
'derived/3.0.3/ghidra12.2/c/9b/02209b90.c':'722b137a015d78a3747ed9805bc004b6b7ccad25',
'derived/3.0.3/ghidra12.2/c/fb/0070fb10.c':'f3c0043d2535520bcf7689afe340e0d44e2a7f22'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(b):return hashlib.sha1(('blob %d\0'%len(b)).encode()+b).hexdigest()
def export(db,out,n,q):
 c=db.execute(q)
 with (out/n).open('w',encoding='utf-8-sig',newline='') as f:w=csv.writer(f);w.writerow([x[0] for x in c.description]);w.writerows(c)
def run(root,artifact,out):
 out.mkdir(parents=True,exist_ok=True);p=out/'ACNHResourceCore.sqlite3'
 with gzip.open(root/'ResourceCore/Database/behavior-output/ACNHResourceCore.sqlite3.gz','rb') as src,p.open('wb') as dst:shutil.copyfileobj(src,dst)
 assert sha(p)==BASE and sha(artifact)==ART
 db=sqlite3.connect(p);db.execute('PRAGMA foreign_keys=ON')
 assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
 db.executescript("""
 CREATE TABLE image_asset(path TEXT PRIMARY KEY,git_blob_sha TEXT,tree_present INTEGER NOT NULL CHECK(tree_present IN(0,1)),historical_png_sha256 TEXT,historical_source_rom_path TEXT,historical_source_rom_sha256 TEXT,byte_verification_status TEXT NOT NULL);
 CREATE TABLE item_image(item_id INTEGER REFERENCES item(id),family TEXT NOT NULL,path TEXT NOT NULL REFERENCES image_asset(path),mapping_evidence TEXT NOT NULL,runtime_selection_verified INTEGER NOT NULL CHECK(runtime_selection_verified=0),PRIMARY KEY(item_id,family));
 CREATE TABLE villager_image(villager_id INTEGER REFERENCES villager(id),family TEXT NOT NULL,path TEXT NOT NULL REFERENCES image_asset(path),mapping_evidence TEXT NOT NULL,runtime_selection_verified INTEGER NOT NULL CHECK(runtime_selection_verified=0),PRIMARY KEY(villager_id,family,path));
 CREATE TABLE recruitment_native_source(path TEXT PRIMARY KEY,blob_sha TEXT NOT NULL,sha256 TEXT NOT NULL,grade TEXT NOT NULL);
 CREATE TABLE villager_collab_query(villager_id INTEGER REFERENCES villager(id),selector TEXT NOT NULL,valid_actor_case INTEGER NOT NULL CHECK(valid_actor_case IN(0,1)),invalid_actor_case INTEGER NOT NULL CHECK(invalid_actor_case=1),evidence_status TEXT NOT NULL,PRIMARY KEY(villager_id,selector));
 CREATE TABLE villager_moveout_branch(villager_id INTEGER REFERENCES villager(id),node INTEGER NOT NULL,valid_actor_case INTEGER NOT NULL,target_node INTEGER NOT NULL,graph_reaches_inducement INTEGER NOT NULL,eligibility INTEGER CHECK(eligibility IS NULL),PRIMARY KEY(villager_id,node));
 CREATE VIEW item_image_catalog AS SELECT i.id,i.resource_name,i.name_cn,i.kind_id,main.path AS item_image_path,ma.tree_present AS item_image_present,closet.path AS closet_image_path,ca.tree_present AS closet_image_present,main.mapping_evidence FROM item i LEFT JOIN item_image main ON main.item_id=i.id AND main.family='item_icon' LEFT JOIN image_asset ma ON ma.path=main.path LEFT JOIN item_image closet ON closet.item_id=i.id AND closet.family='closet_icon' LEFT JOIN image_asset ca ON ca.path=closet.path;
 """)
 # Inspect Git objects, not a sparse working tree. Do not download 15k PNGs.
 head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
 tree={}
 for entry in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--','assets/images'],cwd=root).split(b'\0'):
  if not entry:continue
  meta,path=entry.split(b'\t',1);mode,typ,oid=meta.decode().split()
  if typ=='blob':tree[path.decode('utf-8')]=oid
 def add_asset(path,png=None,rom=None,romsha=None):
  assert path.startswith('assets/images/') and path.endswith('.png') and '..' not in Path(path).parts
  oid=tree.get(path)
  existing=db.execute('SELECT historical_png_sha256,historical_source_rom_path,historical_source_rom_sha256 FROM image_asset WHERE path=?',(path,)).fetchone()
  if existing:
   if png:
    assert existing[0] in (None,png) and existing[1] in (None,rom) and existing[2] in (None,romsha)
    db.execute('UPDATE image_asset SET historical_png_sha256=?,historical_source_rom_path=?,historical_source_rom_sha256=? WHERE path=?',(png,rom,romsha,path))
   return
  db.execute('INSERT INTO image_asset VALUES(?,?,?,?,?,?,?)',(path,oid,int(oid is not None),png,rom,romsha,'git_tree_presence_only' if oid else 'reference_not_found_in_tree'))
 with zipfile.ZipFile(artifact) as z:
  assert z.testzip() is None
  rows=json.loads(z.read('web_db_multi_v2.json'));villagers=json.loads(z.read('villager_db_multi_v2.json'))
 ids=dict(db.execute('SELECT id,resource_name FROM item'));assert len(rows)==len(ids)==11178
 assert {r['id'] for r in rows}==set(ids)
 counts=collections.Counter()
 for r in rows:
  i=r['id'];assert r['res_name']==ids[i]
  for k,f in [('image_path','item_icon'),('closet_image_path','closet_icon')]:
   path=r[k]
   if not path:continue
   add_asset(path);counts[f]+=1
   evidence=r['image_selection_evidence'] if f=='item_icon' else 'original_artifact_closet_path_reference'
   assert evidence
   db.execute('INSERT INTO item_image VALUES(?,?,?,?,0)',(i,f,path,evidence))
 assert counts=={'item_icon':10405,'closet_icon':5422}
 assert len(villagers)==417
 for r in villagers:
  i=r['unique_id'];assert db.execute('SELECT res_name FROM villager WHERE id=?',(i,)).fetchone()==(r['ResName'],)
  for im in r['native_images']:
   path=im['png_path'];add_asset(path,im['png_sha256'],im['source_rom_path'],im['source_rom_sha256'])
   db.execute('INSERT INTO villager_image VALUES(?,?,?,?,0)',(i,im['category'],path,im['mapping_evidence']))
 assert db.execute('SELECT COUNT(*) FROM villager_image').fetchone()==(1668,)
 for path,h in DOCS.items():
  f=root/path;b=f.read_bytes();assert blob(b)==h
  db.execute('INSERT INTO recruitment_native_source VALUES(?,?,?,?)',(path,h,sha(f),'prior_native_machine_code_report' if path.endswith('.md') else 'native_decompilation'))
 assert '0x1c57897d' in (root/'derived/3.0.3/ghidra12.2/c/9b/02209b90.c').read_text()
 assert 'return uVar6;' in (root/'derived/3.0.3/ghidra12.2/c/fb/0070fb10.c').read_text()
 assert '匹配时返回 0、不匹配返回 1' in (root/'derived/3.0.3/npc_event_flags/r102/README.md').read_text()
 for i,c in db.execute('SELECT id,raw_collaboration FROM villager'):
  assert c in (0,1,2,3)
  for selector in ('cAny','cType1','cType2','cType3'):
   value=int(c==0) if selector=='cAny' else int(c!=int(selector[-1]))
   db.execute('INSERT INTO villager_collab_query VALUES(?,?,?,?,?)',(i,selector,value,1,'R102_R103_valid_actor_static'))
  for node in (111,112,113):
   case=int(c==0)
   target,reaches=db.execute('SELECT target_node,reaches_inducement FROM villager_event_branch WHERE source_node=? AND case_value=?',(node,case)).fetchone()
   db.execute('INSERT INTO villager_moveout_branch VALUES(?,?,?,?,?,NULL)',(i,node,case,target,reaches))
 assert db.execute('SELECT COUNT(*) FROM villager_moveout_branch WHERE graph_reaches_inducement=1').fetchone()==(814,)
 assert db.execute('SELECT COUNT(*) FROM villager_moveout_branch WHERE eligibility IS NOT NULL').fetchone()==(0,)
 db.commit();assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
 queries={'item_image_catalog.csv':'SELECT * FROM item_image_catalog ORDER BY id','image_assets.csv':'SELECT * FROM image_asset ORDER BY path','villager_images.csv':'SELECT * FROM villager_image ORDER BY villager_id,family,path','villager_collab_queries.csv':'SELECT * FROM villager_collab_query ORDER BY villager_id,selector','villager_moveout_branches.csv':'SELECT * FROM villager_moveout_branch ORDER BY villager_id,node','missing_item_images.csv':'SELECT i.id,i.resource_name,i.name_cn,k.key AS kind FROM item i JOIN item_kind k ON k.id=i.kind_id LEFT JOIN item_image a ON a.item_id=i.id AND a.family=\'item_icon\' WHERE a.path IS NULL ORDER BY i.id','missing_image_paths.csv':'SELECT * FROM image_asset WHERE tree_present=0 ORDER BY path'}
 for n,q in queries.items():export(db,out,n,q)
 summary={t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ['item','villager','recipe','item_image','image_asset','villager_image','villager_collab_query','villager_moveout_branch']}
 summary.update(item_image_family_counts=dict(counts),item_image_present_counts=dict(db.execute('SELECT family,SUM(tree_present) FROM item_image JOIN image_asset USING(path) GROUP BY family')),missing_item_main_reference=11178-counts['item_icon'],missing_asset_paths=db.execute('SELECT COUNT(*) FROM image_asset WHERE tree_present=0').fetchone()[0],villager_branch_reachability=[list(x) for x in db.execute('SELECT v.collaboration_group,b.node,b.valid_actor_case,b.graph_reaches_inducement,COUNT(*) FROM villager_moveout_branch b JOIN villager v ON v.id=b.villager_id GROUP BY 1,2,3,4 ORDER BY 1,2')],source_tree_commit=head,integrity_check='ok',foreign_key_violations=0,runtime_verified=False,release_status='research_preview')
 db.close();(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
 (out/'manifest.json').write_text(json.dumps({'schema':'acnh-resource-core-v1-image-recruitment-preview','base_sha256':BASE,'artifact_sha256':ART,'files_sha256':{f.name:sha(f) for f in sorted(out.iterdir()) if f.is_file() and f.name!='manifest.json'},'runtime_verified':False},indent=2)+'\n')
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--artifact',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.artifact,a.out)
