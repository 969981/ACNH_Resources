#!/usr/bin/env python3
"""Audit original rigid shape-to-bone references for three house samples."""
import argparse,collections,json,math,sqlite3,struct
from pathlib import Path
from acnh303_round24_real_skeleton import read_model_leaf
from acnh303_round20_fres_arrays import u16,u32,u64,bounded,string_at
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import blob,sha
from acnh303_park_uber_option_audit import dictionary
def inspect(b,member):
 m=read_model_leaf(b,member)
 assert (u32(b,8)>>16)==9
 f=m['fmdl_file_offset'];shape=u64(b,f+0x28);names=dictionary(b,u64(b,f+0x30))
 assert len(names)==u16(b,f+0x6a),(len(names),u16(b,f+0x6a))
 shapes=[]
 for i,name in enumerate(names):
  p=shape+i*0x60
  assert bounded(b,p,0x60) and b[p:p+4]==b'FSHP'
  assert name==string_at(b,u64(b,p+8))
  idx,mat,bone,vb,n=struct.unpack_from('<5H',b,p+0x50)
  assert idx==i and bone<len(m['bones'])
  skin=b[p+0x5a];lod=b[p+0x5b]
  sp=u64(b,p+0x20)
  assert not n or bounded(b,sp,n*2)
  indices=[u16(b,sp+2*j) for j in range(n)]
  assert all(x<len(m['bones']) for x in indices)
  shapes.append({'name':name,'offset':p,'material_index':mat,'bone_index':bone,'bone_name':m['bones'][bone]['name'],'vertex_buffer_index':vb,'vertex_skin_count':skin,'skin_bone_indices':indices,'lod_count':lod})
 return {'skeleton':m,'shapes':shapes}
def run(root,dbpath,out):
 assert sha(dbpath.read_bytes())=='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
 with sqlite3.connect(dbpath) as db:
  names=db.execute("SELECT DISTINCT h.resource_candidate,a.path,a.git_blob_sha FROM villager_exterior_part p JOIN house_model_reference h USING(role,unique_id) JOIN house_model_asset_candidate a ON a.resource_candidate=h.resource_candidate JOIN villager_v2_profile v USING(villager_id) WHERE v.label IN ('cat23','squ17','ant00') ORDER BY 1").fetchall()
 assert len(names)>=9
 rows=[]
 for name,path,expected in names:
  raw=(root/path).read_bytes();assert blob(raw)==expected
  row={'name':name,'path':path,'blob':expected,'source_sha256':sha(raw),'models':[],'errors':[]};rows.append(row)
  for leaf in find_leaf(raw,path):
   if leaf['format']!='bfres':continue
   try:row['models'].append(inspect(leaf['data'],leaf['source_member']))
   except Exception as e:row['errors'].append(type(e).__name__+': '+str(e))
  for m in row['models']:
   print(name,'bones',json.dumps([{k:v for k,v in b.items() if k!='raw_header_sha256'} for b in m['skeleton']['bones']]),'shapes',json.dumps(m['shapes']),flush=True)
  if row['errors']:print(name,'errors',row['errors'],flush=True)
 models=[m for r in rows for m in r['models']]
 summary={'sources':len(rows),'parsed_sources':sum(bool(r['models']) for r in rows),'models':len(models),'bones':sum(m['skeleton']['bone_count'] for m in models),'shapes':sum(len(m['shapes']) for m in models),'skin_counts':dict(collections.Counter(s['vertex_skin_count'] for m in models for s in m['shapes'])),'runtime_attachment_verified':False,'rows':rows}
 out.mkdir(parents=True,exist_ok=True)
 (out/'skeleton_report.json').write_text(json.dumps(summary,indent=2)+'\n')
 print('SUMMARY',json.dumps({k:v for k,v in summary.items() if k!='rows'}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--db',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.db,a.out)
