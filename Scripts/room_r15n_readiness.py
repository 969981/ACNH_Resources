#!/usr/bin/env python3
"""Join exact color variant keys and schedule the next bounded asset batch."""
import argparse,collections,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def main(req,paths,pilot,pt,converted,expanded,out):
 out.mkdir(parents=True,exist_ok=True);rooms=read(req/'room_requirements.json');models=read(req/'model_requirements.json');paths=read(paths/'OriginalRoomAssetPathCore.v1.json');idx={r['model']:r['item_id'] for r in models};rp={(r['npc'],p['ordinal']):p for r in rooms for p in r['placements']};ready={}
 def key(p):return p['item_id'],p['free_param_u32'],p['additional_param']
 for r in read(pilot/'color_geometry.json'):
  if r['status']!='albedo_preview_validated':continue
  k=key(rp[r['npc'],r['ordinal']]);assert k[0]==idx[r['model']];ready[k]=dict(batch='pilot',file=r['file'],sha256=r['sha256'])
 for r in read(converted/'color_variants.json'):
  if r['status']!='color_preview':continue
  k=(idx[r['model']],r['free_param'],r['additional_param']);assert k not in ready;ready[k]=dict(batch='batch01',file=r['file'],sha256=r['sha256'])
 assert len(ready)==205
 for r in read(expanded/'color_variants.json'):
  assert r['status']=='color_preview';k=(r['item_id'],r['free_param'],r['additional_param']);assert idx[r['model']]==k[0];ready[k]=dict(batch='pilot_expanded',file=r['file'],sha256=r['sha256'])
 ids={k[0] for k in ready};surf={r['target'] for r in read(pt/'texture_catalog.json')+read(converted/'texture_catalog.json') if r['target'].startswith('Room') and r['name']==r['target']+'_Alb'};rows=[];cnt=collections.Counter()
 for r in rooms:
  p=r['placements'];n=sum(key(q) in ready for q in p);g=sum(q['item_id'] in ids for q in p);s={k:r['surfaces'][k]['model'] in surf for k in ('wall','floor')};ok=all(s.values());cnt.update(dict(actual=len(p),geometry=g,exact_variant=n,full_geometry=int(g==len(p)),full_variant=int(n==len(p)),both_surfaces=int(ok),full_resources=int(ok and n==len(p))));rows.append(dict(npc=r['npc'],actual=len(p),geometry=g,exact_variant=n,surfaces=s,missing=[dict(**q,geometry_available=q['item_id'] in ids) for q in p if key(q) not in ready],runtime_verified=False))
 assert len(ready)==309 and len(ids)==72 and len(surf)==28 and cnt==dict(actual=5173,geometry=1421,exact_variant=1421,full_geometry=2,full_variant=2,both_surfaces=44,full_resources=2),cnt
 targets=sorted((r for r in paths if r['role']=='placement' and r['kind']=='Ftr' and r['item_id'] not in ids and r['status']=='exact_base'),key=lambda r:(-r['instance_count'],r['item_id']))[:32];surfaces=[]
 for kind in ('floor','wall'):surfaces+=sorted((r for r in paths if r['role']=='surface' and r['kind']==kind and r['model'] not in surf and r['status']=='exact_base'),key=lambda r:(-r['instance_count'],r['item_id']))[:12]
 selected={p['path']:p for r in targets+surfaces for p in r['base_sources']+r['variant_candidates']};affected={p['npc'] for r in models if r['item_id'] in {t['item_id'] for t in targets} for p in r['instances']};batch=dict(targets=targets,surfaces=surfaces,clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda r:r['path']),runtime_verified=False);assert len(targets)==32 and sum(r['instance_count'] for r in targets)==588 and len(affected)==287
 save(out/'batch02.json',batch);(out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)));save(out/'room_readiness.json',rows);save(out/'color_key_index.json',[dict(item_id=k[0],free_param=k[1],additional_param=k[2],**v) for k,v in sorted(ready.items())]);report=dict(cnt,rooms=len(rows),color_keys=len(ready),geometry_models=len(ids),surfaces=len(surf),batch02_targets=len(targets),batch02_placements=588,batch02_rooms=len(affected),batch02_surfaces=len(surfaces),batch02_paths=len(selected),runtime_verified=False);save(out/'report.json',report)
 db=sqlite3.connect(out/'room_readiness.sqlite3');db.execute('CREATE TABLE room(npc TEXT PRIMARY KEY,actual INTEGER,geometry INTEGER,exact_variant INTEGER,record_json TEXT)');db.executemany('INSERT INTO room VALUES(?,?,?,?,?)',[(r['npc'],r['actual'],r['geometry'],r['exact_variant'],json.dumps(r,ensure_ascii=False)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close();print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('req','paths','pilot','pt','converted','expanded','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.req,a.paths,a.pilot,a.pt,a.converted,a.expanded,a.out)
