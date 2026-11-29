#!/usr/bin/env python3
"""Audit native FVTX streams against actual GLB rest geometry, without editing source."""
import argparse,collections,hashlib,json,struct,zipfile
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from acnh303_house_skeleton_audit import inspect
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import blob,sha
from acnh303_round20_fres_arrays import u16,u32,u64,string_at,bounded
def native_attrs(b,shape):
 p=u64(b,shape['offset']+0x10);assert b[p:p+4]==b'FVTX'
 bi=u64(b,0xb0);pool=u64(b,bi+8);count=u32(b,p+0x50);n=b[p+0x4c];nb=b[p+0x4d]
 assert 0<count<2000000 and 0<n<64 and 0<nb<=8
 a=u64(b,p+8);sizes=u64(b,p+0x30);strides=u64(b,p+0x38)
 pos=pool+u32(b,p+0x48);buf=[]
 for i in range(nb):
  pos=(pos+7)&~7;size=u32(b,sizes+16*i);stride=u32(b,strides+16*i)
  assert bounded(b,pos,size) and stride>0 and size>=stride*count
  buf.append((pos,size,stride));pos+=size
 rows={};arrays={}
 for i in range(n):
  q=a+16*i;name=string_at(b,u64(b,q));fmt=int.from_bytes(b[q+8:q+10],'big');off=u16(b,q+12);idx=u16(b,q+14);base,size,stride=buf[idx]
  rows[name]={'format':hex(fmt),'buffer':idx,'offset':off,'stride':stride}
  formats={0x0518:('<f4',3),0x0515:('<f2',4),0x0302:('u1',1),0x0009:('u1',1),0x030b:('u1',4),0x000b:('u1',4),0x000a:('u1',2),0x010b:('u1',4),0x0309:('u1',2),0x0109:('u1',2)}
  if name in ('_p0','_i0','_w0') and fmt in formats:
   dt,k=formats[fmt];dt=np.dtype(dt)
   assert off+dt.itemsize*k<=stride
   arrays[name]=np.ndarray((count,k),dtype=dt,buffer=b,offset=base+off,strides=(stride,dt.itemsize)).copy()
   if name!='_p0':
    rows[name]['unique_vectors']=np.unique(arrays[name],axis=0).tolist()
 return rows,arrays
def glb(raw):
 n=struct.unpack_from('<I',raw,12)[0];return json.loads(raw[20:20+n]),raw[28+n:]
def acc(d,b,i):
 a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];dt=np.dtype({5126:'<f4',5121:'u1',5123:'<u2',5125:'<u4'}[a['componentType']]);k={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
 return np.ndarray((a['count'],k),dtype=dt,buffer=b,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',dt.itemsize*k),dt.itemsize))
def run(root,plan,media,out):
 rows=[]
 with zipfile.ZipFile(media) as z:
  geo={r['name']:r for r in json.loads(z.read('report.json'))['rows']}
  for src in json.loads(plan.read_text()):
   if not src['name'].startswith('HouseDoor'):continue
   raw=(root/src['path']).read_bytes();assert blob(raw)==src['blob']
   gr=geo[src['name']];assert gr['source_sha256']==sha(raw)
   gl=[y for l in gr['leaves'] for y in l['outputs'] if y['path'].endswith('.glb')];assert len(gl)==1
   rawgl=z.read(gl[0]['path']);assert sha(rawgl)==gl[0]['sha256']
   d,buf=glb(rawgl);rec={**src,'shapes':[],'errors':[]};rows.append(rec)
   for leaf in find_leaf(raw,src['path']):
    if leaf['format']!='bfres':continue
    b=leaf['data'];m=inspect(b,leaf['source_member'])
    for s in m['shapes']:
     item={'name':s['name'],'vertex_skin_count':s['vertex_skin_count'],'skin_bone_indices':s['skin_bone_indices']};rec['shapes'].append(item)
     try:
      attrs,arrays=native_attrs(b,s);item['attributes']=attrs
      pos=arrays['_p0'][:,:3].astype(float);assert np.isfinite(pos).all()
      tree=cKDTree(pos);meshes=[x for x in d['meshes'] if x.get('name')==s['name'] or x.get('name','').startswith(s['name']+'_sub')]
      assert meshes
      item['comparisons']=[]
      for mesh in meshes:
       for q in mesh['primitives']:
        a=q['attributes'];xyz=acc(d,buf,a['POSITION']).astype(float);cmp={'vertices':len(xyz),'raw_nearest_max':float(tree.query(xyz)[0].max())}
        if 'JOINTS_0' in a and 'WEIGHTS_0' in a:
         j=acc(d,buf,a['JOINTS_0']);w=acc(d,buf,a['WEIGHTS_0']);cmp['joint_vectors']=np.unique(j,axis=0).tolist();cmp['weight_vectors_count']=len(np.unique(w,axis=0))
         if np.all(w[:,0]==1) and np.all(w[:,1:]==0) and len(d.get('skins',[]))==1:
          ib=acc(d,buf,d['skins'][0]['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
          local=np.einsum('nij,nj->ni',ib[j[:,0]],np.column_stack((xyz,np.ones(len(xyz)))))[:,:3]
          cmp['inverse_bind_nearest_max']=float(tree.query(local)[0].max())
        item['comparisons'].append(cmp)
     except Exception as e:item['error']=type(e).__name__+': '+str(e)
   print(src['name'],json.dumps(rec['shapes']),flush=True)
 out.mkdir(parents=True,exist_ok=True);(out/'report.json').write_text(json.dumps({'rows':rows},indent=2)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--media',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.plan,a.media,a.out)
