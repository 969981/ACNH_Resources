#!/usr/bin/env python3
"""Full native room asset requirements; not a resolved model or runtime selection catalog."""
import argparse,collections,hashlib,json
from pathlib import Path
PINS={'VillagerRoomCore.v2-static.json':'aae7ba7c12c8e0e6b0ff9e8524bfb23ba3c5e9e1d873d011c402bc80c1de6bcb','FurniturePlacementCore.v1.json':'9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2'}
def load(p):
 b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==PINS[p.name];return json.loads(b)
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def main(inp,out):
 out.mkdir(parents=True,exist_ok=True);rooms,catalog=[load(inp/n) for n in PINS];idx={r['item_id']:r for r in catalog};requirements={};surfaces={};rows=[];total=collections.Counter();variants=set()
 for r in rooms:
  n=r['npc'];raw=next(iter(r['raw']['NpcRoom'].values()));q=dict(npc=n,placements=[],surfaces={},runtime_verified=False)
  for key,h in [('floor','bc0eb310'),('wall','3503db35'),('music','cf194774')]:
   item=raw[h]['5bc12308'];c=idx[item];s=surfaces.setdefault((key,item),dict(role=key,item_id=item,model=c['model'],rooms=[]));s['rooms'].append(n);q['surfaces'][key]=dict(item_id=item,model=c['model'])
  for p in r['placements']:
   total['records']+=1
   if p['is_room_marker']:total['markers']+=1;continue
   item=p['item_id'];c=idx[item];assert c['model']==p['model'];v=(item,p['free_param_u32'],p['additional_param']);variants.add(v);rec=requirements.setdefault(item,dict(item_id=item,model=c['model'],kind=p['kind_label'],instances=[],variants=set()));rec['variants'].add(v[1:]);rec['instances'].append(dict(npc=n,ordinal=p['ordinal'],layer=p['layer']));q['placements'].append(dict(ordinal=p['ordinal'],item_id=item,free_param_u32=v[1],additional_param=v[2],layer=p['layer']));total['actual']+=1
  rows.append(q)
 models=[]
 for rec in sorted(requirements.values(),key=lambda r:r['item_id']):
  rec['variants']=[dict(free_param_u32=a,additional_param=b) for a,b in sorted(rec['variants'])];models.append(rec)
 summary=dict(rooms=len(rows),**total,unique_item_models=len(models),packed_parameter_combinations=len(variants),surface_counts=dict(collections.Counter(k for k,i in surfaces)),kind_instances=dict(collections.Counter(p['kind_label'] for r in rooms for p in r['placements'] if not p['is_room_marker'])),runtime_verified=False)
 assert (summary['rooms'],summary['records'],summary['markers'],summary['actual'],summary['unique_item_models'],summary['packed_parameter_combinations'])==(417,6003,830,5173,965,2055)
 assert summary['surface_counts']==dict(floor=139,wall=168,music=100)
 save(out/'room_requirements.json',rows);save(out/'model_requirements.json',models);save(out/'surface_requirements.json',list(surfaces.values()));save(out/'inventory_report.json',summary);print(json.dumps(summary))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.inputs,a.out)
