#!/usr/bin/env python3
"""Build true FurnitureTops mesh/UV previews using verified item textures.
The hanger/torso combination and native opacity are deliberately not asserted."""
import argparse,collections,hashlib,io,json,struct
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r16d_multi_fmdl import read_model_leaf_indexed,decode_indexed,uv_records_indexed
from room_r15h_texture_core import fmat_refs
from room_r15i_color_glb import build
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(inputs,colors,audit,out):
 out.mkdir(parents=True,exist_ok=True);geo=out/'geometry';geo.mkdir(exist_ok=True);dst=out/'color';dst.mkdir(exist_ok=True)
 plan=read(inputs/'plan/FurnitureClothingSourceCore.v1.json');raw=inputs/'raw'
 ev=read(raw/'batch01_evidence.json');paths={r['path']:r['git_blob'] for r in read(inputs/'plan/furniture_clothing_plan.json')['selected_paths']}
 assert len(paths)==len(ev) and paths=={r['path']:r['git_blob'] for r in ev}
 old={r['item_id']:r for r in read(colors/'ClothingColorPreviewCore.v1.json')}
 assert len(old)==37 and all(r['status']=='exact_albedo_form_preview' for r in old.values())
 wanted={r['furniture_form'] for r in plan['items']};assert len(wanted)==17
 cache={};geoms=[];errors=[];rows=[]
 for e in ev:
  for leaf in e['leaves']:
   if leaf['format']!='bfres':continue
   b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256'];count=struct.unpack_from('<H',b,0xdc)[0]
   fm=fmat_refs(b)
   for i in range(count):
    rec=dict(stem=e['stem'],index=i,source_sha256=leaf['sha256'],status='unresolved',runtime_verified=False);geoms.append(rec)
    try:
     s=read_model_leaf_indexed(b,e['path'],i);rec.update(name=s['name'],bones=s['bones'],material_refs=[m for m in fm if m['model']==s['name']])
     sc,rs,res=decode_indexed(b,s,i);uv=uv_records_indexed(b,i);assert set(uv)=={r['shape'] for r in rs}
     f=geo/(e['stem']+'-'+str(i)+'.glb');f.write_bytes(sc.export(file_type='glb'));re=trimesh.load(f,force='scene',process=False)
     tri=sum(len(g.faces) for g in re.geometry.values());assert tri==sum(r['triangles'] for r in rs) and np.max(abs(re.bounds-sc.bounds))<1e-5
     rec.update(status='rest_geometry_validated',file=f.name,sha256=sha(f.read_bytes()),triangles=tri,bounds=re.bounds.tolist(),uv_shapes=len(uv),shape_records=rs,inverse_rest_max_error=res)
     if count==1:cache[e['stem']]=(f,uv,rec)
    except (AssertionError,ValueError,KeyError,IndexError,struct.error) as exc:rec['error']=repr(exc)
 for r in plan['items']:
  n=r['model'];stem=r['furniture_form'];prev=old[r['item_id']]
  rec=dict(item_id=r['item_id'],model=n,furniture_form=stem,player_form=r['player_form'],hanger=r['hanger'],torso=r['torso'],placements=prev['placements'],status='unresolved',runtime_verified=False,room_preview_accepted=False);rows.append(rec)
  try:
   f,uv,g=cache[stem];tex=prev['source_textures'];cands=[]
   for m in g['material_refs']:
    for tn in m['texture_refs']:
     if tn=='mTops_Alb':
      t=tex[tn];png=(audit/'png'/t['file']).read_bytes();assert sha(png)==t['png_sha256']
      assert sha(Image.open(io.BytesIO(png)).tobytes())==t['pixel_sha256']
      cands.append(dict(material=m['material'],texture=tn,selected=t))
   assert cands,(stem,'no matching mTops_Alb')
   b,bindings=build(f.read_bytes(),uv,cands,audit/'png');target=dst/(n+'.glb');target.write_bytes(b)
   a=trimesh.load(target,force='scene',process=False)
   assert np.allclose(a.bounds,g['bounds'],rtol=0,atol=1e-6) and sum(len(x.faces) for x in a.geometry.values())==g['triangles']
   rec.update(status='furniture_form_albedo_preview',file=target.name,sha256=sha(b),geometry_sha256=g['sha256'],source_textures=tex,triangles=g['triangles'],shapes=bindings,opacity_shader_verified=False)
  except (AssertionError,ValueError,KeyError,IndexError,struct.error) as exc:
   rec['error']=repr(exc);(dst/(n+'.glb')).unlink(missing_ok=True)
 ok=[r for r in rows if r['status']=='furniture_form_albedo_preview']
 report=dict(targets=len(rows),geometry_models=len(geoms),geometry_validated=sum(r['status']=='rest_geometry_validated' for r in geoms),furniture_forms_validated=len(wanted&set(cache)),item_previews=len(ok),placement_candidates=sum(len(r['placements']) for r in ok),geometry_errors=[dict(stem=r['stem'],index=r['index'],error=r.get('error')) for r in geoms if r['status']!='rest_geometry_validated'],item_errors=[dict(model=r['model'],error=r.get('error')) for r in rows if r['status']=='unresolved'],room_preview_keys=0,runtime_verified=False)
 for n,o in [('FurnitureClothingDisplayCore.v1.json',rows),('geometry.json',geoms),('report.json',report)]:save(out/n,o)
 print(json.dumps(report))
 print('BONE_SUMMARY',json.dumps([dict(stem=g['stem'],name=g.get('name'),bounds=g.get('bounds'),bones=[(b['name'],b['parent'],b['position']) for b in g.get('bones',[])],materials=[m['material'] for m in g.get('material_refs',[])]) for g in geoms if g['stem'] in ('FtrHangerTops','FtrTorsoTops','FtrTorsoTopsPants') or g['stem'] in wanted],ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('inputs','colors','audit','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.inputs,a.colors,a.audit,a.out)
