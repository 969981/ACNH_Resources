#!/usr/bin/env python3
"""R16O source shader-param and gradient row equality evidence, not runtime mapping."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
from PIL import Image
from acnh303_round47_cedar_fmat import parse_fres
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 prior=read(a.prior/'result/IceGradientTextureCore.v1.json');plan=read(a.prior/'plan/ice_plan.json');ev=read(a.raw/'batch01_evidence.json')
 assert len(ev)==len(plan['selected_paths'])==len(prior['textures'])==6 and {r['path']:r['git_blob'] for r in ev}=={r['path']:r['git_blob'] for r in plan['selected_paths']}
 mats=[];grad=[];groups=collections.defaultdict(list)
 for r in ev:
  for m in r['leaves']:
   if m['format']!='bfres':continue
   b=(a.raw/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256']
   parsed=parse_fres(b);assert parsed['status']=='STRUCTURAL_FMDL_FMAT_SHADERPARAM_READ'
   for x in parsed['materials']:
    mats.append(dict(x,source=r['stem'],source_sha256=m['sha256']))
 for t in prior['textures']:
  p=a.prior/'result/png'/t['file'];assert sha(p.read_bytes())==t['png_sha256']
  with Image.open(p) as im:
   assert im.size==(128,9) and sha(im.tobytes())==t['pixel_sha256']
   rows=[]
   for y in range(9):
    row=im.crop((0,y,128,y+1));pixels=list(row.getdata());digest=sha(row.tobytes());assert digest==t['row_pixel_sha256'][y]
    rows.append(dict(row=y,sha256=digest,first=pixels[0],middle=pixels[64],last=pixels[-1],distinct_colors=len(set(pixels))));groups[digest].append(dict(model=t['target'],row=y))
   grad.append(dict(model=t['target'],pixel_sha256=t['pixel_sha256'],rows=rows))
 assert len(mats)==len(grad)==6
 names=collections.defaultdict(list)
 for m in mats:
  for p in m['shader_params']:
   names[p['name']].append(dict(model=m['source'],raw_type=p['type_raw_byte'],size=p['declared_data_size'],bounded=p['source_offset_and_length_bounded'],raw_hex=p['raw_source_param_prefix_hex'],raw_sha256=p['raw_source_param_bytes_sha256'],uniform_offset=p['shader_uniform_offset_raw_u32']))
 report=dict(models=6,materials=len(mats),shader_params=sum(len(m['shader_params']) for m in mats),distinct_names=len(names),bounded_params=sum(p['source_offset_and_length_bounded'] for m in mats for p in m['shader_params']),gradient_rows=54,distinct_row_pixels=len(groups),distinct_gradient_pixels=len({g['pixel_sha256'] for g in grad}),runtime_mapping_verified=0,room_preview_keys=0,runtime_verified=False)
 save(a.out/'IceShaderParameterCore.v1.json',dict(report=report,materials=mats,parameters_by_name=dict(names),gradient_rows=grad,row_equivalence=dict(groups)));save(a.out/'report.json',report)
 print(json.dumps(report));print('PARAM_NAMES',json.dumps({k:len(v) for k,v in names.items()}));print('GRADIENT_ROWS',json.dumps(grad))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('prior','raw','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
