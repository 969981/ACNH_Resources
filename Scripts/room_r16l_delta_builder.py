#!/usr/bin/env python3
"""Compose resource-ready rooms using exact color keys and original shell meshes."""
import argparse,collections,hashlib,json,math,io
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r15j_builder import Merge,shell,single,parse
from room_r15h_texture_core import fmat_refs
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main(req,trans,ready,raws,texdirs,color_dirs,out):
 out.mkdir(parents=True,exist_ok=True);rooms=read(req/'room_requirements.json');readiness=read(ready/'room_readiness.json');keys={(r['item_id'],r['free_param'],r['additional_param']):r for r in read(ready/'color_key_index.json')};allids={r['npc'] for r in readiness if r['total_resource_gaps']==0};ids=set(read(ready/'new_room_ids.json'));assert ids<=allids and len(allids)==347+len(ids)
 if not ids:
  save(out/'report.json',dict(rooms=[],instances=0,runtime_verified=False));return
 catalog={r['item_id']:r for r in read(trans/'FurniturePlacementCore.v1.json')};tr=collections.defaultdict(list)
 for r in read(trans/'FurnitureTransformCore.v1-conditional.json'):tr[r['npc']].append(r)
 # Preflight distinguishes complete resource sets from transform-complete scene candidates.
 blocked=[]
 for npc in sorted(ids):
  gaps=[]
  for t in tr[npc]:
   if t['marker']:continue
   fields=['wall_local_uv'] if t['layer'] in (2,3,4,5) else ['grid_center_xz']+(['parent_support_offset'] if t['layer']==1 else []) if t['layer'] in (0,1) else ['anchor','rotation']
   for field in fields:
    if t.get(field) is None:gaps.append(dict(ordinal=t['ordinal'],item_id=t['item_id'],model=t['model'],layer=t['layer'],anchor=t['anchor'],missing_field=field))
  if gaps:blocked.append(dict(npc=npc,missing_transforms=gaps))
 ids-= {r['npc'] for r in blocked}
 save(out/'blocked_rooms.json',blocked)
 print('TRANSFORM_BLOCKERS',json.dumps(blocked),flush=True)
 if not ids:
  save(out/'report.json',dict(rooms=[],instances=0,blocked_rooms=blocked,runtime_verified=False));return
 needed={r['surfaces'][k]['model'] for r in rooms if r['npc'] in ids for k in ('floor','wall')};assert needed
 shellnames={'RoomMdlFloor6x6','RoomMdlWall','RoomMdlEntranceNml2m'}|{n for n in needed if n.startswith('RoomSp')};ss={};fms={};sourcehash={}
 for p in raws:
  ev=read(p/('asset_evidence.json' if (p/'asset_evidence.json').exists() else 'batch01_evidence.json'))
  for r in ev:
   if r['stem'] not in shellnames:continue
   for m in r['leaves']:
    if m['format']!='bfres':continue
    b=(p/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];s,a=shell(b);ss.update(s);fms.update({(x['model'],x['material']):x['texture_refs'] for x in fmat_refs(b)});sourcehash[r['stem']]=m['sha256']
 assert len(sourcehash)==len(shellnames)
 tex={}
 for p in texdirs:
  for t in read(p/'texture_catalog.json'):
   if t['target'] in needed and t['name']==t['target']+('_Alb.0' if t['target'] in ('RoomSpWallStadium00','RoomSpWallWrestling00') else '_Alb'):
    b=(p/'png'/t['file']).read_bytes();assert sha(b)==t['png_sha256'];assert sha(Image.open(io.BytesIO(b)).tobytes())==t['pixel_sha256'];assert t['target'] not in tex or sha(Image.open(io.BytesIO(tex[t['target']])).tobytes())==t['pixel_sha256'],t['target'];tex.setdefault(t['target'],b)
 assert set(tex)==needed
 reports=[]
 for r in rooms:
  npc=r['npc']
  if npc not in ids:continue
  floor=r['surfaces']['floor']['model'];wall=r['surfaces']['wall']['model'];assert floor.startswith(('RoomTexFloor','RoomSpFloor'));sp=wall.startswith('RoomSpWall');wname=wall+'Wall' if sp else 'RoomMdlWall';ename=wall+'EntranceNml2m' if sp else 'RoomMdlEntranceNml2m'
  if floor.startswith('RoomSpFloor'):
   fname=floor+'Floor6x6';parts=[p for p in ss[fname] if p[1] in ('mFloor','mDummyFloor','mOutside')];mats={p[1] for p in parts}
   assert mats&{'mFloor','mDummyFloor'} and all(floor+'_Alb' in fms[(fname,mat)] for mat in mats)
   floorb=single(parts,{mat:tex[floor] for mat in mats})
  else:floorb=single(ss['RoomMdlFloor6x6'],{'mDummyFloor':tex[floor]})
  wallb=single(ss[wname],{'mDummyWall':tex[wall]});entparts=[x for x in ss[ename] if x[1] in ('mDummyWall','mDummyLanding')]
  entb=single(entparts,{'mDummyWall':tex[wall],'mDummyLanding':tex[wall] if sp else tex[floor]});m=Merge();roots=[m.add(floorb,'native_floor',[0,0,0],0,{'candidate':True})];front=[]
  for k in (-20,0,20):
   for xyz,yaw in [([k,0,-30],0),([-30,0,k],math.pi/2),([30,0,k],-math.pi/2)]:roots.append(m.add(wallb,'native_wall',xyz,yaw,{'candidate':True}))
   front.append(m.add(entb if k==0 else wallb,'front_entrance_hypothesis' if k==0 else 'front_wall',[k,0,30],math.pi,{'candidate':True}))
  if sp:
   alb=wall+('_Alb.0' if wall in ('RoomSpWallStadium00','RoomSpWallWrestling00') else '_Alb');assert alb in fms[(wname,'mDummyWall')]
   for x in entparts:assert alb in fms[(ename,x[1])]
  byord={x['ordinal']:x for x in r['placements']};rows=[];marker_count=0
  for t in tr[npc]:
   if t['marker']:marker_count+=1;continue
   q=byord[t['ordinal']];assert q['item_id']==t['item_id'] and q['layer']==t['layer'];k=keys[(q['item_id'],q['free_param_u32'],q['additional_param'])];b=(color_dirs[k['batch']]/k['file']).read_bytes();assert sha(b)==k['sha256'];l=t['layer'];yaw=-t['rotation']*math.pi/2
   if l in (0,1):
    x,z=t['grid_center_xz'];y=t['parent_support_offset'] if l==1 else 0;assert y is not None;xyz=[x-160,y,z-160];rule='conditional grid center; parent support offset; base Y=0 hypothesis'
   elif l in (2,3,4,5):
    u,v=t['wall_local_uv'];d=u-160;y=40-(v-110);xyz,yaw={2:([d,y,-30],0),3:([-30,y,-d],math.pi/2),4:([-d,y,30],math.pi),5:([30,y,d],-math.pi/2)}[l];rule='native wall-axis direction candidate; room-wall origin and vertical origin assumed'
   elif l==6:
    x,z=t['anchor'];a,c=catalog[t['item_id']]['half_cells'];a,c=(c,a) if t['rotation']%2 else (a,c);xyz=[5*(x+a/2)-160,0,5*(z+c/2)-160];rule='rug footprint center candidate'
   else:raise ValueError(l)
   roots.append(m.add(b,f"{t['ordinal']:02d}-{t['model']}",xyz,yaw,{'native_xyz':None,'runtime_verified':False,'rule':rule}));rows.append(dict(ordinal=t['ordinal'],model=t['model'],layer=l,xyz=xyz,yaw=yaw,source_sha256=k['sha256'],rule=rule))
  assert len(rows)==len(byord);dest=out/(npc+'-room-candidate.glb');dest.write_bytes(m.finish([dict(name='cutaway_candidate',nodes=roots),dict(name='four_wall_entrance_candidate',nodes=roots+front)]));d,b=parse(dest.read_bytes());s=trimesh.load(dest,force='scene',process=False);assert np.isfinite(s.bounds).all() and len(d['scenes'])==2
  def count(nodes):
   total=0
   for i in nodes:
    n=d['nodes'][i];total+=count(n.get('children',[]))
    if 'mesh' in n:total+=sum(d['accessors'][p['indices']]['count']//3 for p in d['meshes'][n['mesh']]['primitives'])
   return total
  tri=[count(s0['nodes']) for s0 in d['scenes']];assert tri[0]==sum(len(s.geometry[g].faces) for g in s.graph.nodes_geometry for _,g in [s.graph[g]])
  reports.append(dict(npc=npc,file=dest.name,sha256=sha(dest.read_bytes()),placed=len(rows),markers_omitted=marker_count,floor=floor,wall=wall,triangles=tri,rows=rows,runtime_verified=False));print(npc,len(rows),tri,flush=True)
 assert {r['npc'] for r in reports}==ids and len(reports)==len(ids)
 assert sum(r['placed'] for r in reports)==sum(len(r['placements']) for r in rooms if r['npc'] in ids)
 assert sum(r['markers_omitted'] for r in reports)==sum(t['marker'] for npc in ids for t in tr[npc])
 save(out/'report.json',dict(rooms=reports,blocked_rooms=blocked,source_shells=sourcehash,surface_count=len(tex),instances=sum(r['placed'] for r in reports),runtime_verified=False,assumptions=['6x6 shell and centered entrance; no windows or ceiling','floor origin (160,160), floor base Y=0','wall axis candidates layer 2..5 with assumed origin and vertical minimum','rug footprint center candidate','no marker resolution; no shader/alpha parity; no game screenshot comparison']))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('req','trans','ready','out'):p.add_argument('--'+a,type=Path,required=True)
 p.add_argument('--raws',nargs='+',type=Path,required=True);p.add_argument('--texdirs',nargs='+',type=Path,required=True);p.add_argument('--color-dirs',nargs='+',required=True);a=p.parse_args();main(a.req,a.trans,a.ready,a.raws,a.texdirs,{k:Path(v) for k,v in (x.split('=',1) for x in a.color_dirs)},a.out)
