#!/usr/bin/env python3
"""Inspect exact original parent relation vs candidate scene world AABB, no placement edits."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from room_r15j_builder import parse
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 glb=a.scene/'rooms/mus19-room-candidate.glb';raw=glb.read_bytes();assert sha(raw)=='c69d2248b463b771034480201afaf94354491d1322c736c00b7a3157aa26bd19'
 d,b=parse(raw);report=read(a.scene/'rooms/report.json')['rooms'][0];assert report['npc']=='mus19' and len(report['rows'])==11
 t={r['ordinal']:r for r in read(a.trans/'FurnitureTransformCore.v1-conditional.json') if r['npc']=='mus19'}
 p={r['ordinal']:r for r in read(a.rooms/'placements.json') if r['npc']=='mus19'}
 def matrix(n):
  if 'matrix' in n:return np.array(n['matrix']).reshape(4,4).T
  m=np.eye(4);m[:3,:3]=Rotation.from_quat(n.get('rotation',[0,0,0,1])).as_matrix()@np.diag(n.get('scale',[1,1,1]));m[:3,3]=n.get('translation',[0,0,0]);return m
 def vertices(i,m):
  n=d['nodes'][i];m=m@matrix(n)
  for child in n.get('children',[]):yield from vertices(child,m)
  if 'mesh' not in n:return
  for prim in d['meshes'][n['mesh']]['primitives']:
   ac=d['accessors'][prim['attributes']['POSITION']];v=d['bufferViews'][ac['bufferView']];assert ac['type']=='VEC3' and ac['componentType']==5126
   xyz=np.ndarray((ac['count'],3),dtype='<f4',buffer=b,offset=v.get('byteOffset',0)+ac.get('byteOffset',0),strides=(v.get('byteStride',12),4)).copy();yield xyz@m[:3,:3].T+m[:3,3]
 records=[]
 for o in (5,6):
  q=t[o];original=p[o];assert q['item_id']==original['item_id']
  expected=f'{o:02d}-{q["model"]}';ids=[i for i in d['scenes'][0]['nodes'] if d['nodes'][i]['name']==expected];assert len(ids)==1
  v=np.concatenate(list(vertices(ids[0],np.eye(4))));assert np.isfinite(v).all()
  scene=next(r for r in report['rows'] if r['ordinal']==o)
  records.append(dict(ordinal=o,original=original,transform=q,scene=scene,bounds=[v.min(0).tolist(),v.max(0).tolist()]))
 assert records[0]['transform']['model']=='FtrSFCulture' and records[1]['transform']['model']=='FtrManekineko'
 lo0,hi0=np.array(records[0]['bounds']);lo1,hi1=np.array(records[1]['bounds'])
 overlap=np.maximum(0,np.minimum(hi0,hi1)-np.maximum(lo0,lo1));result=dict(npc='mus19',parent_relation_matches=records[1]['transform']['parent_ordinal']==5,parent_ordinal=records[1]['transform']['parent_ordinal'],parent_support_offset=records[1]['transform']['parent_support_offset'],aabb_intersection_extent=overlap.tolist(),aabb_child_volume_fraction=float(np.prod(overlap)/np.prod(hi1-lo1)),parent_top_minus_child_bottom=float(hi0[1]-lo1[1]),records=records,geometry_modified=False,runtime_verified=False)
 (a.out/'SupportOcclusionCore.v1.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print('SUPPORT',json.dumps({k:v for k,v in result.items() if k!='records'}));print('OBJECTS',json.dumps([dict(ordinal=r['ordinal'],model=r['transform']['model'],bounds=r['bounds'],scene=r['scene'],transform=r['transform']) for r in records]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('scene','rooms','trans','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
