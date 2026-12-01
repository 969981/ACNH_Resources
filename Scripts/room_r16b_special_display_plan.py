#!/usr/bin/env python3
"""Separate the remaining non-furniture source acquisition and case-only candidates.
Source identity evidence is not permission to manufacture a display model.
"""
import argparse,collections,json,re,subprocess
from pathlib import Path
ROOT="e10617820db06889e1638499478da0de_NCA/1/Model"
TREE="ca01708ede6aa6f1b4aa9250d334732ad8a91d20"
SUFFIX=".Nin_NX_NVN.zs"
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def main(paths,ready,out):
 out.mkdir(parents=True,exist_ok=True)
 pidx={r['item_id']:r for r in read(paths/'OriginalRoomAssetPathCore.v1.json') if r['role']=='placement'}
 rows=read(ready/'room_readiness.json');missing=collections.Counter(p['item_id'] for r in rows for p in r['missing'])
 assert len(missing)==385 and sum(missing.values())==633
 non=[pidx[i] for i in sorted(missing) if pidx[i]['kind']!='Ftr'];assert len(non)==77 and sum(missing[r['item_id']] for r in non)==90
 exact=[r for r in non if r['status']=='exact_base'];unresolved=[r for r in non if r['status']!='exact_base'];assert len(exact)==65 and len(unresolved)==12
 sources={s['path']:s for r in exact for s in r['base_sources']+r['variant_candidates']};assert len(sources)==81
 aliases=[pidx[i] for i in sorted(missing) if pidx[i]['status']=='case_candidate'];assert len(aliases)==4 and sum(missing[r['item_id']] for r in aliases)==29
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()==TREE
 entries=subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT])
 tree=[]
 for entry in entries.split(b'\0'):
  if not entry:continue
  meta,path=entry.decode().split('\t',1);mode,kind,blob=meta.split()
  if kind=='blob' and path.endswith(SUFFIX):tree.append(dict(stem=Path(path).name[:-len(SUFFIX)],path=path,git_blob=blob))
 assert len(tree)==60166
 cases=[]
 for r in aliases:
  base,=r['case_candidates'];stem=base['stem'];matches=[s for s in tree if s['stem']==stem or re.fullmatch(re.escape(stem)+r'(ReBody|ReFabric|RePattern|ReColor|Body|Fabric|Pattern|Color)[0-9]+(?:_[A-Za-z0-9]+)?',s['stem'])]
  assert any(s['path']==base['path'] and s['git_blob']==base['git_blob'] for s in matches)
  cases.append(dict(item_id=r['item_id'],model=r['model'],candidate_stem=stem,source_candidates=matches,placements=missing[r['item_id']],mapping_accepted=False,runtime_verified=False))
  sources.update({s['path']:s for s in matches})
 plan=dict(targets=exact,surfaces=[],clock_candidates=[],case_candidates=cases,unresolved_non_furniture=unresolved,selected_paths=sorted(sources.values(),key=lambda s:s['path']),planning_only=True,runtime_verified=False)
 save(out/'special_display_source_plan.json',plan)
 (out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(sources)))
 report=dict(missing_placements=633,missing_item_ids=385,non_furniture_placements=90,non_furniture_ids=77,exact_non_furniture_ids=65,unresolved_non_furniture_ids=12,exact_non_furniture_sources=81,case_candidate_ids=4,case_candidate_placements=29,source_paths=len(sources),runtime_verified=False)
 save(out/'report.json',report);print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('paths','ready','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.paths,a.ready,a.out)
