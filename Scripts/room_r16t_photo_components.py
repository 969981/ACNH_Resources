#!/usr/bin/env python3
"""Build source-backed photo/poster component previews with untouched frame geometry.
Packed room bit3 selects conditional frame; no native attachment or runtime shader claim."""
import argparse,collections,hashlib,io,json,struct
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from room_r15i_color_glb import parse_glb,glb
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def replace_image(src,material,png):
 d,bin=parse_glb(src);before=bytes(bin);buf=bytearray(before)
 mat,=[x for x in d['materials'] if x['name']==material]
 ti=mat['pbrMetallicRoughness']['baseColorTexture']['index'];t=d['textures'][ti];old=d['images'][t['source']]
 assert old['mimeType']=='image/png'
 # New texture and image, avoiding mutation of other shared consumers.
 buf.extend(b'\0'*(-len(buf)%4));off=len(buf);buf.extend(png);v=len(d['bufferViews']);d['bufferViews'].append(dict(buffer=0,byteOffset=off,byteLength=len(png)))
 ii=len(d['images']);d['images'].append(dict(bufferView=v,mimeType='image/png',name='native-photo'))
 ni=len(d['textures']);d['textures'].append(dict(t,source=ii));mat['pbrMetallicRoughness']['baseColorTexture']['index']=ni
 d['buffers'][0]['byteLength']=len(buf);out=glb(d,buf);rd,rb=parse_glb(out);od,ob=parse_glb(src)
 assert rb[:len(ob)]==ob and rd['nodes']==od['nodes'] and rd['meshes']==od['meshes'] and rd['accessors']==od['accessors']
 m,=[x for x in rd['materials'] if x['name']==material];t=rd['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']];v=rd['bufferViews'][rd['images'][t['source']]['bufferView']]
 assert rb[v['byteOffset']:v['byteOffset']+v['byteLength']]==png
 return out
def main(a):
 a.out.mkdir(parents=True,exist_ok=True);dest=a.out/'glb';dest.mkdir(exist_ok=True)
 pp=a.rooms/'placements.json';assert sha(pp.read_bytes())=='71c28c17dbd5aa6894ca985dfec733309d058e210d07b7c1c41fb26a1c472b6b'
 rows=read(a.photo/'plan/PhotoNativeSourceCore.v1.json');assert len(rows)==9
 tex=read(a.photo/'result/texture_catalog.json');assert len(tex)==7
 meta={r['item_id']:r for r in read(a.meta/'ResidualNativeModelRemakeCore.v1.json')};cat={r['item_id']:r for r in read(a.cat/'FurniturePlacementCore.v1.json')}
 original={(r['npc'],r['ordinal']):r for r in read(pp)};assert len(original)==6003
 shared=read(a.shared/'component_previews.json');fm=read(a.audit/'material_refs.json')
 anchors={}
 for name,need in [('01afe3e0',['uVar9 != 0x74','>> 3 & 1','FtrBromideFrame','FtrBromideFrameWall','*puVar4 & 7']),('015281a0',['0x74','bVar4 >> 3 & 1','FtrBromideFrameWall']),('0152df00',['FUN_01adf970','FUN_039a9540','&DAT_0520f1b8'])]:
  p=Path('derived/3.0.3/ghidra12.2/c')/name[4:6]/(name+'.c');b=p.read_bytes();assert all(x in b.decode() for x in need);anchors[name]=sha(b)
 missing=[dict(p,npc=room['npc']) for room in read(a.ready/'room_readiness.json') for p in room['missing']];assert len(missing)==92
 results=[]
 for r in rows:
  q=meta[r['item_id']];c=cat[r['item_id']]
  t,=[t for t in tex if t['source']==r['native_model']];png=(a.photo/'result/png'/t['file']).read_bytes();assert sha(png)==t['png_sha256']
  with Image.open(io.BytesIO(png)) as im:assert sha(im.tobytes())==t['pixel_sha256']
  placements=[p for p in missing if p['item_id']==r['item_id']];assert len(placements)==q['placements'] and len(placements)>0
  assert len(placements)==(r['placements'] if isinstance(r['placements'],int) else len(r['placements']))
  for p in placements:
   o=original[p['npc'],p['ordinal']];ident,h2,h3,fp=struct.unpack('<HBBI',int(o['packed_item_hex'],16).to_bytes(8,'little'));assert ident==r['item_id'] and (h2,h3,fp)==(o['system_param'],o['additional_param'],o['free_param_u32']) and (fp,h3)==(p['free_param_u32'],p['additional_param'])
   bit=(h2>>3)&1;body=fp&7
   if r['kind']=='Bromide':
    assert c['kind_enum']==0x74 and q['definition'] is not None
    if body>=q['definition']['body_count']:body=0
    stem='FtrBromideFrameWall' if bit else 'FtrBromideFrame';tag=stem+'-body'+str(body)
   else:
    stem='FtrNpcPoster';tag=stem+'-base'
   candidate,=[x for x in shared if x['source']==stem and x['file']==tag+'.glb']
   m,=[x for x in fm if x['source']==stem and 'mBody_Alb' in x['texture_refs']]
   f=a.shared/'components'/candidate['file'];src=f.read_bytes();assert sha(src)==candidate['sha256']
   out=replace_image(src,m['material'],png);file=dest/f'{p["npc"]}-{p["ordinal"]:02d}-{ident}.glb';file.write_bytes(out)
   before=trimesh.load(io.BytesIO(src),file_type='glb',force='scene',process=False);after=trimesh.load(file,force='scene',process=False)
   assert np.allclose(before.bounds,after.bounds,atol=1e-6,rtol=0) and sum(len(g.faces) for g in before.geometry.values())==sum(len(g.faces) for g in after.geometry.values())
   results.append(dict(npc=p['npc'],ordinal=p['ordinal'],item_id=ident,kind=r['kind'],kind_enum=c['kind_enum'],layer=o['layer'],packed_item_hex=o['packed_item_hex'],byte2_bit3=bit,free_param=fp,additional_param=h3,conditional_frame=stem,body_index=body,texture_source=t['source'],texture_name=t['name'],pixel_sha256=t['pixel_sha256'],material=m['material'],slot='mBody_Alb',file=file.name,sha256=sha(out),frame_sha256=sha(src),triangles=sum(len(g.faces) for g in after.geometry.values()),native_actor_input_verified=False,attachment_matrix=None,room_preview_accepted=False,runtime_verified=False))
 assert len(results)==9 and len({(x['npc'],x['ordinal']) for x in results})==9
 report=dict(placements=len(results),components=len(results),textures=len({r['pixel_sha256'] for r in results}),frames=dict(collections.Counter(r['conditional_frame'] for r in results)),triangles=sum(r['triangles'] for r in results),room_preview_keys=0,runtime_verified=False,source_anchors=anchors)
 save(a.out/'PhotoDisplayComponentCore.v1.json',results);save(a.out/'report.json',report);print(json.dumps(report));print('PHOTO_COMPONENTS',json.dumps(results))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('photo','meta','rooms','cat','shared','audit','ready','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
