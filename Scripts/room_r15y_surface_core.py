#!/usr/bin/env python3
"""Audit exact 307 floor/wall identities and original standard shell material slots."""
import argparse,collections,hashlib,io,json,sqlite3
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r15j_builder import shell,single,parse
from room_r15h_texture_core import fmat_refs
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main(req,raws,texdirs,out):
 out.mkdir(parents=True,exist_ok=True); glb=out/'glb';glb.mkdir(exist_ok=True)
 req=[r for r in read(req) if r['role'] in ('floor','wall')]; assert len(req)==307
 names={r['model'] for r in req};sources={};textures=collections.defaultdict(list)
 for p in raws:
  for r in read(p/('asset_evidence.json' if (p/'asset_evidence.json').exists() else 'batch01_evidence.json')):
   if r['stem'] not in names:continue
   for m in r['leaves']:
    if m['format'] not in ('bfres','bntx'):continue
    if 'file' not in m:m=dict(m,**m['bntx'])
    f=p/'raw'/m['file'];b=f.read_bytes();assert sha(b)==m['sha256'];k=r['stem'];s=sources.setdefault(k,{})
    if m['format'] in s:assert s[m['format']][0]['sha256']==m['sha256']
    else:s[m['format']]=(m,f,r['path'])
 for p in texdirs:
  for t in read(p/'texture_catalog.json'):
   if t['target'] in names:textures[t['target']].append((t,p/'png'/t['file']))
 rows=[]
 for r in req:
  n=r['model'];suffix='_Alb.0' if n in ('RoomSpWallStadium00','RoomSpWallWrestling00') else '_Alb';row=dict(**r,status='unresolved',runtime_verified=False);rows.append(row)
  try:
   hits=[(t,p) for t,p in textures[n] if t['name']==n+suffix];assert hits and len({t['pixel_sha256'] for t,p in hits})==1,(n,'albedo')
   t,p=hits[0];b=p.read_bytes();assert sha(b)==t['png_sha256'] and sha(Image.open(io.BytesIO(b)).tobytes())==t['pixel_sha256'];row.update(albedo=t['name'],pixel_sha256=t['pixel_sha256'],png_sha256=t['png_sha256'],texture_refs=sorted({x['name'] for x,p in textures[n]}))
   s=sources[n];assert s;row['sources']=[dict(format=k,sha256=m['sha256'],path=path) for k,(m,f,path) in sorted(s.items())]
   if n.startswith('RoomSp'):
    m,f,path=s['bfres'];raw=f.read_bytes();models,audit=shell(raw);refs={(v['model'],v['material']):v['texture_refs'] for v in fmat_refs(raw)};mods=[n+'Wall',n+'EntranceNml2m'] if r['role']=='wall' else [n+'Floor6x6'];row['modules']=[]
    for mod in mods:
     parts=models[mod];expected={'mDummyWall','mDummyLanding'} if r['role']=='wall' else {'mFloor','mDummyFloor','mOutside'};selected=[p for p in parts if p[1] in expected];mats={p[1] for p in selected};assert selected and ('mDummyWall' in mats if r['role']=='wall' else bool(mats&{'mFloor','mDummyFloor'}))
     assert all(t['name'] in refs[(mod,mat)] for mat in mats),(mod,mats);data=single(selected,{mat:b for mat in mats});dest=glb/(mod+'.glb');dest.write_bytes(data);scene=trimesh.load(dest,force='scene',process=False);tri=sum(len(x.faces) for x in scene.geometry.values());assert tri==sum(len(p[3]) for p in selected) and np.isfinite(scene.bounds).all();row['modules'].append(dict(model=mod,slots={mat:refs[(mod,mat)] for mat in sorted(mats)},triangles=tri,sha256=sha(data),file=dest.name))
   row['status']='standard_albedo_preview_validated'
  except (AssertionError,KeyError,ValueError,IndexError) as e:row['error']=repr(e)
 report=dict(total=len(rows),ready=sum(r['status']=='standard_albedo_preview_validated' for r in rows),special=sum(r['model'].startswith('RoomSp') for r in rows),standard_modules=sum(len(r.get('modules',[])) for r in rows),errors=[(r['model'],r.get('error')) for r in rows if r['status']!='standard_albedo_preview_validated'],runtime_verified=False)
 save(out/'RoomSurfaceCore.v2.json',rows);save(out/'report.json',report)
 db=sqlite3.connect(out/'RoomSurfaceCore.v2.sqlite3');db.execute('DROP TABLE IF EXISTS surface');db.execute('CREATE TABLE surface(item_id INTEGER PRIMARY KEY, role TEXT, model TEXT, status TEXT, record_json TEXT)');db.executemany('INSERT INTO surface VALUES(?,?,?,?,?)',[(r['item_id'],r['role'],r['model'],r['status'],json.dumps(r,ensure_ascii=False)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close();print(json.dumps(report))
 assert (report['total'],report['ready'],report['special'],report['standard_modules'])==(307,307,47,83) and not report['errors'],report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--req',type=Path,required=True);p.add_argument('--raws',type=Path,nargs='+',required=True);p.add_argument('--texdirs',type=Path,nargs='+',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.req,a.raws,a.texdirs,a.out)
