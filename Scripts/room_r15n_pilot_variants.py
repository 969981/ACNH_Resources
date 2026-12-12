#!/usr/bin/env python3
"""Expand accepted pilot geometry to all observed room parameter tuples, no runtime claim."""
import argparse,hashlib,json
from pathlib import Path
import trimesh,numpy as np
from room_r15i_color_glb import build,uv_records

def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main(req,assets,geometry,textures,out):
 out.mkdir(parents=True,exist_ok=True);dest=out/'color';dest.mkdir(exist_ok=True);g={r['model']:r for r in read(geometry/'geometry.json') if r['status']=='neutral_rest_glb_validated'};ev=read(assets/'asset_evidence.json');mats=read(textures/'material_reference_candidates.json');rows=[]
 assert len(g)==40
 for r in read(req):
  n=r['model']
  if n not in g:continue
  m,=[m for a in ev if a['model']==n and a['role']=='base' for m in a['leaves'] if m['format']=='bfres' and 'skeleton' in m];b=(assets/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256']==g[n]['source_sha256'];uv=uv_records(b);src=geometry/'glb'/(n+'.glb');sb=src.read_bytes();assert sha(sb)==g[n]['glb_sha256'];a=trimesh.load(src,force='scene',process=False)
  for v in r['variants']:
   fp=v['free_param_u32'];ap=v['additional_param'];albedo=[]
   for mat in mats:
    if mat['target']!=n:continue
    for tn,hs in mat['candidate_matches'].items():
     if not tn.endswith('_Alb'):continue
     stem=n+('ReBody'+str(fp&31) if tn.startswith('mReBody_') else 'ReFabric'+str((fp>>5)&31) if tn.startswith('mReFabric_') else '')
     hits=[h for h in hs if h['source_stem']==stem];assert len(hits)==1,(n,tn,stem,len(hits));albedo.append(dict(material=mat['material'],texture=tn,selected=hits[0]))
   assert albedo;data,audit=build(sb,uv,albedo,textures/'png');f=dest/f'{n}-{fp:08x}-{ap:08x}.glb';f.write_bytes(data);re=trimesh.load(f,force='scene',process=False);assert np.allclose(a.bounds,re.bounds,rtol=0,atol=1e-6) and sum(len(x.faces) for x in a.geometry.values())==sum(len(x.faces) for x in re.geometry.values());rows.append(dict(model=n,item_id=r['item_id'],free_param=fp,additional_param=ap,status='color_preview',file=f.name,sha256=sha(data),shapes=len(audit),textured=sum(x['albedo'] is not None for x in audit),runtime_verified=False))
 assert len(rows)==145 and len({(r['item_id'],r['free_param'],r['additional_param']) for r in rows})==145
 report=dict(models=40,color_keys=len(rows),shapes=sum(x['shapes'] for x in rows),textured=sum(x['textured'] for x in rows),runtime_verified=False)
 for n,x in [('report.json',report),('color_variants.json',rows)]:(out/n).write_text(json.dumps(x,indent=2)+'\n')
 print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();
 for a in ('req','assets','geometry','textures','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.req,a.assets,a.geometry,a.textures,a.out)
