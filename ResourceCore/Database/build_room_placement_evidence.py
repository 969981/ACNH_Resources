#!/usr/bin/env python3
"""R11 room placement evidence: native rotation gate, marker identities, support hypotheses."""
import argparse,collections,csv,hashlib,io,json,math,sqlite3,subprocess,zipfile
from pathlib import Path
import numpy as np
import trimesh
DB='c1bae9e45fd56659e8b7e0c2bbbdf9d0560b664d8e5688aed0127af642921882'
PREFIX='e10617820db06889e1638499478da0de_NCA/1/Model/'
KIND='UnPack/1/Bcsv/ItemKind.csv'
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def support_rect(r,mode):
 w,h=r['width_half_units'],r['depth_or_height_half_units']
 if r['native_rotation_code']%2:w,h=h,w
 x,z=r['unit_x'],r['unit_z']
 if mode=='corner':return (x,z,x+w,z+h)
 return (x-w/2,z-h/2,x+w/2,z+h/2)
def overlap(a,b):
 return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
def run(root,base,pilot,out):
 assert sha(base.read_bytes())==DB
 assert sha(pilot.read_bytes())=='84f8875e5350eef9c35b6a9cad1e57dd102409d65757853097c718a97db597be'
 out.mkdir(parents=True,exist_ok=True)
 raw=(root/KIND).read_bytes();kind_sha=blob(raw)
 kinds={r['hash_87BF00E8']:int(r['hash_90BC0855']) for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))}
 assert all(v in (0,1) for v in kinds.values())
 with sqlite3.connect(base) as db:
  db.row_factory=sqlite3.Row
  rows=[dict(r) for r in db.execute("""SELECT r.*,v.label,i.resource_name,i.raw_fields_json FROM villager_room_model_catalog r JOIN villager_v2_profile v USING(villager_id) JOIN item i ON i.id=r.item_id ORDER BY r.villager_id,r.ordinal""")]
  assert len(rows)==6003
  marker_defs=[dict(r) for r in db.execute("SELECT i.id,i.resource_name,i.model_name,i.raw_fields_json FROM item i JOIN item_catalog c ON c.id=i.id WHERE c.native_kind='NnpcRoomMarker' ORDER BY i.id")]
  assert len(marker_defs)==8
  residents={r['id']:dict(r) for r in db.execute("SELECT id,label,name FROM villager_catalog_v2 WHERE locale='CNzh'")}
 for r in rows:
  r.pop('raw_fields_json')
  r['can_ftr']=kinds[r['native_kind']]
  r['native_rotation_code']=(r['system_param']&3) if r['can_ftr'] else 0
  assert (r['system_param']&3)==r['rotation_candidate']
  r['rotation_evidence']='01ae98d0_CanFtr_gate_static'
  r['world_transform_verified']=False
 marker_counts=collections.Counter(r['item_id'] for r in rows if r['native_kind']=='NnpcRoomMarker')
 assert sum(marker_counts.values())==830
 for m in marker_defs:
  m['placements']=marker_counts[m['id']]
  m['raw_fields']=json.loads(m.pop('raw_fields_json'))
  m['coordinate_counts']=[{'x':x,'z':z,'layer':l,'count':n} for (x,z,l),n in sorted(collections.Counter((r['unit_x'],r['unit_z'],r['layer']) for r in rows if r['item_id']==m['id']).items())]
  m['runtime_purpose_verified']=False
 byroom=collections.defaultdict(list)
 for r in rows:byroom[r['villager_id']].append(r)
 candidates=[];stats={k:collections.Counter() for k in ('corner','center')}
 for vid,rr in byroom.items():
  floor=[r for r in rr if r['layer']==0 and r['native_kind']!='NnpcRoomMarker']
  for r in rr:
   if r['layer']!=1:continue
   rec={'villager_id':vid,'label':r['label'],'ordinal':r['ordinal'],'item_id':r['item_id'],'modes':{},'native_support_verified':False}
   for mode in stats:
    a=support_rect(r,mode);cand=[]
    for p in floor:
     b=support_rect(p,mode);area=overlap(a,b)
     if area>0:cand.append({'ordinal':p['ordinal'],'item_id':p['item_id'],'model_name':p['model_name'],'overlap':area,'child_coverage':area/((a[2]-a[0])*(a[3]-a[1]))})
    cand.sort(key=lambda x:(-x['child_coverage'],x['ordinal']))
    rec['modes'][mode]=cand
    stats[mode]['none' if not cand else 'unique' if len(cand)==1 else 'multiple']+=1
   candidates.append(rec)
 assert len(candidates)==852
 tree=subprocess.check_output(['git','ls-tree','-r','HEAD','--',PREFIX],cwd=root,text=True).splitlines();assert len(tree)==60166
 shell=[]
 for l in tree:
  meta,path=l.split('\t',1);_,typ,b=meta.split()
  name=Path(path).name.split('.')[0]
  if typ=='blob' and name.startswith(('Room','NnpcRoom','NpcRoom')) and not name.startswith(('RoomTex','RoomSpWall','RoomSpFloor')):
   shell.append({'name':name,'path':path,'blob':b})
 # Pilot geometry bounds in exported node coordinates, not native room units.
 geometry={}
 with zipfile.ZipFile(pilot) as z:
  assert z.testzip() is None
  report_name=next(n for n in z.namelist() if n.endswith('/report.json') or n=='report.json')
  prefix=report_name[:-len('report.json')]
  report=json.loads(z.read(report_name))
  assert len(report['rows'])==47
  for r in report['rows']:
   outputs=[y for l in r['leaves'] for y in l['outputs'] if y['path'].endswith('.glb')]
   if not outputs:continue
   parts=[]
   for y in outputs:
    b=z.read(prefix+y['path']);assert sha(b)==y['sha256']
    scene=trimesh.load_scene(io.BytesIO(b),file_type='glb',process=False)
    assert np.isfinite(scene.bounds).all()
    parts.append({'path':y['path'],'sha256':y['sha256'],'bounds':scene.bounds.tolist(),'extents':scene.extents.tolist(),'nodes':len(scene.graph.nodes_geometry)})
   geometry[r['name']]=parts
 assert len(geometry)==42
 samples=[]
 for vid,rr in byroom.items():
  if rr[0]['label'] not in ('cat23','squ17','ant00'):continue
  for r in rr:
   if r['model_name'] not in geometry:continue
   parts=geometry[r['model_name']]
   lo=np.min([p['bounds'][0] for p in parts],axis=0);hi=np.max([p['bounds'][1] for p in parts],axis=0)
   samples.append({'label':r['label'],'ordinal':r['ordinal'],'item_id':r['item_id'],'model_name':r['model_name'],'layer':r['layer'],'x':r['unit_x'],'z':r['unit_z'],'native_rotation_code':r['native_rotation_code'],'size_half_units':[r['width_half_units'],r['depth_or_height_half_units']],'bounds':[lo.tolist(),hi.tolist()],'extent':(hi-lo).tolist(),'support_height_candidate':float(hi[1]),'native_support_height_verified':False})
 ranges={k:[min(r[k] for r in rows),max(r[k] for r in rows)] for k in ('unit_x','unit_z','layer')}
 data={'source_db_sha256':DB,'kind_blob_sha':kind_sha,'placements':len(rows),'rotation_changed_by_gate':sum(r['native_rotation_code']!=r['rotation_candidate'] for r in rows),'rotation_counts':dict(collections.Counter(str(r['native_rotation_code']) for r in rows)),'can_ftr_counts':dict(collections.Counter(str(r['can_ftr']) for r in rows)),'raw_ranges':ranges,'markers':[{k:m[k] for k in ('id','resource_name','placements')} for m in marker_defs],'support_hypothesis_counts':{k:dict(v) for k,v in stats.items()},'shell_candidate_count':len(shell),'shell_names':[r['name'] for r in shell][:100],'pilot_geometry_sources':len(geometry),'pilot_placement_bounds':len(samples),'runtime_verified':False}
 for name,obj in [('room_placement_evidence.json',rows),('marker_evidence.json',marker_defs),('support_candidates.json',candidates),('room_shell_candidates.json',shell),('pilot_geometry_bounds.json',geometry),('pilot_placement_bounds.json',samples),('summary.json',data)]:
  (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(data,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--base',type=Path,required=True);p.add_argument('--pilot',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.base,a.pilot,a.out)
