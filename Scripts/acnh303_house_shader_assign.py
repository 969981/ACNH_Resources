#!/usr/bin/env python3
"""Read v9 FMAT dictionaries and sampler records, without inferring shader channel semantics."""
import argparse,collections,json,math,struct
from pathlib import Path
from acnh303_villager_house_media import blob,sha
from acnh303_media_l3 import find_leaf
from acnh303_round47_cedar_fmat import parse_fres,bounds,u64,u32,u16

def string(b,p):
 if not p:return None
 n=u16(b,p);bounds(b,p+2,n+1,'string')
 assert b[p+2+n]==0
 return b[p+2:p+2+n].decode('utf8')
def keys(b,p,n):
 if not n:return []
 bounds(b,p,8+(n+1)*16,'dictionary')
 assert u32(b,p)==0 and u32(b,p+4)==n
 names=[string(b,u64(b,p+8+16*(i+1)+8)) for i in range(n)]
 assert all(names) and len(set(names))==n
 return names
def pointers(b,p,n):
 if not n:return []
 bounds(b,p,8*n,'pointer array')
 return [u64(b,p+i*8) for i in range(n)]
def mapping(b,p,d,n):
 return dict(zip(keys(b,d,n),[string(b,x) for x in pointers(b,p,n)]))
def fmat(b,p):
 bounds(b,p,0xa8,'FMAT')
 n=b[p+0x9c];ns=b[p+0x9d]
 tex=[string(b,x) for x in pointers(b,u64(b,p+0x30),n)]
 sam=keys(b,u64(b,p+0x48),ns);ptr=u64(b,p+0x40)
 if ns:bounds(b,ptr,32*ns,'sampler')
 entries=[]
 for i,name in enumerate(sam):
  q=ptr+32*i;wr=struct.unpack_from('<6BH3f',b,q)
  assert all(math.isfinite(x) for x in wr[7:])
  entries.append(dict(name=name,wrap_u=wr[0],wrap_v=wr[1],wrap_w=wr[2],compare=wr[3],border=wr[4],anisotropy=wr[5],filter_flags=wr[6],min_lod=wr[7],max_lod=wr[8],lod_bias=wr[9]))
 a=u64(b,p+0x20);assign=None
 if a:
  bounds(b,a,0x48,'ShaderAssign')
  assign={'archive':string(b,u64(b,a)),'model':string(b,u64(b,a+8)),'revision':u32(b,a+0x40),'attributes':mapping(b,u64(b,a+0x10),u64(b,a+0x18),b[a+0x44]),'samplers':mapping(b,u64(b,a+0x20),u64(b,a+0x28),b[a+0x45]),'options':mapping(b,u64(b,a+0x30),u64(b,a+0x38),u16(b,a+0x46))}
 return {'textures':tex,'samplers':entries,'slot_array_88_raw':pointers(b,u64(b,p+0x88),n) if u64(b,p+0x88) else None,'slot_array_90_raw':pointers(b,u64(b,p+0x90),ns) if u64(b,p+0x90) else None,'shader_assign':assign,'same_index_pairs_candidate':[{'sampler':s,'texture':t} for s,t in zip(sam,tex)] if n==ns else [],'runtime_binding_verified':False}
def run(root,plan,out):
 rows=[]
 for r in json.loads(plan.read_text()):
  raw=(root/r['path']).read_bytes();assert blob(raw)==r['blob']
  rec={**r,'source_sha256':sha(raw),'materials':[],'errors':[]};rows.append(rec)
  for l in find_leaf(raw,r['path']):
   b=l['data']
   if b[:4]!=b'FRES':continue
   try:
    data=parse_fres(b);assert data['status']=='STRUCTURAL_FMDL_FMAT_SHADERPARAM_READ'
    for m in data['materials']:
     item={'name':m['name'],'model':m['model_name'],'offset':m['header_offset']};rec['materials'].append(item)
     try:item.update(fmat(b,m['header_offset']))
     except Exception as e:item['error']=type(e).__name__+': '+str(e)
   except Exception as e:rec['errors'].append(str(e))
 out.mkdir(parents=True,exist_ok=True)
 (out/'report.json').write_text(json.dumps({'rows':rows,'runtime_binding_verified':False,'mix_channel_verified':False},indent=2)+'\n')
 print('sources',len(rows),'materials',sum(len(r['materials']) for r in rows),'errors',sum(len(r['errors'])+sum('error' in m for m in r['materials']) for r in rows))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.plan,a.out)
