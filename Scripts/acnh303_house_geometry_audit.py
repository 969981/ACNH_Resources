#!/usr/bin/env python3
"""Audit geometry in original exported coordinate space; diagnostic assembly only."""
import argparse,hashlib,io,json,sqlite3,zipfile
from pathlib import Path
import numpy as np
import trimesh
def sha(b):return hashlib.sha256(b).hexdigest()
def run(dbpath,inputs,out):
 assert sha(dbpath.read_bytes())=='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
 out.mkdir(parents=True,exist_ok=True)
 with sqlite3.connect(dbpath) as db:
  villagers=list(db.execute("SELECT villager_id,label FROM villager_v2_profile WHERE label IN ('cat23','squ17','ant00') ORDER BY label"));assert len(villagers)==3
  plans={}
  for i,label in villagers:
   rows=db.execute("SELECT p.role,h.resource_candidate,h.reference_field FROM villager_exterior_part p JOIN house_model_reference h USING(role,unique_id) WHERE p.villager_id=? ORDER BY p.role,h.reference_field",(i,)).fetchall()
   plan={role:name for role,name,field in rows if field=='hash_39B5A93D' and role in ('wall','roof','door')}
   assert set(plan)=={'wall','roof','door'},rows
   plans[label]=plan
  source=dict(db.execute('SELECT resource_candidate,git_blob_sha FROM house_model_asset_candidate'))
 wanted={v for p in plans.values() for v in p.values()};raw={}
 for i in range(8):
  with zipfile.ZipFile(inputs/f'media-{i}.zip') as z:
   r=json.loads(z.read('report.json'))
   for row in r['rows']:
    if row['name'] not in wanted:continue
    assert row['blob']==source[row['name']]
    files=[y for l in row['leaves'] if l['format']=='bfres' for y in l['outputs'] if y['path'].endswith('.glb')]
    assert len(files)==1
    y=files[0];data=z.read(y['path']);assert sha(data)==y['sha256'];assert row['name'] not in raw
    raw[row['name']]=data
 assert set(raw)==wanted
 reports=[]
 for label,plan in plans.items():
  combined=trimesh.Scene();parts=[]
  for role,name in plan.items():
   scene=trimesh.load_scene(io.BytesIO(raw[name]),file_type='glb',process=False)
   assert len(scene.geometry)>0 and np.isfinite(scene.bounds).all()
   nodes=[]
   for j,node in enumerate(scene.graph.nodes_geometry):
    matrix,geom=scene.graph[node];mesh=scene.geometry[geom]
    assert np.isfinite(matrix).all() and len(mesh.vertices)>0
    combined.add_geometry(mesh.copy(),node_name=f'{role}_{j}',geom_name=f'{role}_{j}',transform=matrix)
    nodes.append({'node':node,'matrix':matrix.tolist(),'vertices':len(mesh.vertices),'faces':len(mesh.faces)})
   parts.append({'role':role,'name':name,'glb_sha256':sha(raw[name]),'bounds':scene.bounds.tolist(),'nodes':nodes})
  b=combined.export(file_type='glb')
  p=out/f'{label}_identity_diagnostic.glb';p.write_bytes(b)
  check=trimesh.load_scene(io.BytesIO(b),file_type='glb',process=False)
  assert np.allclose(check.bounds,combined.bounds,atol=1e-4) and len(check.graph.nodes_geometry)==sum(len(x['nodes']) for x in parts)
  reports.append({'label':label,'parts':parts,'combined_bounds':combined.bounds.tolist(),'output':p.name,'sha256':sha(b),'assembly_mode':'identity_original_export_world_transforms','native_attachment_verified':False,'material_parity_verified':False})
 result={'villagers':len(reports),'distinct_sources':len(raw),'native_attachment_verified':False,'geometry_only':True,'rows':reports}
 (out/'geometry_audit.json').write_text(json.dumps(result,indent=2)+'\n')
 for r in reports: print(r['label'],[(x['role'],x['name'],x['bounds']) for x in r['parts']],flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',type=Path,required=True);p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.db,a.inputs,a.out)
