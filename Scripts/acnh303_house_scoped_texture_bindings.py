#!/usr/bin/env python3
"""Build scoped material texture candidates, never globally choose same-name assets."""
import argparse,collections,json,hashlib,zipfile
from pathlib import Path
def load(p,expected,name):
 assert hashlib.sha256(p.read_bytes()).hexdigest()==expected
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  return json.loads(z.read(name))
def run(inputs,out):
 t=load(inputs/'texture.zip','b6becbef930fc98960c05f8a373ebefe8c848ef1e1aabcbf7c2dafb6953ec165','house_texture_report.json')
 s=load(inputs/'shader.zip','ce7930606189f1ab382ca753bde57dceb07e2e276e5c94287717030fba481ae6','house_shader_report.json')
 shared=load(inputs/'shared.zip','353ea59d9f3e77b41ff03ceb22e4213c9b4b545490fdcfac42c09ce5c0bbcb2f','report.json')
 common=collections.defaultdict(list)
 for r in shared['rows']:
  role=next(x for x in ('Wall','Roof','Door') if Path(r['source']).name.startswith('House'+x))
  common[(role,r['texture']['name'])].append(r)
 bysource={r['path']:r for r in t['rows']}
 rows=[]
 for r in s['rows']:
  original=bysource[r['path']];assert original['source_sha256']==r['source_sha256']
  role=next(x for x in ('Wall','Roof','Door') if r['name'].startswith('House'+x))
  local=collections.defaultdict(list)
  for b in original['bntx']:
   for tex in b['textures']:
    local[tex['name']].append({'source':r['path'],'bntx_sha256':b['sha256'],'index':tex['index'],'texture':tex})
  for m in r['materials']:
   assert len(m['textures'])==len(m['samplers'])
   for i,(tex,sampler) in enumerate(zip(m['textures'],m['samplers'])):
    loc=local[tex];com=common[(role,tex)]
    status='local_exact' if len(loc)==1 else 'local_ambiguous' if len(loc)>1 else 'scoped_shared_candidate' if len(com)==1 else 'scoped_shared_ambiguous' if len(com)>1 else 'unresolved'
    rows.append({'model':r['name'],'material':m['name'],'index':i,'sampler':sampler['name'],'texture_name':tex,'scope':role,'status':status,'candidates':loc or com,'runtime_binding_verified':False})
 assert len(rows)==2629
 out.mkdir(parents=True,exist_ok=True)
 summary={'references':len(rows),'counts':dict(collections.Counter(r['status'] for r in rows)),'by_scope':{k:dict(collections.Counter(r['status'] for r in rows if r['scope']==k)) for k in ('Wall','Roof','Door')},'runtime_binding_verified':False,'rows':rows}
 (out/'scoped_texture_binding_candidates.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='rows'}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.inputs,a.out)
