#!/usr/bin/env python3
"""R12 floor surface and PBC evidence. No assumed collision decoder."""
import argparse,collections,hashlib,io,json,struct,zipfile
from pathlib import Path
import numpy as np
import trimesh
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import sha,blob
EVIDENCE='3ef1a7ac373023e79b5912ea81692abba1cbe081bc712243bc5fdeca7d59c1dc'
FLOOR='3532f09e1691a9d3a6ee339c95f4d2800d03b1700eb4c950509a870fa72172cd'
PILOT='84f8875e5350eef9c35b6a9cad1e57dd102409d65757853097c718a97db597be'
def checked(p,h):
 assert sha(p.read_bytes())==h
 z=zipfile.ZipFile(p);assert z.testzip() is None;return z
def select(evidence,out):
 with checked(evidence,EVIDENCE) as z:rows=json.loads(z.read('room_shell_candidates.json'))
 names={f'RoomMdlFloor{w}x{h}_pbc' for w in (4,6,8,10) for h in (4,6,8,10)}
 chosen=[r for r in rows if r['name'] in names]
 assert len(chosen)==len({r['name'] for r in chosen})==16
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(chosen,indent=2))
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in chosen))
def geometry(z):
 path=next(n for n in z.namelist() if n.endswith('/report.json') or n=='report.json')
 prefix=path[:-len('report.json')]
 for src in json.loads(z.read(path))['rows']:
  for leaf in src['leaves']:
   for output in leaf['outputs']:
    if not output['path'].endswith('.glb'):continue
    raw=z.read(prefix+output['path']);assert sha(raw)==output['sha256']
    d=json.loads(raw[20:20+struct.unpack_from('<I',raw,12)[0]])
    scene=trimesh.load_scene(io.BytesIO(raw),file_type='glb',process=False)
    yield src,d,scene
def planes(scene):
 rows=[]
 for node in scene.graph.nodes_geometry:
  transform,key=scene.graph[node];mesh=scene.geometry[key].copy();mesh.apply_transform(transform)
  vs=np.asarray(mesh.vertices);tri=vs[np.asarray(mesh.faces)]
  assert np.isfinite(vs).all()
  cross=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
  area=np.abs(cross[:,1])/2
  flat=np.ptp(tri[:,:,1],axis=1)<1e-4
  groups=[]
  for y in sorted(set(np.round(tri[flat,0,1],4))):
   idx=flat&(abs(tri[:,0,1]-y)<1e-4)&(area>1e-8)
   if not idx.any():continue
   pts=tri[idx].reshape(-1,3);lo=pts.min(axis=0);hi=pts.max(axis=0)
   groups.append({'y':float(y),'area_xz':float(area[idx].sum()),'triangles':int(idx.sum()),'bounds':[lo.tolist(),hi.tolist()]})
  rows.append({'node':node,'geometry':key,'bounds':mesh.bounds.tolist(),'planes':groups})
 return rows
def run(root,plan,floor,pilot,out):
 out.mkdir(parents=True,exist_ok=True);pbc=[];floors=[];furniture=[]
 for r in json.loads(plan.read_text()):
  raw=(root/r['path']).read_bytes();assert blob(raw)==r['blob']
  record={**r,'source_sha256':sha(raw),'leaves':[]};pbc.append(record)
  for l in find_leaf(raw,r['path']):
   b=l.pop('data');record['leaves'].append({**l,'sha256':sha(b),'size':len(b),'header_hex':b[:128].hex(),'magic_hex':b[:8].hex()})
   (out/(r['name']+'_'+str(len(record['leaves']))+'.bin')).write_bytes(b)
 with checked(floor,FLOOR) as z:
  for r,d,s in geometry(z):
   w,h=map(int,r['name'].removeprefix('RoomMdlFloor').split('x'))
   meshes=planes(s);expected=[w*10,h*10];matches=[]
   for m in meshes:
    for p in m['planes']:
     lo,hi=np.array(p['bounds']);e=hi-lo
     if abs(e[0]-expected[0])<1e-3 and abs(e[2]-expected[1])<1e-3:
      matches.append({'node':m['node'],**p})
   floors.append({'name':r['name'],'width':w,'depth':h,'materials':[m.get('name') for m in d.get('materials',[])],'meshes':meshes,'exact_label_plane_candidates':matches})
 with checked(pilot,PILOT) as z:
  for r,d,s in geometry(z):
   furniture.append({'name':r['name'],'mesh_planes':planes(s),'node_names':[n.get('name') for n in d.get('nodes',[])],'runtime_support_verified':False})
 assert len(pbc)==len(floors)==16 and len(furniture)==42
 summary={'pbc_sources':len(pbc),'pbc_leaf_formats':dict(collections.Counter(l['format'] for r in pbc for l in r['leaves'])),'pbc_magic':dict(collections.Counter(l['magic_hex'] for r in pbc for l in r['leaves'])),'floor_sources':len(floors),'floors_with_exact_label_plane':sum(bool(r['exact_label_plane_candidates']) for r in floors),'floor_candidates':[{k:r[k] for k in ('name','exact_label_plane_candidates')} for r in floors],'furniture_sources':len(furniture),'runtime_support_verified':False,'collision_decoded':False}
 for n,v in [('pbc_inventory.json',pbc),('floor_planes.json',floors),('furniture_planes.json',furniture),('summary.json',summary)]:(out/n).write_text(json.dumps(v,indent=2)+'\n')
 print('SUMMARY',json.dumps(summary))
if __name__=='__main__':
 p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
 a=sp.add_parser('select');a.add_argument('--evidence',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
 a=sp.add_parser('run');a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--plan',type=Path,required=True);a.add_argument('--floor',type=Path,required=True);a.add_argument('--pilot',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
 x=p.parse_args()
 if x.cmd=='select':select(x.evidence,x.out)
 else:run(x.root,x.plan,x.floor,x.pilot,x.out)
