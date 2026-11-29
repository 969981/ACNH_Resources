#!/usr/bin/env python3
"""Full pinned house FSKL / FSHP inventory, preserving actual attachment data."""
import argparse,collections,json
from pathlib import Path
from acnh303_house_skeleton_audit import inspect
from acnh303_media_l3 import find_leaf
from acnh303_villager_house_media import blob,sha
def run(root,plan,out):
 rows=[]
 for src in json.loads(plan.read_text()):
  b=(root/src['path']).read_bytes();assert blob(b)==src['blob']
  row={**src,'source_sha256':sha(b),'models':[],'errors':[]};rows.append(row)
  for leaf in find_leaf(b,src['path']):
   if leaf['format']!='bfres':continue
   try:row['models'].append(inspect(leaf['data'],leaf['source_member']))
   except Exception as e:row['errors'].append(type(e).__name__+': '+str(e))
 out.mkdir(parents=True,exist_ok=True)
 (out/'report.json').write_text(json.dumps({'rows':rows,'runtime_attachment_verified':False},indent=2)+'\n')
 print('sources',len(rows),'parsed',sum(bool(r['models']) for r in rows),'errors',sum(len(r['errors']) for r in rows))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.root,a.plan,a.out)
