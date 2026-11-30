#!/usr/bin/env python3
"""Exact native FMAT Albedo bindings for special floor/wall modules; opaque previews."""
import argparse, collections, hashlib, io, json, struct
from pathlib import Path
from PIL import Image
import numpy as np,trimesh
from room_r15j_builder import shell,single,parse
from room_r15h_texture_core import decode_bntx,fmat_refs,FORMATS
FORMATS[0x2006]=(16,7,'BC7','RGBA')
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def main(raws,out):
 out.mkdir(parents=True,exist_ok=True);dest=out/'glb';dest.mkdir(exist_ok=True);rows=[];cnt=collections.Counter()
 for raw in raws:
  ev=json.loads((raw/'batch01_evidence.json').read_text())
  for r in ev:
   n=r['stem']
   if not n.startswith('RoomSp'):continue
   for m in r['leaves']:
    if m['format']!='bfres':continue
    b=(raw/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];models,audit=shell(b);mats=list(fmat_refs(b));ep=struct.unpack_from('<Q',b,0xb8)[0];o,sz=struct.unpack_from('<QQ',b,ep);assert b[o:o+4]==b'BNTX' and o+sz<=len(b)
    tex={}
    for t,im in decode_bntx(b[o:o+sz]):
     if not t['name'].endswith('_Alb'):continue
     s=io.BytesIO();im.save(s,format='PNG');p=s.getvalue();assert sha(Image.open(io.BytesIO(p)).tobytes())==t['pixel_sha256'];assert t['name'] not in tex;tex[t['name']]=(p,t['pixel_sha256'])
    for name,parts in models.items():
     material={};ar=[];visible=[]
     for sn,mat,v,f,uv in parts:
      if mat in ('mShadow','mSoftMesh'):cnt['omitted_diagnostic_shapes']+=1;continue
      matches=[x for x in mats if x['model']==name and x['material']==mat and sn in x['shapes']];assert len(matches)==1,(name,sn,mat)
      names=[t for t in matches[0]['texture_refs'] if t.endswith('_Alb')];hits=[t for t in names if t in tex];assert len(hits)<=1
      selected=hits[0] if hits and uv is not None else None
      if selected:material[mat]=tex[selected][0]
      visible.append((sn,mat,v,f,uv));ar.append(dict(shape=sn,material=mat,texture=selected,expected_albedo=names,uv_available=uv is not None,pixel_sha256=tex[selected][1] if selected else None));cnt['visible_shapes']+=1;cnt['textured_shapes']+=bool(selected);cnt['triangles']+=len(f)
     if not visible:continue
     data=single(visible,material);p=dest/(name+'.glb');assert not p.exists();p.write_bytes(data);d,buf=parse(data);re=trimesh.load(p,force='scene',process=False);assert sum(len(g.faces) for g in re.geometry.values())==sum(len(x[3]) for x in visible) and np.isfinite(re.bounds).all()
     for mesh,a in zip(d['meshes'],ar):
      mm=d['materials'][mesh['primitives'][0]['material']]['pbrMetallicRoughness'];assert ('baseColorTexture' in mm)==bool(a['texture'])
      if a['texture']:
       im=d['images'][d['textures'][mm['baseColorTexture']['index']]['source']];v=d['bufferViews'][im['bufferView']];off=v.get('byteOffset',0);assert sha(Image.open(io.BytesIO(buf[off:off+v['byteLength']])).tobytes())==a['pixel_sha256']
     rows.append(dict(source=n,model=name,file=p.name,sha256=sha(data),source_sha256=m['sha256'],shapes=ar,runtime_verified=False))
 report=dict(sources=len({r['source'] for r in rows}),modules=len(rows),**cnt,neutral_shapes=cnt['visible_shapes']-cnt['textured_shapes'],runtime_verified=False,limitations='Opaque Albedo preview; shared outside textures, native shader and UV orientation unverified. Shadow/softmesh omitted.')
 assert (report['sources'],report['modules'],report['visible_shapes'],report['textured_shapes'],report['triangles'],report['omitted_diagnostic_shapes'],report['neutral_shapes'])==(9,169,362,354,6408,232,8),report
 save(out/'modules.json',rows);save(out/'report.json',report);print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,nargs='+',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.raw,a.out)
