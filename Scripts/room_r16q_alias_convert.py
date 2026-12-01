#!/usr/bin/env python3
"""R16Q: exact ItemParam alias identities and source-validated opaque previews."""
import argparse,collections,hashlib,json
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from acnh303_round24_real_skeleton import read_model_leaf
from room_r14j_skin_recovery import decode
from room_r15i_color_glb import uv_records,build
from room_r15h_texture_core import fmat_refs
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True);color=a.out/'color';color.mkdir(exist_ok=True);rest=a.out/'rest';rest.mkdir(exist_ok=True)
 meta=read(a.meta/'ResidualNativeModelRemakeCore.v1.json');wanted={1744:'FtrClockWall',1804:'FtrElectricbase',13627:'FtrPatchworkTableM',4738:'FtrDoorOrnamentPlateSkull'};targets=[r for r in meta if r['item_id'] in wanted]
 assert len(targets)==4 and sum(r['placements'] for r in targets)==15 and sum(len(r['keys']) for r in targets)==7
 plan=read(a.meta/'alias_plan.json');ev=read(a.raw/'batch01_evidence.json');assert len(ev)==30 and {r['path']:r['git_blob'] for r in ev}=={r['path']:r['git_blob'] for r in plan['selected_paths']}
 tex=read(a.material/'texture_catalog.json');models=read(a.material/'model_catalog.json');prior=read(a.material/'report.json');assert len(tex)==102 and prior['errors']==[]
 geometry=[];variants=[];errors=[]
 for r in targets:
  n=r['requested_model'];stem=wanted[r['item_id']];assert r['native_model_field']==stem and r['definition']['reverse_item_id']==r['item_id']
  source,=r['native_model_exact_sources'];e,=[x for x in ev if x['path']==source['path'] and x['git_blob']==source['git_blob']];leaf,=[m for m in e['leaves'] if m['format']=='bfres']
  raw=(a.raw/'raw'/leaf['file']).read_bytes();assert sha(raw)==leaf['sha256']
  assert [(m['name'],m['source_sha256']) for m in models if m['source']==stem]==[(stem,sha(raw))]
  try:
   sc,rs,res=decode(raw,read_model_leaf(raw,stem));dest=rest/(n+'.glb');dest.write_bytes(sc.export(file_type='glb'));check=trimesh.load(dest,force='scene',process=False);uv=uv_records(raw);assert len(uv)==len(rs) and np.allclose(check.bounds,sc.bounds,atol=1e-5,rtol=0)
   assert sum(len(g.faces) for g in check.geometry.values())==sum(s['triangles'] for s in rs)
   fm=list(fmat_refs(raw));assert {m['model'] for m in fm}=={stem}
   geometry.append(dict(model=n,native_model=stem,source_sha256=sha(raw),rest_sha256=sha(dest.read_bytes()),triangles=sum(s['triangles'] for s in rs),shapes=len(rs),inverse_rest_max_error=res))
  except (AssertionError,ValueError,KeyError,IndexError) as exc:
   errors.append(dict(model=n,stage='geometry',error=repr(exc)));continue
  for k in r['keys']:
   fp,ap=k['free_param'],k['additional_param'];v=dict(model=n,item_id=r['item_id'],native_model=stem,free_param=fp,additional_param=ap);variants.append(v)
   try:
    assert k['conditional_body_in_range'] and ap==0 and fp==k['body_raw'] and k['fabric_mode_raw']==0
    bindings=[]
    for m in fm:
     for tn in m['texture_refs']:
      if not tn.endswith('_Alb'):continue
      source_stem=stem+'ReBody'+str(k['body_raw']) if tn.startswith('mReBody_') else stem
      hit,=[t for t in tex if t['source']==source_stem and t['name']==tn]
      png=a.material/'png'/hit['file'];assert sha(png.read_bytes())==hit['png_sha256']
      with Image.open(png) as im:assert sha(im.tobytes())==hit['pixel_sha256']
      bindings.append(dict(material=m['material'],texture=tn,selected=hit,expected_stem=source_stem))
    assert bindings
    data,au=build(dest.read_bytes(),uv,bindings,a.material/'png');f=color/f'{n}-{fp:08x}-{ap:08x}.glb';f.write_bytes(data);re=trimesh.load(f,force='scene',process=False);assert np.allclose(re.bounds,check.bounds,atol=1e-6,rtol=0) and sum(len(g.faces) for g in re.geometry.values())==sum(len(g.faces) for g in check.geometry.values())
    v.update(status='color_preview',file=f.name,sha256=sha(data),shapes=len(au),textured=sum(x['albedo'] is not None for x in au),bindings=bindings,runtime_verified=False)
   except (AssertionError,ValueError,KeyError,IndexError) as exc:v.update(status='unresolved',error=repr(exc));errors.append(dict(model=n,free_param=fp,stage='color',error=repr(exc)))
 report=dict(models=len(geometry),requested_models=4,requested_keys=7,color_variants=sum(v['status']=='color_preview' for v in variants),requested_placements=15,triangles=sum(g['triangles'] for g in geometry),shapes=sum(g['shapes'] for g in geometry),errors=errors,runtime_verified=False)
 save(a.out/'geometry.json',geometry);save(a.out/'color_variants.json',variants);save(a.out/'report.json',report);print(json.dumps(report));print('ALIAS_VARIANTS',json.dumps([{k:v for k,v in x.items() if k!='bindings'} for x in variants]))
 assert geometry and any(v['status']=='color_preview' for v in variants)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('meta','material','raw','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
