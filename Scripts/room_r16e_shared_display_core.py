#!/usr/bin/env python3
"""R16E: exact clothing form domains and shared preview components.
All outputs are independent component candidates; no room readiness promotion."""
import argparse,collections,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
import numpy as np,trimesh
from room_r16d_multi_fmdl import read_model_leaf_indexed,decode_indexed,uv_records_indexed
from room_r15i_color_glb import build
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def table(p):
 b=p.read_bytes();n,size,nc=struct.unpack_from('<IIH',b);start=28 if b[10]==1 else 12
 if start==28:assert b[12:16]==b'VSCB'
 cols=[struct.unpack_from('<II',b,start+8*i) for i in range(nc)]
 fields={f'{k:08X}':(o,(cols[i+1][1] if i+1<nc else size)-o) for i,(k,o) in enumerate(cols)}
 off=start+8*nc;assert len(fields)==nc and off+n*size<=len(b)
 return b,fields,[b[off+i*size:off+(i+1)*size] for i in range(n)]
def val(r,fields,k):
 o,n=fields[k];return r[o:o+n]
def num(r,f,k):return int.from_bytes(val(r,f,k),'little')
def string(r,f,k):return val(r,f,k).split(b'\0',1)[0].decode('utf8')
def domain(rows,cols,key):
 d=collections.defaultdict(list)
 for r in rows:
  s=string(r,cols,key);d[zlib.crc32(s.encode())&0xffffffff].append(r)
 return d
