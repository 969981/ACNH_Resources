#!/usr/bin/env python3
"""R16T source-backed music previews, explicit arcade frames and separate rod FMDLs."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r16d_multi_fmdl import read_model_leaf_indexed,decode_indexed,uv_records_indexed
from room_r15h_texture_core import fmat_refs
from room_r15i_color_glb import build
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True);dst=a.out/'color';dst.mkdir(exist_ok=True);parts=a.out/'components';parts.mkdir(exist_ok=True)
 rows=read(a.source/'plan/FinalSpecialSourceCore.v1.json');assert len(rows)==5
 tex=read(a.source/'result/texture_catalog.json');assert len(tex)==49
 ev=read(a.raw/'batch01_evidence.json');plan=read(a.source/'plan/special_plan.json');assert len(ev)==12 and {r['path']:r['git_blob'] for r in ev}=={r['path']:r['git_blob'] for r in plan['selected_paths']}
 sch,=[r for r in read(a.schedule/'ArcadeTextureScheduleCore.v1.json') if r['model']=='FtrArcadegameMahjong'];assert sch['keys'][0]['frame']==0
 schedtex={t['name']:t for t in sch['source_texture_bindings']}
 unknown=[dict(stem=r['stem'],member=l['member'],sha256=l['sha256'],size=l['size']) for r in ev for l in r['leaves'] if l['format']=='unknown']
 results=[];errors=[]
 for id in sorted({r['placement']['item_id'] for r in rows}):
  group=[r for r in rows if r['placement']['item_id']==id];q=group[0]['identity'];stem=q['native_model_field'];n=q['requested_model'];fp=group[0]['placement']['free_param_u32'];ap=group[0]['placement']['additional_param'];assert all((r['placement']['free_param_u32'],r['placement']['additional_param'])==(fp,ap) for r in group)
  e,=[r for r in ev if r['stem']==stem];leaf,=[l for l in e['leaves'] if l['format']=='bfres'];raw=(a.raw/'raw'/leaf['file']).read_bytes();assert sha(raw)==leaf['sha256']
  fm=list(fmat_refs(raw));count=struct.unpack_from('<H',raw,0xdc)[0];assert count==(2 if id==8473 else 1)
  for i in range(count):
   rec=dict(item_id=id,model=n,native_model=stem,index=i,free_param=fp,additional_param=ap,placements=len(group),source_sha256=sha(raw),status='unresolved',runtime_verified=False);results.append(rec)
   try:
    s=read_model_leaf_indexed(raw,e['path'],i);sc,rs,res=decode_indexed(raw,s,i);uv=uv_records_indexed(raw,i);assert set(uv)=={x['shape'] for x in rs}
    rec.update(fmdl=s['name'],bones=s['bones'],triangles=sum(x['triangles'] for x in rs),bounds=sc.bounds.tolist(),inverse_rest_max_error=res)
    if id==8473:assert s['name'] in ('Main','Sub') and fp==1
    else:assert s['name']==stem
    mats=[m for m in fm if m['model']==s['name']];assert mats
    frames=[None] if id!=8227 else sorted({k['texture'] for k in sch['keys']})
    for frame in frames:
     bindings=[]
     for m in mats:
      for tn in m['texture_refs']:
       if not tn.endswith('_Alb'):continue
       st=stem+'ReBody'+str(fp&7) if id==8473 and tn.startswith('mReBody_') else stem
       wanted=frame if id==8227 and tn=='mMonitor_Alb' else tn
       hit,=[t for t in tex if t['source']==st and t['name']==wanted]
       if wanted==frame and frame is not None:assert hit['pixel_sha256']==schedtex[frame]['pixel_sha256']
       png=a.source/'result/png'/hit['file'];assert sha(png.read_bytes())==hit['png_sha256']
       with Image.open(png) as im:assert sha(im.tobytes())==hit['pixel_sha256']
       bindings.append(dict(material=m['material'],texture=tn,selected=hit))
     assert bindings
     data,au=build(sc.export(file_type='glb'),uv,bindings,a.source/'result/png')
     name=f'{n}-{fp:08x}-{ap:08x}.glb' if id in (2432,2492) else f'{n}-{s["name"]}-{frame or "rest"}.glb'
     path=(dst if id in (2432,2492) else parts)/name;path.write_bytes(data);check=trimesh.load(path,force='scene',process=False);assert np.allclose(sc.bounds,check.bounds,atol=1e-5,rtol=0) and sum(len(g.faces) for g in check.geometry.values())==rec['triangles']
     rec.setdefault('outputs',[]).append(dict(file=name,sha256=sha(data),frame_texture=frame,bindings=bindings,textured=sum(x['albedo'] is not None for x in au),shapes=len(au)))
    rec['status']='color_preview' if id in (2432,2492) else 'component_preview'
   except (AssertionError,ValueError,KeyError,IndexError,struct.error) as exc:rec['error']=repr(exc);errors.append(dict(item_id=id,index=i,error=repr(exc)))
 variants=[]
 for rec in results:
  if rec['status']=='color_preview':
   o,=rec['outputs'];variants.append(dict(model=rec['model'],item_id=rec['item_id'],native_model=rec['native_model'],free_param=rec['free_param'],additional_param=rec['additional_param'],status='color_preview',file=o['file'],sha256=o['sha256'],runtime_verified=False))
 report=dict(fmdl=len(results),music_keys=len(variants),rod_components=sum(r['status']=='component_preview' and r['item_id']==8473 for r in results),arcade_frames=sum(len(r.get('outputs',[])) for r in results if r['item_id']==8227 and r['status']=='component_preview'),unknown_leaves=unknown,errors=errors,runtime_verified=False)
 save(a.out/'FinalSpecialDisplayCore.v1.json',results);save(a.out/'color_variants.json',variants);save(a.out/'report.json',report)
 print(json.dumps(report));print('SPECIAL_COMPONENTS',json.dumps([{k:v for k,v in x.items() if k not in ('outputs','bones')}|{'files':[o['file'] for o in x.get('outputs',[])]} for x in results]))
 assert len(variants)==2 and len(results)==5
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('source','raw','schedule','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
