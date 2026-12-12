#!/usr/bin/env python3
"""R16N exact ice-family source and gradient-pixel audit, without inventing shader semantics."""
import argparse,collections,hashlib,json,struct,subprocess
from pathlib import Path
from PIL import Image
from room_r15h_texture_core import decode_bntx,fmat_refs,FORMATS
FORMATS[0x2006]=(16,7,'BC7','RGBA')
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model'
MODELS={'FtrIcePillar','FtrIceScreen','FtrIceTableL','FtrIceChairS','FtrIceGate','FtrIceArt'}
SUFFIX='.Nin_NX_NVN.zs'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def plan(residual,out):
 out.mkdir(parents=True,exist_ok=True);rows=[r for r in read(residual/'ResidualRoomResourceCore.v1.json') if r['reason']=='gradient_shader_unresolved']
 assert len(rows)==32 and {r['model'] for r in rows}==MODELS
 keys=sorted({(r['model'],r['free_param'],r['additional_param']) for r in rows});assert len(keys)==8
 required={n:{n}|{n+'ReBody'+str(fp&31) for m,fp,ap in keys if m==n} for n in MODELS}
 tree=subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip();assert tree=='ca01708ede6aa6f1b4aa9250d334732ad8a91d20'
 paths=[]
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not line:continue
  meta,path=line.decode().split('\t',1);_,kind,blob=meta.split()
  if kind!='blob' or not path.endswith(SUFFIX):continue
  stem=Path(path).name[:-len(SUFFIX)]
  hits=[n for n in MODELS if stem==n or stem.startswith(n+'ReBody') or stem.startswith(n+'ReFabric')]
  if not hits:continue
  assert len(hits)==1
  paths.append(dict(path=path,git_blob=blob,stem=stem,target=hits[0]))
 assert MODELS<={r['stem'] for r in paths} and len({r['path'] for r in paths})==len(paths)
 save(out/'ice_plan.json',dict(selected_paths=sorted(paths,key=lambda r:r['path']),targets=[],surfaces=[],clock_candidates=[],required_keys=[dict(model=n,free_param=fp,additional_param=ap,expected_body_stem=n+'ReBody'+str(fp&31)) for n,fp,ap in keys],placements=rows,planning_only=True,runtime_verified=False))
 (out/'selected_paths.txt').write_text(''.join('/'+r['path']+'\n' for r in paths))
 print('ICE_PLAN',json.dumps(dict(paths=len(paths),keys=len(keys),placements=len(rows),model_counts=dict(collections.Counter(r['target'] for r in paths)))))
def audit(planfile,raw,out):
 out.mkdir(parents=True,exist_ok=True);png=out/'png';png.mkdir(exist_ok=True)
 p=read(planfile);ev=read(raw/'batch01_evidence.json');expected={x['path']:x['git_blob'] for x in p['selected_paths']}
 assert expected=={x['path']:x['git_blob'] for x in ev} and all(x['status']=='extracted' for x in ev)
 fm=[];tex=[];errors=[]
 for e in ev:
  for leaf in e['leaves']:
   if leaf['format'] not in ('bfres','bntx'):continue
   b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256'];sources=[]
   if leaf['format']=='bntx':sources.append(b)
   else:
    fm.extend(dict(x,source=e['stem'],target=e['target'],source_sha256=sha(b)) for x in fmat_refs(b))
    ep=struct.unpack_from('<Q',b,0xb8)[0]
    if ep and ep+16<=len(b):
     o,n=struct.unpack_from('<QQ',b,ep)
     if n and o+n<=len(b) and b[o:o+4]==b'BNTX':sources.append(b[o:o+n])
   for j,s in enumerate(sources):
    try:
     for k,(t,im) in enumerate(decode_bntx(s)):
      if not t['name'].endswith('_Grd'):continue
      f=png/f'{leaf["file"]}-{j}-{k}.png';im.save(f,compress_level=1)
      with Image.open(f) as re:assert sha(re.tobytes())==t['pixel_sha256']
      rowpixels=[sha(im.crop((0,y,im.width,y+1)).tobytes()) for y in range(im.height)]
      tex.append(dict(t,source=e['stem'],target=e['target'],file=f.name,png_sha256=sha(f.read_bytes()),row_pixel_sha256=rowpixels,row_count=im.height,shader_row_semantics=None))
    except (AssertionError,ValueError,KeyError,struct.error,IndexError) as exc:errors.append(dict(source=e['stem'],error=repr(exc)))
 joins=[]
 for k in p['required_keys']:
  n=k['model'];st=k['expected_body_stem'];slots=sorted({s for m in fm if m['source']==n for s in m['texture_refs'] if s.endswith('_Grd')})
  hits=[t for t in tex if t['target']==n and t['name'] in slots and t['source']==st]
  base=[t for t in tex if t['target']==n and t['name'] in slots and t['source']==n]
  joins.append(dict(k,gradient_slots=slots,exact_variant_hits=hits,base_candidates=base,shader_mapping_verified=False,room_preview_accepted=False))
 report=dict(source_paths=len(ev),models=len({x['target'] for x in fm}),fmat=len(fm),gradient_textures=len(tex),required_keys=len(joins),exact_stem_gradient_keys=sum(bool(j['exact_variant_hits']) for j in joins),errors=errors,shader_mapping_verified=0,room_preview_keys=0,runtime_verified=False)
 for n,v in [('IceGradientTextureCore.v1.json',dict(report=report,keys=joins,textures=tex)),('material_refs.json',fm),('report.json',report)]:save(out/n,v)
 print(json.dumps(report));print('GRADIENT_JOINS',json.dumps([dict(model=j['model'],free_param=j['free_param'],slots=j['gradient_slots'],variant_hits=[(t['source'],t['width'],t['height']) for t in j['exact_variant_hits']],base_hits=[(t['source'],t['width'],t['height']) for t in j['base_candidates']]) for j in joins]))
if __name__=='__main__':
 p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
 q=s.add_parser('plan');q.add_argument('--residual',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
 q=s.add_parser('audit');q.add_argument('--plan',type=Path,required=True);q.add_argument('--raw',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
 a=p.parse_args()
 if a.cmd=='plan':plan(a.residual,a.out)
 else:audit(a.plan,a.raw,a.out)
