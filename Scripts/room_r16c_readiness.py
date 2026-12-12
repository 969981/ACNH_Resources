#!/usr/bin/env python3
"""R16C exact tuple readiness and bounded room-completion-first planning.
A plan is never counted as a converted resource. Missing aliases and non-Ftr
models remain explicit blockers until a verified converter is available.
"""
import argparse,collections,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def main(req,paths,prior,converted,display,textures,surface_core,out):
 out.mkdir(parents=True,exist_ok=True);rooms=read(req/'room_requirements.json');models=read(req/'model_requirements.json');idx={r['model']:r['item_id'] for r in models}
 keys={(r['item_id'],r['free_param'],r['additional_param']):dict(batch=r['batch'],file=r['file'],sha256=r['sha256']) for r in read(prior/'color_key_index.json')}
 assert len(keys)==1580
 for folder,batch in [(converted,'batch16'),(display,'display')]:
  for r in read(folder/'color_variants.json'):
   if r['status']!='color_preview':continue
   k=(idx[r['model']],r['free_param'],r['additional_param']);assert k not in keys;keys[k]=dict(batch=batch,file=r['file'],sha256=r['sha256'])
 ids={k[0] for k in keys};surf={r['target'] for p in textures for r in read(p) if r['target'].startswith('Room') and r['name']==r['target']+'_Alb'}
 surf={r['model'] for r in read(surface_core/'RoomSurfaceCore.v2.json') if r['status']=='standard_albedo_preview_validated'};assert len(surf)==307
 allpaths=read(paths/'OriginalRoomAssetPathCore.v1.json');pidx={(r['role'],r['item_id']):r for r in allpaths}
 attempted={idx[r['model']] for r in read(converted/'color_variants.json')}
 # Standard slots only; no native dynamic shader equivalence.
 bindings=[]
 for n,batch,suffix in [('RoomSpWallStadium00',6,'_Alb.0'),('RoomSpWallWrestling00',7,'_Alb.0'),('RoomSpWallSeaView00',6,'_Alb')]:
  mats=read(textures[batch].parent/'material_refs.json');tex=read(textures[batch]);evidence=[]
  for model,mat in [(n+'Wall','mDummyWall'),(n+'EntranceNml2m','mDummyWall'),(n+'EntranceNml2m','mDummyLanding')]:
   matches=[x for x in mats if x['model']==model and x['material']==mat and x['target']==n];assert len(matches)==1
   names=matches[0]['texture_refs'];assert n+suffix in names
   hits=[x for x in tex if x['target']==n and x['name']==n+suffix];assert len(hits)==1
   evidence.append(dict(model=model,material=mat,texture=n+suffix,pixel_sha256=hits[0]['pixel_sha256'],original_refs=names))
  bindings.append(dict(surface=n,slots=evidence,runtime_verified=False,scope='standard wall and entrance base Albedo only; additional textures retained without dynamic binding'))
  surf.add(n)
 save(out/'special_surface_bindings.json',bindings)
 shader_blocked={idx[n] for n in ('FtrIcePillar','FtrIceScreen','FtrIceTableL')}
 eligible={r['item_id']:r for r in allpaths if r['role']=='placement' and r['kind']=='Ftr' and r['status']=='exact_base' and r['item_id'] not in ids and r['item_id'] not in attempted and r['item_id'] not in shader_blocked}
 available_surface={r['item_id']:r for r in allpaths if r['role']=='surface' and r['status']=='exact_base' and r['model'] not in surf}
 rows=[];cnt=collections.Counter();missscore=collections.Counter();sscore=collections.Counter()
 for r in rooms:
  missing=[p for p in r['placements'] if (p['item_id'],p['free_param_u32'],p['additional_param']) not in keys]
  ms=[r['surfaces'][k]['item_id'] for k in ('floor','wall') if r['surfaces'][k]['model'] not in surf]
  need=set(p['item_id'] for p in missing);block=[]
  for item in sorted(need):
   if item not in eligible:
    p=pidx['placement',item];block.append(dict(item_id=item,model=p['model'],reason='gradient_shader_unresolved' if item in shader_blocked else 'existing_model_missing_variant' if item in ids else 'batch16_conversion_gap' if item in attempted else 'non_furniture_or_unresolved_path',path_status=p['status']))
  for item in ms:
   if item not in available_surface:block.append(dict(item_id=item,reason='unresolved_surface_path'))
  gaps=len(missing)+len(ms)
  cnt.update(actual=len(r['placements']),ready=len(r['placements'])-len(missing),both_surfaces=int(not ms),full_furniture=int(not missing),full_resources=int(not gaps))
  if gaps:
   for i in need:missscore[i]+=1/gaps
   for i in ms:sscore[i]+=1/gaps
  rows.append(dict(npc=r['npc'],actual=len(r['placements']),ready=len(r['placements'])-len(missing),missing=missing,missing_model_ids=sorted(need),missing_surface_ids=ms,total_resource_gaps=gaps,blockers=block,runtime_verified=False))
 assert len(rows)==417 and cnt==dict(actual=5173,ready=4682,both_surfaces=417,full_furniture=282,full_resources=282) and len(keys)==1675 and len(ids)==643 and len(surf)==307
 # Reserve up to 24 furniture and 12 surfaces for rooms with few unresolved resources.
 selected_models=set();selected_surfaces=set();target_rooms=[]
 candidates=[r for r in rows if r['total_resource_gaps'] and not r['blockers']]
 while candidates:
  feasible=[]
  for r in candidates:
   m=set(r['missing_model_ids'])-selected_models;s=set(r['missing_surface_ids'])-selected_surfaces
   if len(selected_models|m)<=24 and len(selected_surfaces|s)<=12:
    feasible.append((len(m)+len(s),r['total_resource_gaps'],r['npc'],r))
  if not feasible:break
  _,_,_,r=min(feasible,key=lambda x:x[:3]);selected_models.update(r['missing_model_ids']);selected_surfaces.update(r['missing_surface_ids']);target_rooms.append(r['npc']);candidates.remove(r)
 # Remaining model quota is high-frequency. Surface quota uses deficit weights.
 targeted_models=sorted(selected_models);targeted_surfaces=sorted(selected_surfaces)
 for p in sorted(eligible.values(),key=lambda x:(-x['instance_count'],-missscore[x['item_id']],x['item_id'])):
  if len(selected_models)>=32:break
  selected_models.add(p['item_id'])
 for kind in ('floor','wall'):
  for p in sorted((p for p in available_surface.values() if p['kind']==kind),key=lambda x:(-sscore[x['item_id']],-x['instance_count'],x['item_id'])):
   if sum(available_surface[i]['kind']==kind for i in selected_surfaces)>=12:break
   selected_surfaces.add(p['item_id'])
 targets=[eligible[i] for i in sorted(selected_models)];surfaces=[available_surface[i] for i in sorted(selected_surfaces)]
 selected={p['path']:p for r in targets+surfaces for p in r['base_sources']+r['variant_candidates']}
 potential=[r['npc'] for r in rows if r['total_resource_gaps'] and not r['blockers'] and set(r['missing_model_ids'])<=selected_models and set(r['missing_surface_ids'])<=selected_surfaces]
 batch=dict(targets=targets,surfaces=surfaces,clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda x:x['path']),target_rooms=target_rooms,potential_room_completions=potential,planning_only=True,runtime_verified=False)
 assert len(targets)<=32 and len(surfaces)<=24 and set(target_rooms)<=set(potential)
 save(out/'batch17.json',batch);(out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
 save(out/'room_readiness.json',rows);save(out/'color_key_index.json',[dict(item_id=k[0],free_param=k[1],additional_param=k[2],**v) for k,v in sorted(keys.items())])
 save(out/'near_completion.json',sorted(rows,key=lambda x:(x['total_resource_gaps'],x['npc']))[:40])
 report=dict(cnt,rooms=len(rows),geometry_model_ids_with_color=len(ids),color_keys=len(keys),surfaces=len(surf),batch17_models=len(targets),batch17_surfaces=len(surfaces),batch17_paths=len(selected),batch17_targeted_models=len(targeted_models),batch17_targeted_surfaces=len(targeted_surfaces),batch17_potential_room_completions=potential,batch17_model_placements=sum(p['instance_count'] for p in targets),runtime_verified=False)
 assert report['batch17_paths']==175 and report['batch17_targeted_models']==23 and report['batch17_targeted_surfaces']==0 and report['batch17_model_placements']==71 and len(potential)==19 and not surfaces,report
 save(out/'report.json',report)
 db=sqlite3.connect(out/'room_readiness.sqlite3');db.execute('CREATE TABLE room(npc TEXT PRIMARY KEY,actual INTEGER,ready INTEGER,total_resource_gaps INTEGER,record_json TEXT)');db.executemany('INSERT INTO room VALUES(?,?,?,?,?)',[(r['npc'],r['actual'],r['ready'],r['total_resource_gaps'],json.dumps(r,ensure_ascii=False)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report,ensure_ascii=False));print('NEAR_COMPLETION',json.dumps([(r['npc'],r['total_resource_gaps'],r['missing_model_ids'],r['missing_surface_ids'],r['blockers']) for r in sorted(rows,key=lambda x:(x['total_resource_gaps'],x['npc']))[:10]],ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('req','paths','prior','converted','display','surface-core','out'):p.add_argument('--'+a,type=Path,required=True)
 p.add_argument('--textures',nargs='+',type=Path,required=True);a=p.parse_args();main(a.req,a.paths,a.prior,a.converted,a.display,a.textures,a.surface_core,a.out)
