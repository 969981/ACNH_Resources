#!/usr/bin/env python3
"""Offline integer texture-pattern schedule, with source evidence and no runtime claims."""
import argparse,bisect,hashlib,json,collections
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def main(anim,audit,out):
 out.mkdir(parents=True,exist_ok=True)
 src=anim/'ArcadeMaterialAnimationCore.v1.json'
 rows=read(src);assert len(rows)==4 and all(not r['errors'] and r['fmaa_count']==1 for r in rows)
 tex=read(audit/'texture_catalog.json')
 schedules=[]
 for r in rows:
  a,=r['animations'];assert a['name']=='OnKeep'
  m,=[m for m in a['materials'] if m['material']=='mMonitor'];p,=m['texture_patterns'];c=p['curve']
  assert p['slot']=='_a0' and c['curve_type']=='StepInt' and c['status']=='FRAME_AND_KEY_BYTES_DECODED'
  assert c['scale']==0 and len(c['keys'])==len(c['frames']) and c['frames'][0]==0
  offset=c['raw_offset_u32'];offset=offset if offset<2**31 else offset-2**32
  # Integer offset hypothesis: original raw signed key + signed offset.
  # All keys must index the original ordered texture list; never clamp or wrap invalid indices.
  frames=c['frames'];indices=[k[0]+offset for k in c['keys']]
  assert all(isinstance(k,int) and 0<=k<len(a['texture_names']) for k in indices)
  assert all(x<y for x,y in zip(frames,frames[1:]))
  names=a['texture_names'];bindings=[]
  for n in names:
   t,=[t for t in tex if t['source']==r['model'] and t['name']==n]
   b=(audit/'png'/t['file']).read_bytes();assert sha(b)==t['png_sha256']
   bindings.append(dict(name=n,pixel_sha256=t['pixel_sha256'],png_sha256=t['png_sha256']))
  keys=[dict(frame=f,raw_key=k[0],integer_offset=offset,index=i,texture=names[i]) for f,k,i in zip(frames,c['keys'],indices)]
  samples=[indices[bisect.bisect_right(frames,f)-1] for f in range(a['frames'])]
  assert len(samples)==a['frames'] and all(samples[int(f)]==i for f,i in zip(frames,indices) if f<a['frames'] and int(f)==f)
  intervals=[]
  for i,k in enumerate(keys):
   end=min(a['frames'],keys[i+1]['frame'] if i+1<len(keys) else a['frames'])
   if k['frame']<end:intervals.append(dict(start=k['frame'],end_exclusive=end,index=k['index'],texture=k['texture']))
  assert sum(x['end_exclusive']-x['start'] for x in intervals)==a['frames']
  schedules.append(dict(model=r['model'],animation=a['name'],duration_frames=a['frames'],material='mMonitor',sampler='_a0',curve_sha256=c['source_header_sha256'],source_fres_sha256=r['fres_sha256'],source_texture_bindings=bindings,keys=keys,intervals=intervals,frame_histogram=dict(collections.Counter(samples)),index_rule='signed_key_plus_signed_integer_offset_candidate',loop_flag=bool(a['flags']&4),native_step_evaluation_verified=False,runtime_frame_verified=False,room_preview_accepted=False))
 assert sum(len(x['keys']) for x in schedules)==99
 report=dict(models=len(schedules),keys=sum(len(x['keys']) for x in schedules),frames=sum(x['duration_frames'] for x in schedules),texture_candidates=sum(len(x['source_texture_bindings']) for x in schedules),out_of_range_indices=0,source_sha256=sha(src.read_bytes()),room_preview_keys=0,runtime_verified=False)
 save(out/'ArcadeTextureScheduleCore.v1.json',schedules);save(out/'report.json',report)
 print(json.dumps(report));print('SCHEDULES',json.dumps([dict(model=r['model'],frames=r['duration_frames'],keys=r['keys'],histogram=r['frame_histogram'],loop=r['loop_flag']) for r in schedules]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('anim','audit','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.anim,a.audit,a.out)
