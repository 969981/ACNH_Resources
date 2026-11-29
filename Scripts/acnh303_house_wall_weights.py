#!/usr/bin/env python3
"""Audit native smooth curtain influences, compare both index interpretations.
Output correction candidates only when all exported positions identify unique native influences."""
import argparse,collections,json,zipfile
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from acnh303_house_door_fvtx import native_attrs,glb,acc
from acnh303_house_skeleton_audit import inspect
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import blob,sha
def run(root,plan,media,out):
 rows=[];patches={}
 with zipfile.ZipFile(media) as z:
  geo={r['name']:r for r in json.loads(z.read('report.json'))['rows']}
  for src in json.loads(plan.read_text()):
   if not src['name'].startswith('HouseWall'):continue
   raw=(root/src['path']).read_bytes();assert blob(raw)==src['blob']
   gr=geo[src['name']];assert gr['source_sha256']==sha(raw)
   gl=[y for l in gr['leaves'] for y in l['outputs'] if y['path'].endswith('.glb')];assert len(gl)==1
   rawgl=z.read(gl[0]['path']);assert sha(rawgl)==gl[0]['sha256'];d,buf=glb(rawgl)
   rec={**src,'shapes':[]};rows.append(rec);assert len(d['skins'])==1
   for leaf in find_leaf(raw,src['path']):
    if leaf['format']!='bfres':continue
    b=leaf['data'];m=inspect(b,leaf['source_member']);sk=m['skeleton'];mtx=sk['matrix_to_bone_indices']
    boneids={x['name']:x['index'] for x in sk['bones']}
    js=[boneids[d['nodes'][i]['name']] for i in d['skins'][0]['joints']]
    for s in m['shapes']:
     if s['vertex_skin_count']<2:continue
     item={'name':s['name'],'skin_bone_indices':s['skin_bone_indices'],'matrix_to_bone':mtx};rec['shapes'].append(item)
     try:
      attrs,a=native_attrs(b,s);item['attributes']=attrs
      p=a['_p0'][:,:3].astype(float);idx=a['_i0'];w=a['_w0'];assert idx.shape==w.shape and attrs['_w0']['format'] in ('0x10b','0x109')
      signatures=[];local_ok=matrix_ok=True
      for ix,ww in zip(idx,w):
       pairs=[(int(i),int(v)) for i,v in zip(ix,ww) if v>0];assert pairs
       local_ok &= all(i<len(s['skin_bone_indices']) for i,v in pairs)
       matrix_ok &= all(i<len(mtx) and mtx[i] in s['skin_bone_indices'] for i,v in pairs)
       if all(i<len(mtx) for i,v in pairs):
        c=collections.Counter()
        for i,v in pairs:c[mtx[i]]+=v
        signatures.append(tuple(sorted(c.items())))
       else:signatures.append(None)
      item['local_indices_in_range']=bool(local_ok);item['matrix_indices_in_declared_bones']=bool(matrix_ok)
      assert matrix_ok
      tree=cKDTree(p);meshes=[x for x in d['meshes'] if x.get('name')==s['name']];assert len(meshes)==1
      result=[]
      for q in meshes[0]['primitives']:
       a0=q['attributes'];xyz=acc(d,buf,a0['POSITION']).astype(float);oldj=acc(d,buf,a0['JOINTS_0']);oldw=acc(d,buf,a0['WEIGHTS_0'])
       dist,near=tree.query(xyz);assert dist.max()<1e-4
       choices=tree.query_ball_point(xyz,r=1e-5)
       mapped=[];amb=0;missing=0;mismatch=0
       for k,c in enumerate(choices):
        if not c:missing+=1;continue
        sig={signatures[i] for i in c}
        if len(sig)!=1 or None in sig:amb+=1;continue
        sig=next(iter(sig));total=sum(v for i,v in sig);expected={i:v/total for i,v in sig}
        actual=collections.Counter()
        for i,v in zip(oldj[k],oldw[k]):
         if v>0:actual[js[int(i)]]+=float(v)
        if set(actual)!=set(expected) or max((abs(actual[i]-v) for i,v in expected.items()),default=0)>1e-5:mismatch+=1
        jj=[js.index(i) for i,v in sig];ww=[v/total for i,v in sig]
        mapped.append((k,jj+[0]*(4-len(jj)),ww+[0.]*(4-len(ww))))
       item.update(vertices=len(xyz),nearest_max=float(dist.max()),ambiguous=amb,missing=missing,mismatches=mismatch)
       if not amb and not missing:
        key=src['name']+'__'+s['name'];assert key not in patches
        patches[key]={'model':src['name'],'shape':s['name'],'position_sha256':sha(acc(d,buf,a0['POSITION']).tobytes()),'joint_names':[d['nodes'][i]['name'] for i in d['skins'][0]['joints']],'joints':[x[1] for x in mapped],'weights':[x[2] for x in mapped]}
        item['patch_candidate']=key
     except Exception as e:item['error']=type(e).__name__+': '+str(e)
   print(src['name'],json.dumps(rec['shapes']),flush=True)
 out.mkdir(parents=True,exist_ok=True)
 (out/'report.json').write_text(json.dumps({'rows':rows},indent=2)+'\n')
 (out/'patches.json').write_text(json.dumps(patches,separators=(',',':'))+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--media',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.plan,a.media,a.out)
