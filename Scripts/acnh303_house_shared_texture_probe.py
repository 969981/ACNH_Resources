#!/usr/bin/env python3
"""Search original model names for shared house textures, never bind by name alone."""
import argparse,collections,hashlib,json,re,sqlite3,subprocess
from pathlib import Path
import acnh_formats as af
from probe_acnh_babybed_textures import nested_files,valid_bntx_slices,parse_bntx
PREFIX='e10617820db06889e1638499478da0de_NCA/1/Model/'
TARGETS={'mWindowGlass_Mix','mCurtain_Alb','mCurtain_Nrm','mCurtain_Mix','mHouseInner_Alb','mWinterSnow_Alb','mWinterSnow_Nrm','mWinterSnow_Mix'}
def sha(b):return hashlib.sha256(b).hexdigest()
def select(root,dbfile,out,offset=0,limit=512):
 assert offset>=0 and 1<=limit<=512
 assert sha(dbfile.read_bytes())=='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
 with sqlite3.connect(dbfile) as db:known={r[0] for r in db.execute('SELECT path FROM house_model_asset_candidate')}
 selected=[];all_count=0
 for l in subprocess.check_output(['git','ls-tree','-r','HEAD','--',PREFIX],cwd=root,text=True).splitlines():
  meta,path=l.split('\t',1);mode,kind,blob=meta.split();all_count+=1
  if kind!='blob' or path in known or not path.endswith('.zs'):continue
  name=Path(path).name
  # Name-driven bounded discovery, not a full ROM texture scan.
  if re.search(r'house|curtain|window|wintersnow|common|shared|snowtex',name,re.I):
   selected.append({'path':path,'blob':blob})
 selected.sort(key=lambda r:(not bool(re.search(r'house|curtain|window|wintersnow',Path(r['path']).name,re.I)),r['path']))
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps({'tree_entries':all_count,'candidate_count':len(selected),'offset':offset,'limit':limit,'selected':selected[offset:offset+limit],'excluded_by_cap':len(selected)-len(selected[offset:offset+limit])},indent=2)+'\n')
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in selected[offset:offset+limit]))
def run(root,plan,out):
 p=json.loads(plan.read_text());rows=[]
 for r in p['selected']:
  b=(root/r['path']).read_bytes();assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==r['blob']
  rec={**r,'source_sha256':sha(b),'matches':[],'errors':[]};rows.append(rec)
  try:
   for leaf,data in nested_files(b,r['path'],af):
    candidates=[(0,data)] if data[:4]==b'BNTX' else valid_bntx_slices(data)
    for off,raw in candidates:
     try:
      for t in parse_bntx(raw):
       if t['name'] in TARGETS:rec['matches'].append({**t,'member':leaf,'offset':off,'bntx_sha256':sha(raw)})
     except Exception as e:rec['errors'].append(str(e))
  except Exception as e:rec['errors'].append(str(e))
 out.mkdir(parents=True,exist_ok=True)
 found=collections.Counter(t['name'] for r in rows for t in r['matches'])
 report={'tree_entries':p['tree_entries'],'candidate_count':p['candidate_count'],'scanned':len(rows),'offset':p.get('offset',0),'excluded_by_cap':p['excluded_by_cap'],'found':dict(found),'unresolved':sorted(TARGETS-set(found)),'runtime_binding_verified':False,'rows':rows}
 (out/'shared_texture_report.json').write_text(json.dumps(report,indent=2)+'\n');print({k:v for k,v in report.items() if k!='rows'})
if __name__=='__main__':
 a=argparse.ArgumentParser();sp=a.add_subparsers(dest='cmd',required=True);p=sp.add_parser('select');p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--db',type=Path,required=True);p.add_argument('--offset',type=int,default=0);p.add_argument('--limit',type=int,default=512);p.add_argument('--out',type=Path,required=True);p=sp.add_parser('run');p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);x=a.parse_args()
 if x.cmd=='select':select(x.root,x.db,x.out,x.offset,x.limit)
 else:run(x.root,x.plan,x.out)
