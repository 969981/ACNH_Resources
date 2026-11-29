#!/usr/bin/env python3
"""Extract exact house FSKA records, base poses, full curve keys and native bone identity."""
import argparse,collections,json,math,struct,traceback
from pathlib import Path
from acnh303_round20_fres_arrays import u16,u32,u64,bounded,decode_dictionary
from acnh303_round21_anim_curves import parse_anim,ANIM_STRIDE
from acnh303_round22_full_curves import read_curve_full,validate_cubic
from acnh303_house_skeleton_audit import inspect
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import blob,sha
TARGET={4:'scale.x',8:'scale.y',12:'scale.z',16:'translation.x',20:'translation.y',24:'translation.z',32:'rotation.x',36:'rotation.y',40:'rotation.z',44:'rotation.w'}
def extract(b,member):
 n=u16(b,0xe2);a=u64(b,0x58);dic=u64(b,0x60)
 assert n==2 and bounded(b,a,n*ANIM_STRIDE),(n,a)
 d=decode_dictionary(b,dic,n);assert d['status']=='count_and_name_keys_confirmed'
 assert set(d['all_key_pointer_offsets'])=={u64(b,a+i*ANIM_STRIDE+8) for i in range(n)}
 sk=inspect(b,member)['skeleton'];bones={x['name']:x['index'] for x in sk['bones']}
 clips=[]
 for i in range(n):
  p=a+i*ANIM_STRIDE;clip=parse_anim(b,p,i,4096,100000)
  assert not clip['issues'] and clip['observed_curve_headers']==clip['declared_curve_count']
  clip['flags_raw']=u32(b,p+4);clip['rotation_mode']='EulerXYZ' if clip['flags_raw']&0x1000 else 'Quaternion'
  clip['bind_skeleton_pointer']=u64(b,p+0x18)
  for bone in clip['bones']:
   assert bone['name'];bone['matched_model_bone_index']=bones.get(bone['name'])
   bone['binding_status']='exact_name' if bone['name'] in bones else 'absent_in_component_skeleton'
   base={};ptr=bone['base_pose_pointer']
   for flag,key,count in ((8,'scale',3),(16,'rotation',4),(32,'translation',3)):
    if bone['flags_raw']&flag:
     assert ptr and bounded(b,ptr,count*4)
     v=struct.unpack_from('<'+'f'*count,b,ptr);assert all(math.isfinite(x) for x in v)
     base[key]=v;ptr+=count*4
   bone['base_pose']=base
   seen=set()
   for c in bone['curves']:
    k=c['target_offset_bytes'];assert k in TARGET and k not in seen;seen.add(k)
    c['target']=TARGET[k];f,keys=read_curve_full(b,c)
    assert all(math.isfinite(v) for row in keys for v in row)
    c['frames']=f;c['keys']=keys
    if c['mode']=='cubic':
     proof=validate_cubic(b,c);assert not proof['mismatch_count']
     c['static_cubic_segments']=proof['segments'];c['scaled_endpoint_residue']=proof['max_abs_endpoint_residue']*abs(c['scale'])
   if clip['bind_index_ptr']:
    bi=u16(b,clip['bind_index_ptr']+bone['index']*2);bone['bind_index_raw']=bi
    bone['bind_index_matches_name']=bi==bones.get(bone['name'])
  clips.append(clip)
 return clips
def run(root,plan,out):
 rows=[]
 for src in json.loads(plan.read_text()):
  if not src['name'].startswith('HouseWall'):continue
  raw=(root/src['path']).read_bytes();assert blob(raw)==src['blob']
  r={**src,'source_sha256':sha(raw),'clips':[],'errors':[]};rows.append(r)
  for l in find_leaf(raw,src['path']):
   if l['format']!='bfres':continue
   try:
    r['fres_sha256']=sha(l['data']);r['clips'].extend(extract(l['data'],l['source_member']))
   except Exception as e:r['errors'].append(traceback.format_exc())
  print(src['name'],[(c['name'],c['frame_count'],c['rotation_mode'],c['declared_curve_count']) for c in r['clips']],'unmatched',[(c['name'],b['name'],len(b['curves'])) for c in r['clips'] for b in c['bones'] if b['matched_model_bone_index'] is None],r['errors'],flush=True)
 out.mkdir(parents=True,exist_ok=True);(out/'report.json').write_text(json.dumps({'rows':rows},indent=2)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.plan,a.out)
