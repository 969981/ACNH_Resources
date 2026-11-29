#!/usr/bin/env python3
"""Independent source FMAT texture references and embedded BNTX pixel export."""
import argparse,collections,hashlib,json,struct,subprocess,tempfile,shutil
from pathlib import Path
from acnh303_villager_house_media import blob,sha
from acnh303_media_l3 import find_leaf,validate_png
from probe_acnh_babybed_textures import valid_bntx_slices,parse_bntx
from acnh303_round47_cedar_fmat import parse_fres,nw_name,u64,bounds
def run(root,plan,out,wimgt):
 out.mkdir(parents=True,exist_ok=True);rows=[]
 for r in json.loads(plan.read_text()):
  b=(root/r['path']).read_bytes();assert blob(b)==r['blob']
  rec={**r,'source_sha256':sha(b),'materials':[],'bntx':[],'errors':[]};rows.append(rec)
  for leaf in find_leaf(b,r['path']):
   data=leaf['data']
   if data[:4]!=b'FRES':continue
   try:
    parsed=parse_fres(data);assert parsed['status']=='STRUCTURAL_FMDL_FMAT_SHADERPARAM_READ'
    for m in parsed['materials']:
     p=m['header_offset'];n=data[p+0x9c];ptr=u64(data,p+0x30)
     if n:bounds(data,ptr,n*8,'FMAT texture names')
     names=[nw_name(data,u64(data,ptr+j*8)) for j in range(n)]
     rec['materials'].append({'model':m['model_name'],'name':m['name'],'texture_refs':names,'shader_params':m['shader_params']})
   except Exception as e:rec['errors'].append('FMAT: '+str(e))
   for off,raw in valid_bntx_slices(data):
    entry={'offset':off,'sha256':sha(raw),'textures':[],'pngs':[]};rec['bntx'].append(entry)
    try:
     entry['textures']=parse_bntx(raw)
     with tempfile.TemporaryDirectory() as tmp:
      tmp=Path(tmp);source=tmp/'source.bntx';source.write_bytes(raw)
      p=subprocess.run([wimgt,'DECODE',str(source),'--dest',str(tmp/'texture.png')],capture_output=True,timeout=180)
      assert p.returncode==0,p.stderr.decode('utf8','replace')[-500:]
      files=sorted(tmp.rglob('*.png'));assert files
      dest=out/r['name']/str(off);dest.mkdir(parents=True,exist_ok=True)
      for f in files:
       v=validate_png(f);target=dest/f.name;shutil.copyfile(f,target)
       entry['pngs'].append({'path':target.relative_to(out).as_posix(),'sha256':sha(target.read_bytes()),'validation':v})
      entry['count_matches']=len(files)==len(entry['textures'])
    except Exception as e:entry['error']=str(e)
  native={t['name'] for x in rec['bntx'] for t in x['textures']}
  for m in rec['materials']:m['local_name_matches']=[n for n in m['texture_refs'] if n in native]
  print(r['name'],len(rec['materials']),len(native),sum(len(x['pngs']) for x in rec['bntx']),flush=True)
  (out/'report.json').write_text(json.dumps({'rows':rows,'runtime_verified':False,'sampler_binding_verified':False,'png_name_binding_verified':False},ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--wimgt',required=True);a=p.parse_args();run(a.root,a.plan,a.out,a.wimgt)