def main(plan,raw,audit,bcsv,out):
 out.mkdir(parents=True,exist_ok=True);geo=out/'geometry';geo.mkdir(exist_ok=True);color=out/'components';color.mkdir(exist_ok=True)
 p=read(plan);ev=read(raw/'batch01_evidence.json');fm=read(audit/'material_refs.json');tex=read(audit/'texture_catalog.json')
 assert len(ev)==134 and len(fm)==123 and len(tex)==237
 data={}
 for n in ('ItemParam','ItemPlayerTopsForm','ItemOutfitInfo','ItemOutfitHangerInfo'):
  data[n]=table(bcsv/(n+'.bcsv'))
 ib,ic,ir=data['ItemParam'];assert len(ir)==11178 and len(ic)==107 and sha(ib)=='9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609'
 _,fc,fr=data['ItemPlayerTopsForm'];_,oc,orr=data['ItemOutfitInfo'];_,hc,hr=data['ItemOutfitHangerInfo']
 forms=domain(fr,fc,'13AB5198');outfits=domain(orr,oc,'87BF00E8');hanger={num(r,hc,'54706054'):r for r in hr};items={num(r,ic,'54706054'):r for r in ir}
 joins=[]
 for t in p['targets']:
  if t['kind'] not in ('OnePiece','Tops'):continue
  r=items[t['item_id']];a=num(r,ic,'9FEB9DA6');b=num(r,ic,'7724BF93');f= forms.get(a,[]);o=outfits.get(b,[])
  rec=dict(item_id=t['item_id'],model=t['model'],kind=t['kind'],form_crc=a,outfit_crc=b,item_row_sha256=sha(r),status='unresolved',runtime_verified=False)
  if len(f)==len(o)==1:
   f,o=f[0],o[0];hid=num(o,oc,'46489CE7');h=hanger.get(hid)
   rec.update(status='exact_domain_join',form=string(f,fc,'13AB5198'),form_id=num(f,fc,'54706054'),player_model=string(f,fc,'48EF0398'),torso=string(f,fc,'15D08D9A'),uv_family=string(f,fc,'4E3EE3DE'),outfit=string(o,oc,'87BF00E8'),hanger_id=hid,hanger_model=string(h,hc,'48EF0398') if h is not None else None)
  rec['item_textures']=[{k:x.get(k) for k in ('name','file','pixel_sha256','png_sha256','width','height')} for x in tex if x['source']==t['model']]
  joins.append(rec)
 assert len(joins)==37
 sources={r['stem']:r for r in ev}
 def verified_texture(source,name):
  h=[t for t in tex if t['source']==source and t['name']==name]
  assert len(h)==1,(source,name,len(h))
  t=h[0];assert sha((audit/'png'/t['file']).read_bytes())==t['png_sha256'];return t
 wanted={'FtrHangerTops','FtrBromideFrame','FtrBromideFrameWall','FtrNpcPoster','FtrTorsoTops','FtrTorsoTopsPants'}
 wanted.update(r.get('player_model') for r in joins if r.get('player_model'))
 wanted.update(r.get('torso') for r in joins if r.get('torso'))
 geometries=[];cache={};errors=[];previews=[]
 for stem in sorted(wanted):
  rec=dict(source=stem,status='unresolved',runtime_verified=False);geometries.append(rec)
  try:
   e=sources[stem];leaf,=[m for m in e['leaves'] if m['format']=='bfres']
   b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256']
   assert struct.unpack_from('<H',b,0xdc)[0]==1,'multi FMDL requires explicit attachment'
   s=read_model_leaf_indexed(b,e['path'],0);sc,rs,res=decode_indexed(b,s,0);uv=uv_records_indexed(b,0);assert set(uv)=={r['shape'] for r in rs}
   f=geo/(stem+'.glb');f.write_bytes(sc.export(file_type='glb'));re=trimesh.load(f,force='scene',process=False)
   assert sum(len(g.faces) for g in re.geometry.values())==sum(r['triangles'] for r in rs) and np.max(abs(sc.bounds-re.bounds))<1e-5
   rec.update(status='rest_geometry_validated',fmdl=s['name'],source_sha256=leaf['sha256'],file=f.name,sha256=sha(f.read_bytes()),triangles=sum(r['triangles'] for r in rs),shapes=len(rs),uv_shapes=len(uv),bounds=re.bounds.tolist())
   cache[stem]=(f,uv)
  except (AssertionError,ValueError,KeyError,IndexError,struct.error) as e:rec['error']=repr(e)
 def preview(stem,tag,bindings,scope):
  f,uv=cache[stem];materials=[m for m in fm if m['source']==stem]
  candidates=[]
  for mat in materials:
   for name in mat['texture_refs']:
    if not name.endswith('_Alb'):continue
    src,tn=bindings.get(name,(stem,name))
    t=verified_texture(src,tn)
    candidates.append(dict(material=mat['material'],texture=name,selected=t,source=src))
  assert candidates
  b,a=build(f.read_bytes(),uv,candidates,audit/'png')
  dst=color/(tag+'.glb');dst.write_bytes(b)
  re=trimesh.load(dst,force='scene',process=False);orig=trimesh.load(f,force='scene',process=False)
  assert np.allclose(re.bounds,orig.bounds,atol=1e-6,rtol=0) and sum(len(g.faces) for g in re.geometry.values())==sum(len(g.faces) for g in orig.geometry.values())
  return dict(source=stem,file=dst.name,sha256=sha(b),scope=scope,bindings=candidates,shapes=len(a),textured=sum(x['albedo'] is not None for x in a),runtime_verified=False,accepted_room_preview=False)
 for stem in ('FtrBromideFrame','FtrBromideFrameWall'):
  for i in range(8):
   try:previews.append(preview(stem,stem+'-body'+str(i),{'mReBody_Alb':(stem+'ReBody'+str(i),'mReBody_Alb')},'frame_palette_only_original_placeholder_photo'))
   except (AssertionError,ValueError,KeyError,IndexError,struct.error) as e:errors.append(dict(source=stem,body=i,error=repr(e)))
 for stem in ('FtrHangerTops','FtrTorsoTops','FtrTorsoTopsPants','FtrNpcPoster'):
  try:previews.append(preview(stem,stem+'-base',{},'shared_component_base_not_item_specific'))
  except (AssertionError,ValueError,KeyError,IndexError,struct.error) as e:errors.append(dict(source=stem,error=repr(e)))
 # Item-specific photo and clothing bindings remain explicit candidates.
 for r in joins:
  r['geometry_status']=next((g['status'] for g in geometries if g['source']==r.get('player_model')),'unresolved')
  r['material_slots']=[m for m in fm if m['source']==r.get('player_model')]
  r['exact_slot_texture_names']=sorted({x['name'] for x in r['item_textures']} & {n for m in r['material_slots'] for n in m['texture_refs']})
  r['room_preview_accepted']=False
 photo=[]
 for t in p['targets']:
  if t['kind'] not in ('Bromide','Poster'):continue
  stems={s['stem'] for s in t['exact_item_source_candidates']}
  photo.append(dict(item_id=t['item_id'],model=t['model'],kind=t['kind'],variants=t['variants'],placements=t['placements'],textures=[x for x in tex if x['source'] in stems],frame_sources=['FtrBromideFrame','FtrBromideFrameWall'] if t['kind']=='Bromide' else ['FtrNpcPoster'],dynamic_slot='mBody_Alb',room_preview_accepted=False,runtime_verified=False))
 report=dict(clothing_targets=len(joins),exact_domain_joins=sum(r['status']=='exact_domain_join' for r in joins),geometry_candidates=len(geometries),geometry_validated=sum(r['status']=='rest_geometry_validated' for r in geometries),frame_palette_previews=sum(r['scope'].startswith('frame_palette') for r in previews),other_component_previews=sum(not r['scope'].startswith('frame_palette') for r in previews),photo_poster_targets=len(photo),accepted_room_preview_keys=0,geometry_errors=[r for r in geometries if r['status']!='rest_geometry_validated'],preview_errors=errors,source_hashes={k:sha(v[0]) for k,v in data.items()},runtime_verified=False)
 for n,o in [('ClothingDisplayCore.v1.json',joins),('PhotoPosterDisplayCore.v1.json',photo),('geometry.json',geometries),('component_previews.json',previews),('report.json',report)]:save(out/n,o)
 db=sqlite3.connect(out/'SharedDisplayCore.v1.sqlite3')
 for n,rows in [('clothing',joins),('photo_poster',photo),('geometry',geometries),('component_preview',previews)]:
  db.execute(f'CREATE TABLE {n}(id INTEGER PRIMARY KEY,record_json TEXT NOT NULL)')
  db.executemany(f'INSERT INTO {n}(record_json) VALUES(?)',[(json.dumps(r,ensure_ascii=False),) for r in rows])
 db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report));print('CLOTHING',json.dumps([dict(model=r['model'],form=r.get('form'),outfit=r.get('outfit'),hanger=r.get('hanger_model'),geometry=r['geometry_status'],slots=r['exact_slot_texture_names']) for r in joins],ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('plan','raw','audit','bcsv','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.plan,a.raw,a.audit,a.bcsv,a.out)
