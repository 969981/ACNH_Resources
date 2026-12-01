#!/usr/bin/env python3
"""R16C: special display and exact-case rest geometry, original UV and albedo previews; no runtime shader claim."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from acnh303_round24_real_skeleton import read_model_leaf
from room_r14j_skin_recovery import decode
from room_r15h_texture_core import decode_bntx,fmat_refs,FORMATS
from room_r15i_color_glb import uv_records,build
FORMATS[0x2006]=(16,7,"BC7","RGBA")
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p,pin):
 b=p.read_bytes();assert sha(b)==pin,p;return json.loads(b)
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main(paths,raw,req,out):
 out.mkdir(parents=True,exist_ok=True)
 png=out/'png';png.mkdir(exist_ok=True);glb=out/'glb';glb.mkdir(exist_ok=True);color=out/'color';color.mkdir(exist_ok=True)
 batch=load(paths/'special_display_source_plan.json','4742b32af4bbe07fa63fcca76f994f4c441b4ce3581c6256bb4ac0f85fad14d1')
 ev=load(raw/'batch01_evidence.json','0b9b3191128b6097ce0a912aa9905417c0a9ba078eab45ca5055f08923c069b2')
 expected={r['path']:r['git_blob'] for r in batch['selected_paths']}
 assert len(expected)==105 and len(ev)==105 and {r['path']:r['git_blob'] for r in ev}==expected and all(r['status']=='extracted' for r in ev)
 evidence={r['path']:r for r in ev}
 texture_only=[r for r in batch['targets'] if all(m['format']=='bntx' for m in evidence[r['base_sources'][0]['path']]['leaves'])]
 assert len(texture_only)==37 and all(r['kind'] in ('OnePiece','Tops') for r in texture_only)
 batch['targets']=[r for r in batch['targets'] if r not in texture_only]
 assert len(batch['targets'])==28
 for r in batch['case_candidates']:
  n=r['candidate_stem'];assert n!=r['model'] and n.casefold()==r['model'].casefold()
  base=[s for s in r['source_candidates'] if s['stem']==n];assert len(base)==1
  variant=[s for s in r['source_candidates'] if s['stem']!=n]
  batch['targets'].append(dict(model=r['model'],item_id=r['item_id'],kind='Ftr',base_sources=base,variant_candidates=variant,instance_count=r['placements'],candidate_stem=n))
 assert len(batch['targets'])==32 and sum(r['instance_count'] for r in batch['targets'])==61
 save(out/'texture_only_display_identities.json',texture_only)
 base_stems={r['model']:r['base_sources'][0]['stem'] for r in batch['targets']}
 base_paths={r['base_sources'][0]['path']:r['model'] for r in batch['targets']}

 requirements={r['model']:r for r in load(req,'bce2c735b024361a62974a9e21309e5b62cea701e90dd657964db3d478090d81')}
 tex=[];errors=[];fmats=[];variants=[];blobs={};geom=[];cnt=collections.Counter();geometry_errors=[];variant_errors=[]
 owners={p['path']:r['model'] for r in batch['targets']+batch['surfaces'] for p in r['base_sources']+r['variant_candidates']}
 for r in ev:
  for m in r['leaves']:
   if m['format'] not in ('bfres','bntx'):continue
   b=(raw/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];target=owners.get(r['path'],r['stem']);sources=[]
   if m['format']=='bntx':sources.append(b)
   else:
    try:
     for mat in fmat_refs(b):fmats.append(dict(mat,target=target,source=r['stem']))
    except (ValueError,AssertionError,KeyError,struct.error) as exc:
     errors.append(dict(source=r['stem'],target=target,stage='fmat',error=repr(exc)))
    ep=struct.unpack_from('<Q',b,0xb8)[0]
    if ep and ep+16<=len(b):
     o,n=struct.unpack_from('<QQ',b,ep)
     if o+n<=len(b) and b[o:o+4]==b'BNTX':sources.append(b[o:o+n])
    if r['path'] in base_paths:blobs[base_paths[r['path']]]=b
   for bi,data in enumerate(sources):
    cnt['bntx_containers']+=1
    try:
     for j,(t,im) in enumerate(decode_bntx(data)):
      f=png/f'{m["file"]}-{bi}-{j}.png';im.save(f,compress_level=1)
      with Image.open(f) as re:assert sha(re.tobytes())==t['pixel_sha256']
      tex.append(dict(t,target=target,source_stem=r['stem'],file=f.name,png_sha256=sha(f.read_bytes())))
    except (KeyError,ValueError,AssertionError,struct.error) as e:
     errors.append(dict(source=r['stem'],target=target,stage='bntx',error=repr(e)))
 for r in batch['targets']:
  n=r['model']
  try:
   n=r['model'];b=blobs[n];base=base_stems[n];sc,rs,res=decode(b,read_model_leaf(b,base));f=glb/(n+'.glb');f.write_bytes(sc.export(file_type='glb'));re=trimesh.load(f,force='scene',process=False)
   assert sum(len(g.faces) for g in re.geometry.values())==sum(s['triangles'] for s in rs) and np.max(abs(sc.bounds-re.bounds))<1e-5
   uv=uv_records(b);assert len(uv)==len(rs)
   geom.append(dict(model=n,instances=r['instance_count'],shapes=rs,uv_shapes=len(uv),source_sha256=sha(b),glb_sha256=sha(f.read_bytes()),inverse_rest_max_error=res))
  except (KeyError,ValueError,AssertionError,IndexError,struct.error) as exc:
   geometry_errors.append(dict(model=n,error=repr(exc)))
   (glb/(n+'.glb')).unlink(missing_ok=True)
   for par in requirements[n]['variants']:
    variants.append(dict(model=n,free_param=par['free_param_u32'],additional_param=par['additional_param'],status='missing_geometry',error=repr(exc)))
   continue
  mats=[x for x in fmats if x['source']==base_stems[n]]
  if 'candidate_stem' in r:assert {x['model'] for x in mats}=={base_stems[n]},(n,mats)
  for par in requirements[n]['variants']:
   fp=par['free_param_u32'];ap=par['additional_param'];v=dict(model=n,free_param=fp,additional_param=ap,albedo_candidates=[]);variants.append(v)
   try:
    assert mats and not any(e['target']==n and e['stage']=='fmat' for e in errors),'incomplete material catalog'
    for mat in mats:
     for tn in mat['texture_refs']:
      if not tn.endswith('_Alb'):continue
      stem=base_stems[n]+('ReBody'+str(fp&31) if tn.startswith('mReBody_') else 'ReFabric'+str((fp>>5)&31) if tn.startswith('mReFabric_') else '')
      hits=[t for t in tex if t['target']==n and t['name']==tn and t['source_stem']==stem]
      if not hits and n in ('FtrDishes','FtrPlasmaball','FtrBingo','FtrTakkyu') and fp==0 and ap==0 and tn=='mReBody_Alb':
       hits=[t for t in tex if t['target']==n and t['name']==tn and t['source_stem']==n];stem=n
      assert len(hits)==1,(n,tn,stem,len(hits))
      v['albedo_candidates'].append(dict(material=mat['material'],texture=tn,selected=hits[0],expected_stem=stem))
    assert v['albedo_candidates']
    data,audit=build(f.read_bytes(),uv,v['albedo_candidates'],png);dest=color/f'{n}-{fp:08x}-{ap:08x}.glb';dest.write_bytes(data);re2=trimesh.load(dest,force='scene',process=False)
    assert np.allclose(re.bounds,re2.bounds,atol=1e-6,rtol=0) and sum(len(g.faces) for g in re.geometry.values())==sum(len(g.faces) for g in re2.geometry.values())
    v.update(status='color_preview',file=dest.name,sha256=sha(data),shapes=len(audit),textured=sum(x['albedo'] is not None for x in audit))
   except (KeyError,ValueError,AssertionError,IndexError,struct.error) as exc:
    (color/f'{n}-{fp:08x}-{ap:08x}.glb').unlink(missing_ok=True)
    v.update(status='unresolved',error=repr(exc));variant_errors.append(dict(model=n,free_param=fp,additional_param=ap,error=repr(exc)))
 report=dict(**cnt,textures=len(tex),formats=dict(collections.Counter(t['format'] for t in tex)),fmat=len(fmats),models=len(geom),instances=sum(r['instances'] for r in geom),meshes=sum(len(r['shapes']) for r in geom),triangles=sum(s['triangles'] for r in geom for s in r['shapes']),color_variants=sum(v['status']=='color_preview' for v in variants),color_shapes=sum(v.get('shapes',0) for v in variants),textured_shapes=sum(v.get('textured',0) for v in variants),errors=errors,geometry_errors=geometry_errors,variant_errors=variant_errors,requested_models=32,requested_placements=61,requested_variant_keys=sum(len(requirements[r['model']]['variants']) for r in batch['targets']),runtime_verified=False)
 assert report['models']+len(geometry_errors)==32 and report['color_variants']+len(variant_errors)+sum(v['status']=='missing_geometry' for v in variants)==len(variants)==report['requested_variant_keys'] and len(geom)>0
 assert (report['bntx_containers'],report['textures'],report['fmat'],report['models'],report['instances'],report['meshes'],report['triangles'],report['requested_variant_keys'],report['color_variants'],report['color_shapes'],report['textured_shapes'])==(102,500,82,31,60,83,32734,42,41,105,95),report
 assert not errors and len(geometry_errors)==1 and geometry_errors[0]['model']=='ToolFishingrodOutdoor' and not variant_errors,report
 case_rows=[]
 for r in batch['case_candidates']:
  n=r['model'];vs=[v for v in variants if v['model']==n];assert len(vs)==len(requirements[n]['variants']) and all(v['status']=='color_preview' for v in vs)
  case_rows.append(dict(model=n,item_id=r['item_id'],original_fmdl=r['candidate_stem'],source_candidates=r['source_candidates'],variants=vs,mapping_accepted_for_base_color_preview=True,runtime_verified=False))
 assert len(case_rows)==4 and sum(len(r['variants']) for r in case_rows)==13
 save(out/'case_mapping_evidence.json',case_rows)
 for n,o in [('report.json',report),('geometry.json',geom),('texture_catalog.json',tex),('material_refs.json',fmats),('color_variants.json',variants)]:save(out/n,o)
 print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--paths',type=Path,required=True);p.add_argument('--raw',type=Path,required=True);p.add_argument('--req',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.paths,a.raw,a.req,a.out)
