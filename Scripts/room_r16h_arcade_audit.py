#!/usr/bin/env python3
"""Catalog original arcade family FMDL/FMAt and decoded BNTX pixels.
Do not promote texture candidates or shared geometry to room readiness."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
from PIL import Image
from room_r15h_texture_core import fmat_refs,decode_bntx,FORMATS
FORMATS[0x2006]=(16,7,'BC7','RGBA')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def main(plan,raw,out):
 out.mkdir(parents=True,exist_ok=True);png=out/'png';png.mkdir(exist_ok=True)
 p=read(plan);ev=read(raw/'batch01_evidence.json')
 expected={r['path']:r['git_blob'] for r in p['selected_paths']}
 assert len(expected)==len(ev) and {r['path']:r['git_blob'] for r in ev}==expected
 assert all(r['status']=='extracted' for r in ev)
 rows=[];tex=[];fm=[];models=[];errors=[];formats=collections.Counter();unknown=[]
 for e in ev:
  stem=e['stem']
  for leaf in e['leaves']:
   fmt=leaf['format'];formats[fmt]+=1
   if fmt not in ('bfres','bntx'):
    unknown.append(dict(source=stem,leaf=leaf));continue
   b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256'];rows.append(dict(source=stem,path=e['path'],format=fmt,sha256=leaf['sha256']))
   sources=[]
   if fmt=='bntx':sources.append(b)
   else:
    try:
     h=lambda o:struct.unpack_from('<H',b,o)[0];q=lambda o:struct.unpack_from('<Q',b,o)[0]
     def name(o):
      assert 0<o<len(b) and 0<h(o)<1024 and o+2+h(o)<=len(b)
      return b[o+2:o+2+h(o)].decode()
     assert b[:4]==b'FRES' and struct.unpack_from('<I',b,8)[0]==0x90000
     for i in range(h(0xdc)):
      m=q(0x28)+i*0x78;assert b[m:m+4]==b'FMDL'
      models.append(dict(source=stem,index=i,name=name(q(m+8)),shapes=h(m+0x6a),materials=h(m+0x6c),source_sha256=leaf['sha256']))
     fm.extend(dict(x,source=stem,source_sha256=leaf['sha256']) for x in fmat_refs(b))
     ep=q(0xb8)
     if ep:
      assert ep+16<=len(b)
      o,n=struct.unpack_from('<QQ',b,ep)
      if n and o+n<=len(b) and b[o:o+4]==b'BNTX':sources.append(b[o:o+n])
    except (AssertionError,ValueError,KeyError,struct.error,IndexError) as exc:errors.append(dict(source=stem,stage='FRES/FMAT',error=repr(exc)))
   for j,s in enumerate(sources):
    try:
     for k,(t,im) in enumerate(decode_bntx(s)):
      f=png/f'{leaf["file"]}-{j}-{k}.png';im.save(f,compress_level=1)
      with Image.open(f) as re:assert sha(re.tobytes())==t['pixel_sha256']
      tex.append(dict(t,source=stem,container_sha256=sha(s),file=f.name,png_sha256=sha(f.read_bytes())))
    except (AssertionError,ValueError,KeyError,struct.error,IndexError) as exc:errors.append(dict(source=stem,stage='BNTX',error=repr(exc)))
 by=collections.Counter(x['source'] for x in tex)
 sources=[dict(source=r['source'],path=r['path'],format=r['format'],sha256=r['sha256'],decoded_textures=by[r['source']],material_slots=sorted({t for m in fm if m['source']==r['source'] for t in m['texture_refs']})) for r in rows]
 report=dict(sources=len(ev),leaf_formats=dict(formats),fmdl=len(models),fmat=len(fm),decoded_textures=len(tex),unknown_leaves=len(unknown),errors=errors,accepted_preview_keys=0,runtime_verified=False)
 for n,o in [('report.json',report),('sources.json',sources),('model_catalog.json',models),('material_refs.json',fm),('texture_catalog.json',tex),('unknown_leaves.json',unknown)]:save(out/n,o)
 print(json.dumps(report));print('ARCADE_TEXTURES',json.dumps([dict(source=r['source'],name=r['name'],pixel_sha256=r['pixel_sha256'],width=r['width'],height=r['height']) for r in tex if 'monitor' in r['name'].casefold()],ensure_ascii=False));print('MAHJONG_MATERIALS',json.dumps([r for r in fm if r['source']=='FtrArcadegameMahjong'],ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('plan','raw','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.plan,a.raw,a.out)
