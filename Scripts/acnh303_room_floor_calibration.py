#!/usr/bin/env python3
"""Decode sixteen original room floor shells, measure actual exported units."""
import argparse,hashlib,json,zipfile,collections
from pathlib import Path
from acnh303_villager_house_media import run,sha
import numpy as np
import trimesh
def select(archive,out):
 assert sha(archive.read_bytes())=='3ef1a7ac373023e79b5912ea81692abba1cbe081bc712243bc5fdeca7d59c1dc'
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  rows=json.loads(z.read('room_shell_candidates.json'))
 names={f'RoomMdlFloor{w}x{h}' for w in (4,6,8,10) for h in (4,6,8,10)}
 chosen=[{k:r[k] for k in ('name','path','blob')} for r in rows if r['name'] in names]
 assert len(chosen)==len({r['name'] for r in chosen})==16
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(chosen,indent=2))
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in chosen))
def measure(media):
 r=json.loads((media/'report.json').read_text());rows=[]
 for src in r['rows']:
  w,h=map(int,src['name'].removeprefix('RoomMdlFloor').split('x'))
  files=[y for l in src['leaves'] for y in l['outputs'] if y['path'].endswith('.glb')]
  if not files:
   rows.append({'name':src['name'],'width_label':w,'depth_label':h,'status':'no_glb'});continue
  bounds=[]
  for f in files:
   p=media/f['path'];assert sha(p.read_bytes())==f['sha256']
   scene=trimesh.load_scene(p,process=False);assert np.isfinite(scene.bounds).all();bounds.append(scene.bounds)
  lo=np.min([b[0] for b in bounds],axis=0);hi=np.max([b[1] for b in bounds],axis=0);e=hi-lo
  rows.append({'name':src['name'],'width_label':w,'depth_label':h,'status':'geometry','bounds':[lo.tolist(),hi.tolist()],'extents':e.tolist(),'x_per_label_unit':float(e[0]/w),'z_per_label_unit':float(e[2]/h)})
 assert len(rows)==16
 report={'sources':16,'geometry_count':sum(r['status']=='geometry' for r in rows),'runtime_room_origin_verified':False,'rows':rows}
 (media/'room_floor_measurements.json').write_text(json.dumps(report,indent=2))
 print('FLOOR_MEASUREMENTS',json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 a=sub.add_parser('select');a.add_argument('--archive',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
 a=sub.add_parser('measure');a.add_argument('--media',type=Path,required=True)
 x=p.parse_args()
 if x.cmd=='select':select(x.archive,x.out)
 else:measure(x.media)
