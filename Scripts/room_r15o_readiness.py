#!/usr/bin/env python3
"""Exact color readiness and two alternative next-batch rankings."""
import argparse,collections,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def main(req,paths,prior,batch02,textures,out):
 out.mkdir(parents=True,exist_ok=True);rooms=read(req/'room_requirements.json');models=read(req/'model_requirements.json');idx={r['model']:r['item_id'] for r in models};rows=[];keys={}
 for x in read(prior/'color_key_index.json'):keys[(x['item_id'],x['free_param'],x['additional_param'])]=dict(batch=x['batch'],file=x['file'],sha256=x['sha256'])
 assert len(keys)==309
 for x in read(batch02/'color_variants.json'):
  if x['status']!='color_preview':continue
  k=(idx[x['model']],x['free_param'],x['additional_param']);assert k not in keys;keys[k]=dict(batch='batch02',file=x['file'],sha256=x['sha256'])
 ids={k[0] for k in keys};surf={x['target'] for t in textures for x in read(t) if x['target'].startswith('Room') and x['name']==x['target']+'_Alb'};cnt=collections.Counter();missing_score=collections.Counter();surface_score=collections.Counter()
 for r in rooms:
  missing=[x for x in r['placements'] if (x['item_id'],x['free_param_u32'],x['additional_param']) not in keys];s={k:r['surfaces'][k]['model'] in surf for k in ('wall','floor')};m=len(missing)+sum(not v for v in s.values());n=len(r['placements'])-len(missing)
  cnt.update(actual=len(r['placements']),ready=n,both_surfaces=int(all(s.values())),full_furniture=int(not missing),full_resources=int(m==0))
  if m:
   for item in {x['item_id'] for x in missing}:missing_score[item]+=1/m
   for k,ok in s.items():
    if not ok:surface_score[r['surfaces'][k]['model']]+=1/m
  rows.append(dict(npc=r['npc'],actual=len(r['placements']),ready=n,surfaces=s,missing=missing,total_resource_gaps=m,runtime_verified=False))
 assert len(keys)==455 and len(ids)==104 and len(surf)==52 and cnt==dict(actual=5173,ready=2009,both_surfaces=84,full_furniture=2,full_resources=2)
 allpaths=read(paths/'OriginalRoomAssetPathCore.v1.json');eligible=[r for r in allpaths if r['role']=='placement' and r['kind']=='Ftr' and r['status']=='exact_base' and r['item_id'] not in ids]
 freq=sorted(eligible,key=lambda r:(-r['instance_count'],r['item_id']))[:32]
 close=sorted(eligible,key=lambda r:(-missing_score[r['item_id']],-r['instance_count'],r['item_id']))[:32]
 surfaces=[]
 for k in ('floor','wall'):surfaces+=sorted([r for r in allpaths if r['role']=='surface' and r['kind']==k and r['model'] not in surf and r['status']=='exact_base'],key=lambda r:(-surface_score[r['model']],-r['instance_count'],r['item_id']))[:12]
 selected={p['path']:p for r in freq+surfaces for p in r['base_sources']+r['variant_candidates']};batch=dict(targets=freq,surfaces=surfaces,clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda r:r['path']),runtime_verified=False)
 save(out/'batch03.json',batch);(out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
 save(out/'near_completion_rank.json',[dict(model=r['model'],item_id=r['item_id'],score=missing_score[r['item_id']],instance_count=r['instance_count']) for r in close]);save(out/'room_readiness.json',rows);save(out/'color_key_index.json',[dict(item_id=k[0],free_param=k[1],additional_param=k[2],**v) for k,v in sorted(keys.items())]);report=dict(cnt,rooms=len(rows),color_keys=len(keys),geometry_models=len(ids),surfaces=len(surf),batch03_targets=len(freq),batch03_placements=sum(r['instance_count'] for r in freq),batch03_paths=len(selected),runtime_verified=False);assert report['batch03_placements']==419 and report['batch03_paths']==218;save(out/'report.json',report)
 db=sqlite3.connect(out/'room_readiness.sqlite3');db.execute('CREATE TABLE room(npc TEXT PRIMARY KEY,actual INTEGER,ready INTEGER,total_resource_gaps INTEGER,record_json TEXT)');db.executemany('INSERT INTO room VALUES(?,?,?,?,?)',[(r['npc'],r['actual'],r['ready'],r['total_resource_gaps'],json.dumps(r,ensure_ascii=False)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close();print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('req','paths','prior','batch02','out'):p.add_argument('--'+a,type=Path,required=True)
 p.add_argument('--textures',nargs='+',type=Path,required=True);a=p.parse_args();main(a.req,a.paths,a.prior,a.batch02,a.textures,a.out)
