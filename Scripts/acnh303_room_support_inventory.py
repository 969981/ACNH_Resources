#!/usr/bin/env python3
"""R14: original support furniture model/container inventory, no assumed locator semantics."""
import argparse,collections,json,hashlib,subprocess,zipfile,re
from pathlib import Path
from acnh303_media_l3 import find_leaf
from acnh303_round24_real_skeleton import read_model_leaf
from acnh303_villager_house_media import sha,blob
from acnh303_round20_fres_arrays import u16,u64
PIN='3ef1a7ac373023e79b5912ea81692abba1cbe081bc712243bc5fdeca7d59c1dc'
PREFIX='e10617820db06889e1638499478da0de_NCA/1/'
def select(root,archive,out):
 assert sha(archive.read_bytes())==PIN
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  parents=collections.Counter(x['modes']['corner'][0]['model_name'] for x in json.loads(z.read('support_candidates.json')))
 assert len(parents)==110 and sum(parents.values())==852
 matches=collections.defaultdict(list); related=collections.defaultdict(list)
 for line in subprocess.check_output(['git','ls-tree','-r','HEAD','--',PREFIX],cwd=root,text=True).splitlines():
  meta,path=line.split('\t',1);_,kind,b=meta.split()
  if kind!='blob':continue
  name=Path(path).name.split('.')[0]
  if name not in parents:continue
  r={'name':name,'path':path,'blob':b}
  if path.startswith(PREFIX+'Model/'):matches[name].append(r)
  else:related[name].append(r)
 plan=[]
 for n,c in sorted(parents.items()):
  assert len(matches[n])==1,(n,matches[n])
  plan.append({**matches[n][0],'children':c,'other_exact_stem_paths':related[n]})
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(plan,indent=2))
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in plan))
 print('PLAN',len(plan),'other exact stem paths',sum(len(r['other_exact_stem_paths']) for r in plan))
def run(root,plan,out):
 rows=[];errors=[]
 for r in json.loads(plan.read_text()):
  raw=(root/r['path']).read_bytes();assert blob(raw)==r['blob']
  row={**r,'source_sha256':sha(raw),'leaves':[]};rows.append(row)
  for l in find_leaf(raw,r['path']):
   b=l.pop('data');v={**l,'sha256':sha(b),'bytes':len(b),'magic':b[:8].hex()};row['leaves'].append(v)
   if l['format']!='bfres':continue
   try:
    v['model_count']=u16(b,0xe0)
    v['first_model_skeleton']=read_model_leaf(b,l['source_member'])
   except Exception as e:
    v['skeleton_error']=type(e).__name__+': '+str(e);errors.append([r['name'],v['skeleton_error']])
  print('SOURCE',r['name'],[(l['format'],[(b['name'],b['position']) for b in l.get('first_model_skeleton',{}).get('bones',[])],l.get('skeleton_error')) for l in row['leaves']],flush=True)
 leaves=[l for r in rows for l in r['leaves']]
 bones=[b for l in leaves for b in l.get('first_model_skeleton',{}).get('bones',[])]
 names=collections.Counter(b['name'] for b in bones)
 hits=[{'model':r['name'],'member':l['source_member'],'bone':b} for r in rows for l in r['leaves'] for b in l.get('first_model_skeleton',{}).get('bones',[]) if re.search(r'put|place|onboard|top|support|locator|joint|loc_|surface|sit|hold|attach',b['name'],re.I)]
 summary={'sources':len(rows),'children':sum(r['children'] for r in rows),'leaf_formats':dict(collections.Counter(l['format'] for l in leaves)),'first_models_parsed':sum('first_model_skeleton' in l for l in leaves),'bone_records':len(bones),'bone_names':dict(names),'name_hint_count':len(hits),'errors':errors,'other_exact_stem_paths':sum(len(r['other_exact_stem_paths']) for r in rows),'native_support_height_verified':False}
 out.mkdir(parents=True,exist_ok=True)
 for n,v in [('summary.json',summary),('support_model_inventory.json',rows),('bone_name_candidates.json',hits)]:(out/n).write_text(json.dumps(v,indent=2)+'\n')
 print('SUMMARY',json.dumps(summary))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('cmd',choices=['select','run']);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--archive',type=Path);p.add_argument('--plan',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 if a.cmd=='select':select(a.root,a.archive,a.out)
 else:run(a.root,a.plan,a.out)
