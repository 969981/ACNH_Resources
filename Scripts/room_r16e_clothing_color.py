#!/usr/bin/env python3
"""Bind exact per-item clothing Albedo to original form UV. Not a complete display assembly."""
import argparse,hashlib,json,io,struct,collections
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r16d_multi_fmdl import uv_records_indexed
from room_r15i_color_glb import build,parse_glb
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(core,raw,audit,req,out):
 out.mkdir(parents=True,exist_ok=True);dest=out/'glb';dest.mkdir(exist_ok=True)
 joins=read(core/'ClothingDisplayCore.v1.json');assert len(joins)==37 and all(r['status']=='exact_domain_join' and r['geometry_status']=='rest_geometry_validated' for r in joins)
 geom={r['source']:r for r in read(core/'geometry.json')};sources={r['stem']:r for r in read(raw/'batch01_evidence.json')};tex=read(audit/'texture_catalog.json');fm=read(audit/'material_refs.json')
 room_rows=read(req/'room_requirements.json');idx={r['item_id']:r for r in joins};placements=collections.defaultdict(list)
 for r in room_rows:
  for p in r['placements']:
   if p['item_id'] in idx:placements[p['item_id']].append(dict(npc=r['npc'],ordinal=p['ordinal'],layer=p['layer'],free_param=p['free_param_u32'],additional_param=p['additional_param']))
 assert sum(map(len,placements.values()))==46
 rows=[];cache={}
 for j in joins:
  n=j['model'];form=j['player_model'];g=geom[form];assert g['status']=='rest_geometry_validated'
  rec=dict(item_id=j['item_id'],model=n,form=form,hanger=j['hanger_model'],torso=j['torso'],placements=placements[j['item_id']],status='unresolved',runtime_verified=False,room_preview_accepted=False);rows.append(rec)
  try:
   if form not in cache:
    e=sources[form];leaf,=[m for m in e['leaves'] if m['format']=='bfres'];b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256']==g['source_sha256']
    src=(core/'geometry'/g['file']).read_bytes();assert sha(src)==g['sha256'];cache[form]=(src,uv_records_indexed(b,0))
   src,uv=cache[form]
   slots={x for r in fm if r['source']==form for x in r['texture_refs']}
   names=('mTops_Alb','mTops_Mix','mTops_Nrm','mTops_OP');assert set(names)<=slots
   selected={}
   for tn in names:
    hits=[t for t in tex if t['source']==n and t['name']==tn];assert len(hits)==1,(n,tn,len(hits))
    t=hits[0];b=(audit/'png'/t['file']).read_bytes();assert sha(b)==t['png_sha256']
    im=Image.open(io.BytesIO(b));assert sha(im.tobytes())==t['pixel_sha256']
    selected[tn]=dict(t,channel_extrema=[list(x) for x in im.getextrema()] if im.mode!='L' else list(im.getextrema()),mode=im.mode)
   candidates=[]
   for mat in fm:
    if mat['source']!=form:continue
    for tn in mat['texture_refs']:
     if tn=='mTops_Alb':candidates.append(dict(material=mat['material'],texture=tn,selected=selected[tn]))
   assert candidates
   b,bindings=build(src,uv,candidates,audit/'png');f=dest/(n+'.glb');f.write_bytes(b)
   s=trimesh.load(io.BytesIO(src),file_type='glb',force='scene',process=False);re=trimesh.load(f,force='scene',process=False)
   assert np.allclose(s.bounds,re.bounds,rtol=0,atol=1e-6) and sum(len(x.faces) for x in s.geometry.values())==sum(len(x.faces) for x in re.geometry.values())
   assert any(x['albedo'] is not None for x in bindings)
   rec.update(status='exact_albedo_form_preview',file=f.name,sha256=sha(b),source_geometry_sha256=g['sha256'],source_textures=selected,shapes=len(bindings),textured_shapes=sum(x['albedo'] is not None for x in bindings),triangles=sum(len(x.faces) for x in re.geometry.values()),opacity_shader_verified=False)
  except (AssertionError,ValueError,KeyError,IndexError,struct.error) as e:
   rec['error']=repr(e);(dest/(n+'.glb')).unlink(missing_ok=True)
 ok=[r for r in rows if r['status']=='exact_albedo_form_preview']
 report=dict(targets=37,validated=len(ok),form_count=len(cache),placement_candidates=sum(len(r['placements']) for r in ok),triangles=sum(r['triangles'] for r in ok),textured_shapes=sum(r['textured_shapes'] for r in ok),layer_histogram=dict(collections.Counter(p['layer'] for r in ok for p in r['placements'])),errors=[r for r in rows if r['status']=='unresolved'],room_preview_keys=0,runtime_verified=False)
 save(out/'ClothingColorPreviewCore.v1.json',rows);save(out/'report.json',report);print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('core','raw','audit','req','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.core,a.raw,a.audit,a.req,a.out)
