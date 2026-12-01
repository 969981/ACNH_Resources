#!/usr/bin/env python3
"""Original FMAA texture pattern records and per-frame arcade geometry previews.
Pattern curves and standalone previews do not establish game-state frame choice."""
import argparse,hashlib,json,struct,io
from pathlib import Path
import numpy as np,trimesh
from PIL import Image
from acnh303_round45_fmaa_curves import checked,u16,u32,u64,parse_curve,strnw
from room_r15i_color_glb import uv_records,build
from acnh303_round24_real_skeleton import read_model_leaf
from room_r14j_skin_recovery import decode
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def name(b,p):
 r=strnw(b,p);assert r['status']=='BOUNDED_SOURCE_STRING',r;return r['name']
def parse_anim(b,p):
 assert checked(b,p,0x70,'FMAA')[:4]==b'FMAA'
 frame=u32(b,p+0x58);n=u16(b,p+0x62);tn=u16(b,p+0x6c);assert n<=256 and tn<=1024
 tp=u64(b,p+0x38);mp=u64(b,p+0x28)
 checked(b,tp,tn*8,'texture name array');checked(b,mp,n*0x40,'material anim data')
 names=[name(b,u64(b,tp+i*8)) for i in range(tn)]
 rows=[]
 for i in range(n):
  q=mp+i*0x40;mat=name(b,u64(b,q));pat=u16(b,q+0x34);nc=u16(b,q+0x38);cc=u16(b,q+0x36);assert pat<=256 and nc<=256 and cc<=256
  po=u64(b,q+0x10);co=u64(b,q+0x18);const=u64(b,q+0x20)
  checked(b,po,pat*0x10,'PatternAnimInfo');checked(b,co,nc*0x30,'AnimCurve');checked(b,const,cc*8,'AnimConstant')
  patterns=[]
  for j in range(pat):
   a=po+j*0x10;slot=name(b,u64(b,a));ci=struct.unpack_from('<h',b,a+8)[0];bc=u16(b,a+10);sub=struct.unpack_from('<b',b,a+12)[0]
   rec=dict(slot=slot,curve_index=ci,begin_constant=bc,sub_bind_index=sub,raw_sha256=sha(b[a:a+0x10]),source_offset=a)
   if ci!=-1:
    assert 0<=ci<nc
    curve=parse_curve(b,co+ci*0x30,frame);rec['curve']=curve
    if curve['status']=='FRAME_AND_KEY_BYTES_DECODED' and curve['curve_type']=='StepInt' and curve['scale']==1 and curve['raw_offset_u32']==0:
     keys=[k[0] for k in curve['keys']]
     if all(isinstance(k,int) and 0<=k<tn for k in keys):rec['texture_keys']=[dict(frame=f,index=k,texture=names[k]) for f,k in zip(curve['frames'],keys)]
   if bc!=0xffff:
    assert bc<cc
    rec['constant_raw_u32']=[u32(b,const+bc*8),u32(b,const+bc*8+4)]
   patterns.append(rec)
  rows.append(dict(material=mat,texture_patterns=patterns,curve_count=nc,constant_count=cc))
 return dict(name=name(b,u64(b,p+8)),flags=u16(b,p+4),frames=frame,texture_names=names,materials=rows,source_sha256=sha(b[p:p+0x70]))
def main(inputs,out):
 out.mkdir(parents=True,exist_ok=True);dest=out/'frames';dest.mkdir(exist_ok=True)
 raw=inputs/'raw';audit=inputs/'arcade';ev=read(raw/'batch01_evidence.json');tex=read(audit/'texture_catalog.json');fm=read(audit/'material_refs.json')
 reports=[];previews=[]
 for e in ev:
  if not e['stem'].startswith(('FtrArcadegame','FtrLegoArcadegame')):continue
  for leaf in e['leaves']:
   if leaf['format']!='bfres':continue
   n=e['stem'];b=(raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256']
   p=u64(b,0x68);count=u16(b,0xe4);assert count<=256
   rec=dict(model=n,fres_sha256=leaf['sha256'],fmaa_count=count,animations=[],errors=[],runtime_verified=False);reports.append(rec)
   for i in range(count):
    try:rec['animations'].append(parse_anim(b,p+i*0x70))
    except (ValueError,AssertionError,KeyError,IndexError,struct.error) as exc:rec['errors'].append(dict(index=i,error=repr(exc)))
   if n!='FtrArcadegameMahjong':continue
   scene,rs,res=decode(b,read_model_leaf(b,n));uv=uv_records(b);neutral=scene.export(file_type='glb')
   for i in range(4):
    candidates=[]
    for m in fm:
     if m['source']!=n:continue
     for slot in m['texture_refs']:
      if not slot.endswith('_Alb'):continue
      selected_name=slot+'.'+str(i) if slot=='mMonitor_Alb' else slot
      hits=[t for t in tex if t['source']==n and t['name']==selected_name];assert len(hits)==1
      t=hits[0];png=(audit/'png'/t['file']).read_bytes();assert sha(png)==t['png_sha256'] and sha(Image.open(io.BytesIO(png)).tobytes())==t['pixel_sha256']
      candidates.append(dict(material=m['material'],texture=slot,selected=t))
    data,bindings=build(neutral,uv,candidates,audit/'png');f=dest/f'{n}-monitor-{i}.glb';f.write_bytes(data)
    a=trimesh.load(f,force='scene',process=False);assert np.allclose(scene.bounds,a.bounds,atol=1e-6,rtol=0) and sum(len(g.faces) for g in a.geometry.values())==sum(x['triangles'] for x in rs)
    previews.append(dict(model=n,texture_candidate='mMonitor_Alb.'+str(i),file=f.name,sha256=sha(data),bindings=candidates,shape_count=len(bindings),runtime_frame_verified=False,room_preview_accepted=False))
 assert len(reports)==4 and len(previews)==4
 report=dict(models=len(reports),fmaa_headers=sum(r['fmaa_count'] for r in reports),parsed_animations=sum(len(r['animations']) for r in reports),errors=[dict(model=r['model'],error=r['errors']) for r in reports if r['errors']],pattern_tracks=sum(len(m['texture_patterns']) for r in reports for a in r['animations'] for m in a['materials']),standalone_monitor_previews=len(previews),room_preview_keys=0,runtime_verified=False)
 save(out/'ArcadeMaterialAnimationCore.v1.json',reports);save(out/'monitor_previews.json',previews);save(out/'report.json',report);print(json.dumps(report));print('ANIMATIONS',json.dumps(reports,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.inputs,a.out)
