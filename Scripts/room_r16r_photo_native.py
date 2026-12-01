#!/usr/bin/env python3
"""Exact model-field source plan for remaining photos/posters, joined to prior slot evidence."""
import argparse,hashlib,json
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 meta=read(a.meta/'ResidualNativeModelRemakeCore.v1.json');binding=read(a.binding/'PhotoTextureBindingEvidence.v1.json');idx={r['item_id']:r for r in meta}
 assert len(binding)==9 and len(idx)==60
 rows=[];selected={}
 for b in binding:
  q=idx[b['item_id']];assert q['requested_model']==b['model'] and len(q['native_model_exact_sources'])==1
  s=q['native_model_exact_sources'][0];selected[s['path']]=s
  rows.append(dict(item_id=q['item_id'],label=q['label'],model=q['requested_model'],native_model=q['native_model_field'],kind=b['kind'],source=s,keys=q['keys'],placements=b['placements'],frame_sources=b['frame_sources'],prior_texture_candidates=b['texture_candidates'],texture_slot='mBody_Alb',runtime_source_verified=False))
 assert len(rows)==9
 save(a.out/'PhotoNativeSourceCore.v1.json',rows);save(a.out/'photo_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda r:r['path']),runtime_verified=False))
 (a.out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
 print('PHOTO_NATIVE_MODELS',json.dumps([dict(item_id=r['item_id'],label=r['label'],native_model=r['native_model'],source=r['source']['stem'],kind=r['kind']) for r in rows]));print(json.dumps(dict(targets=9,paths=len(selected),runtime_verified=False)))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('meta','binding','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
