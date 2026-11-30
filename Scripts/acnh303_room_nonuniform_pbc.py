#!/usr/bin/env python3
"""Audit nonuniform PBC records from exact support model and structural asset names."""
import argparse,collections,hashlib,json,struct,subprocess,zipfile
from pathlib import Path
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import sha,blob
PIN='3ef1a7ac373023e79b5912ea81692abba1cbe081bc712243bc5fdeca7d59c1dc'
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model/'
def evidence(p):
 assert sha(p.read_bytes())==PIN
 z=zipfile.ZipFile(p);assert z.testzip() is None;return z
def select(root,archive,out):
 with evidence(archive) as z:
  support=json.loads(z.read('support_candidates.json'))
  shell=json.loads(z.read('room_shell_candidates.json'))
  placements=json.loads(z.read('room_placement_evidence.json'))
 parents=collections.Counter(x['modes']['corner'][0]['model_name'] for x in support)
 assert len(parents)==110 and sum(parents.values())==852
 tree=subprocess.check_output(['git','ls-tree','-r','HEAD','--',ROOT],cwd=root,text=True).splitlines();assert len(tree)==60166
 lookup=collections.defaultdict(list)
 for line in tree:
  meta,path=line.split('\t',1);_,typ,b=meta.split()
  if typ=='blob':lookup[Path(path).name.split('.')[0]].append({'name':Path(path).name.split('.')[0],'path':path,'blob':b})
 plan=[];missing=[]
 for n,c in parents.most_common():
  matches=lookup[n+'_pbc']
  if len(matches)==1:plan.append({**matches[0],'role':'support','model':n,'child_count':c})
  else:missing.append({'model':n,'child_count':c,'match_count':len(matches)})
 for r in shell:
  if r['name'].endswith('_pbc') and not __import__('re').fullmatch(r'RoomMdlFloor\d+x\d+_pbc',r['name']):
   plan.append({**r,'role':'structure'})
 assert len({r['path'] for r in plan})==len(plan)
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(plan,indent=2))
 (out/'missing.json').write_text(json.dumps(missing,indent=2))
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in plan))
 print('PLAN',len(plan),'missing parents',len(missing), 'matched child placements',sum(r.get('child_count',0) for r in plan))
def run(root,plan,archive,out):
 out.mkdir(parents=True,exist_ok=True);rows=[];records=collections.Counter();byte_values=[collections.Counter() for _ in range(52)]
 for r in json.loads((plan/'plan.json').read_text()):
  raw=(root/r['path']).read_bytes();assert blob(raw)==r['blob'];row={**r,'source_sha256':sha(raw),'leaves':[]};rows.append(row)
  for l in find_leaf(raw,r['path']):
   b=l.pop('data');entry={**l,'sha256':sha(b),'bytes':len(b),'magic':b[:4].hex()};row['leaves'].append(entry)
   if b[:4]!=b'pbc\0' or len(b)<20:entry['status']='unknown';continue
   _,nx,nz,ox,oz=struct.unpack_from('<4sIIii',b)
   entry.update(grid=[nx,nz],origin=[ox,oz],expected_bytes=20+52*nx*nz)
   if len(b)!=20+52*nx*nz or not nx or not nz:entry['status']='different_layout';continue
   rr=[b[i:i+52] for i in range(20,len(b),52)];c=collections.Counter(x.hex() for x in rr)
   entry.update(status='record_layout_confirmed',cells=len(rr),distinct_records=len(c),record_histogram=dict(c),raw_records=[x.hex() for x in rr])
   for x in rr:
    records[x.hex()]+=1
    for i,v in enumerate(x):byte_values[i][v]+=1
   (out/(r['name']+'_'+str(len(row['leaves']))+'.bin')).write_bytes(b)
 with evidence(archive) as z:placements=json.loads(z.read('room_placement_evidence.json'))
 wall=[r for r in placements if 2<=r['layer']<=5]
 assert len(wall)==608 and all(r['native_rotation_code']==r['layer']-2 for r in wall)
 assert all(26<=r['unit_x']<r['unit_x']+r['width_half_units']<=38 and 22<=r['unit_z']<r['unit_z']+r['depth_or_height_half_units']<=30 for r in wall)
 for r in wall:
  r['wall_horizontal_interval']=[(r['unit_x']-32)*5,(r['unit_x']+r['width_half_units']-32)*5]
  r['wall_vertical_index_interval']=[r['unit_z'],r['unit_z']+r['depth_or_height_half_units']]
  r['world_projection_verified']=False
 leaves=[l for r in rows for l in r['leaves']]
 summary={'sources':len(rows),'source_roles':dict(collections.Counter(r['role'] for r in rows)),'status':dict(collections.Counter(l['status'] for l in leaves)),'cells':sum(records.values()),'distinct_records':len(records),'nonuniform_sources':sum(any(l.get('distinct_records',0)>1 for l in r['leaves']) for r in rows),'matched_support_children':sum(r.get('child_count',0) for r in rows),'byte_distinct_values':[len(v) for v in byte_values],'byte_value_histograms':[{str(k):n for k,n in sorted(c.items())} for c in byte_values],'wall_placements':608,'wall_rotation_relation_matches':608,'wall_layers':dict(collections.Counter(r['layer'] for r in wall)),'field_semantics_verified':False,'support_height_verified':False}
 for n,v in [('summary.json',summary),('pbc_records.json',rows),('wall_coordinates.json',wall),('unmatched_support_models.json',json.loads((plan/'missing.json').read_text()))]:
  (out/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
 print('SUMMARY',json.dumps({k:v for k,v in summary.items() if k!='byte_value_histograms'}))
 for r in rows:
  print('SOURCE',r['name'],[(l['status'],l.get('grid'),l.get('distinct_records')) for l in r['leaves']],flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('cmd',choices=['select','run']);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--plan',type=Path);a=p.parse_args()
 if a.cmd=='select':select(a.root,a.archive,a.out)
 else:run(a.root,a.plan,a.archive,a.out)
