#!/usr/bin/env python3
"""Special wall and floor model geometry; include every original mesh, neutral diagnostics only."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np,trimesh
from room_r15j_builder import shell,single,parse
def sha(b):return hashlib.sha256(b).hexdigest()
def main(raw,out):
 out.mkdir(parents=True,exist_ok=True);dest=out/'glb';dest.mkdir(exist_ok=True);ev=json.loads((raw/'batch01_evidence.json').read_text());rows=[];audit=[]
 for r in ev:
  if not r['stem'].startswith('RoomSp'):continue
  for m in r['leaves']:
   if m['format']!='bfres':continue
   b=(raw/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];models,aa=shell(b);audit.extend([dict(x,source=r['stem']) for x in aa])
   for name,parts in models.items():
    # Preserve shadow/soft-mesh geometry by prefixing all material names for neutral inspection.
    data=single([(sn,'native:'+mat,v,f,uv) for sn,mat,v,f,uv in parts],{});f=dest/(name+'.glb');f.write_bytes(data);d,_=parse(data);sc=trimesh.load(f,force='scene',process=False);n=sum(len(g.faces) for g in sc.geometry.values());assert n==sum(len(p[3]) for p in parts) and np.isfinite(sc.bounds).all();rows.append(dict(source=r['stem'],model=name,source_sha256=m['sha256'],file=f.name,sha256=sha(data),shapes=len(parts),triangles=n,uv_shapes=sum(p[4] is not None for p in parts),runtime_verified=False))
 assert len(rows)==150 and len(audit)==526 and sum(x['triangles'] for x in rows)==17630
 report=dict(sources=len({r['source'] for r in rows}),models=len(rows),shapes=len(audit),triangles=sum(x['triangles'] for x in rows),uv_shapes=sum(x['uv_shapes'] for x in rows),max_bbox_error=max(x['bbox_error'] for x in audit),runtime_verified=False,material_status='neutral including diagnostic shadow and soft meshes')
 for n,x in [('report.json',report),('modules.json',rows),('shape_audit.json',audit)]:(out/n).write_text(json.dumps(x,indent=2)+'\n')
 print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.raw,a.out)
