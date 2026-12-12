#!/usr/bin/env python3
"""Audit original named texture replacement, OP pixels and per-placement display inputs.
No unproven attachment transform, opacity threshold or room readiness promotion."""
import argparse,collections,hashlib,io,json,sqlite3
from pathlib import Path
import numpy as np
from PIL import Image
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(furniture,shared,audit,trans,out):
 out.mkdir(parents=True,exist_ok=True)
 natives={
 '015281a0':['uVar7 = FUN_01ad78cc','case 3:','case 7:','FUN_01529f40','case 4:','FUN_0152a7e0'],
 '01529f40':['param_1 + 0x1298) | 8','FUN_01ada670','FUN_0152da00'],
 '0152a7e0':['uVar4 | 0x10','FUN_01ada670','FUN_0152da00'],
 '0152df00':['uVar8 >> 3 & 1','s_mTops_049a76da','s_mTopsFront_049a76e0','s_mTopsBack_049a76eb','s_mTopsLeft_049a76f5','s_mTopsRight_049a76ff','FUN_01664b40','FUN_039a9540','&DAT_0520f1b8','s_PictureBindPosition_049a78ba'],
 '01664b40':['memcmp','FUN_038fe510','*plVar3 + 0x9d','*plVar3 + 0x30','lVar9 + 0x88','lVar9 + 0x90','plVar3[0xf]'],
 '039a9540':['param_2 + 0x88','param_2 + 0x90','lVar6 + 0x50','lVar6 + 0x78'],
 '01533310':['DAT_0520f1c0 = "mBody_Alb"','DAT_0520f260 = "Player"','DAT_0520f270 = "Furniture"'],
 '01530c60':['FUN_01afe3e0','FUN_01664b40','PTR_s_mReBody_049a7730'],
 }
 anchors={}
 for n,ss in natives.items():
  p=Path('derived/3.0.3/ghidra12.2/c')/n[4:6]/(n+'.c');b=p.read_bytes()
  assert all(s in b.decode() for s in ss),(n,[s for s in ss if s not in b.decode()])
  anchors[n]=dict(path=str(p),sha256=sha(b),anchors=ss)
 rows=read(furniture/'FurnitureClothingDisplayCore.v1.json');geoms=read(furniture/'geometry.json')
 assert len(rows)==37 and all(r['status']=='furniture_form_albedo_preview' for r in rows)
 gidx={r['stem']:r for r in geoms if r['status']=='rest_geometry_validated'}
 tf=read(trans/'FurnitureTransformCore.v1-conditional.json')
 tindex={(r['npc'],r['ordinal']):r for r in tf};assert len(tindex)==len(tf)==6003
 tex=read(audit/'texture_catalog.json')
 def verify(t):
  b=(audit/'png'/t['file']).read_bytes();assert sha(b)==t['png_sha256']
  im=Image.open(io.BytesIO(b));assert sha(im.tobytes())==t['pixel_sha256'];return im
 def stats(t):
  im=verify(t);a=np.asarray(im);a=a[:,:,None] if a.ndim==2 else a
  channels={}
  for i,n in enumerate(im.getbands()):
   x=a[:,:,i];v,c=np.unique(x,return_counts=True);channels[n]=dict(min=int(v.min()),max=int(v.max()),distinct=len(v),zero=int(np.count_nonzero(x==0)),full=int(np.count_nonzero(x==255)),intermediate=int(np.count_nonzero((x>0)&(x<255))),histogram=[[int(y),int(z)] for y,z in zip(v,c)])
  return dict(name=t['name'],mode=im.mode,size=list(im.size),pixel_sha256=t['pixel_sha256'],channels=channels)
 items=[];placements=[]
 for r in rows:
  g=gidx[r['furniture_form']];assert sha((furniture/'color'/r['file']).read_bytes())==r['sha256']
  material=[m for m in g['material_refs'] if m['material']=='mTops'];assert len(material)==1
  slots=material[0]['texture_refs'];s=r['source_textures'];assert set(s)=={'mTops_Alb','mTops_Mix','mTops_Nrm','mTops_OP'} and set(s)<=set(slots)
  # Exact same-name texture lookup follows 01664b40, but runtime shader evaluation is not reproduced.
  st={n:stats(t) for n,t in s.items()}
  items.append(dict(item_id=r['item_id'],model=r['model'],furniture_form=r['furniture_form'],source_geometry_sha256=g['source_sha256'],material='mTops',material_slots=slots,exact_texture_names=sorted(s),textures=st,preview_sha256=r['sha256'],native_binding_evidence=['0152df00','01664b40'],native_shader_verified=False,runtime_verified=False))
  for p in r['placements']:
   t=tindex[p['npc'],p['ordinal']];assert not t['marker'] and t['item_id']==r['item_id'] and t['layer']==p['layer']
   wall=p['layer'] in (2,3,4,5);assert wall or p['layer']==0
   support=r['hanger'] if wall else r['torso'];sg=gidx[support]
   placements.append(dict(npc=p['npc'],ordinal=p['ordinal'],item_id=r['item_id'],model=r['model'],layer=p['layer'],free_param=p['free_param'],additional_param=p['additional_param'],furniture_form=r['furniture_form'],garment_bounds=g['bounds'],support_candidate=support,support_bounds=sg['bounds'],support_source_sha256=sg['source_sha256'],original_transform_record=t,attachment_matrix=None,actor_flags=None,preview_key_accepted=False,runtime_verified=False))
 assert len(placements)==46 and collections.Counter(p['layer'] for p in placements)=={0:6,2:20,3:8,4:7,5:5}
 # Keep both exact original photo-layout texture sources and actual dynamic binding targets.
 # A matching UI texture name alone does not prove that the resource is the game's photo texture.
 photos=[]
 for r in read(shared/'PhotoPosterDisplayCore.v1.json'):
  ts=[dict(source=t['source'],texture=stats(t)) for t in r['textures']]
  photos.append(dict(item_id=r['item_id'],model=r['model'],kind=r['kind'],variants=r['variants'],placements=r['placements'],texture_candidates=ts,native_texture_slot='mBody_Alb',frame_sources=r['frame_sources'],native_binding_evidence=['0152df00','039a9540'],runtime_source_verified=False,room_preview_accepted=False))
 assert len(photos)==9
 report=dict(garment_items=len(items),exact_slot_joins=len(items),texture_images_verified=4*len(items),placement_rows=len(placements),wall_candidates=sum(p['layer'] in (2,3,4,5) for p in placements),floor_candidates=sum(p['layer']==0 for p in placements),attachment_matrices_verified=0,photo_poster_targets=len(photos),photo_texture_candidate_count=sum(len(p['texture_candidates']) for p in photos),opacity_channels=dict(collections.Counter(x['textures']['mTops_OP']['mode'] for x in items)),room_preview_keys=0,runtime_verified=False)
 for n,o in [('ClothingMaterialBindingCore.v1.json',items),('ClothingDisplayPlacementCore.v1.json',placements),('PhotoTextureBindingEvidence.v1.json',photos),('NativeBindingEvidence.json',anchors),('report.json',report)]:save(out/n,o)
 db=sqlite3.connect(out/'DisplayBindingEvidence.v1.sqlite3')
 db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,item_id INTEGER,layer INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))')
 db.executemany('INSERT INTO placement VALUES(?,?,?,?,?)',[(p['npc'],p['ordinal'],p['item_id'],p['layer'],json.dumps(p,ensure_ascii=False)) for p in placements])
 for name,rs in [('clothing',items),('photo_poster',photos)]:
  db.execute(f'CREATE TABLE {name}(item_id INTEGER PRIMARY KEY,record_json TEXT NOT NULL)')
  db.executemany(f'INSERT INTO {name} VALUES(?,?)',[(r['item_id'],json.dumps(r,ensure_ascii=False)) for r in rs])
 db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report))
 print('OP_SUMMARY',json.dumps([dict(model=r['model'],mode=r['textures']['mTops_OP']['mode'],size=r['textures']['mTops_OP']['size'],channels={k:{x:y for x,y in v.items() if x!='histogram'} for k,v in r['textures']['mTops_OP']['channels'].items()}) for r in items]))
 print('PHOTO_SUMMARY',json.dumps([dict(model=r['model'],kind=r['kind'],sources=[(t['source'],t['texture']['name'],t['texture']['size']) for t in r['texture_candidates']]) for r in photos]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('furniture','shared','audit','trans','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.furniture,a.shared,a.audit,a.trans,a.out)
