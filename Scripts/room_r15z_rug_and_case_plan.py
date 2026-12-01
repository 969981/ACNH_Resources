#!/usr/bin/env python3
"""Prepare all remaining rug sources and separate exact case-candidate evidence."""
import argparse,collections,json
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def main(paths,req,ready,out):
 out.mkdir(parents=True,exist_ok=True)
 rows=read(ready/'room_readiness.json');paths=read(paths/'OriginalRoomAssetPathCore.v1.json');models={r['item_id']:r for r in read(req/'model_requirements.json')}
 miss=collections.Counter(p['item_id'] for r in rows for p in r['missing'])
 pidx={r['item_id']:r for r in paths if r['role']=='placement'}
 rugs=sorted([pidx[i] for i in miss if models[i]['kind']=='Rug'],key=lambda r:r['item_id'])
 aliases=sorted([pidx[i] for i in miss if pidx[i]['status']=='case_candidate'],key=lambda r:r['item_id'])
 only=[r['npc'] for r in rows if r['missing'] and all(models[p['item_id']]['kind']=='Rug' for p in r['missing'])]
 kinds=collections.Counter()
 for i,v in miss.items():kinds[models[i]['kind']]+=v
 assert sum(miss.values())==990 and len(miss)==512 and kinds['Ftr']==742 and len(rugs)==64 and sum(miss[r['item_id']] for r in rugs)==158 and len(only)==35
 assert all(r['status']=='exact_base' and r['base_sources'] for r in rugs)
 assert len(aliases)==4 and sum(miss[r['item_id']] for r in aliases)==29
 rugpaths={p['path']:p for r in rugs for p in r['base_sources']+r['variant_candidates']};assert len(rugpaths)==64
 aliaspaths={p['path']:p for r in aliases for p in r['case_candidates']}
 selected={**rugpaths,**aliaspaths}
 save(out/'rug_and_case_source_plan.json',dict(targets=rugs,surfaces=[],clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda p:p['path']),case_candidates=aliases,planning_only=True,runtime_verified=False))
 (out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
 report=dict(remaining_placements=sum(miss.values()),remaining_unique_items=len(miss),kind_counts=dict(kinds),rug_identities=len(rugs),rug_placements=158,rug_only_missing_rooms=only,case_candidate_count=4,case_candidate_placements=29,selected_paths=len(selected),runtime_verified=False)
 save(out/'gap_audit.json',report);print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('paths','req','ready','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.paths,a.req,a.ready,a.out)
