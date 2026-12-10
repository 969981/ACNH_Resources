#!/usr/bin/env python3
"""Classify the five non-ice, non-clothing, non-photo residual placements via exact native fields."""
import argparse,collections,json,re,subprocess
from pathlib import Path
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model';SUFFIX='.Nin_NX_NVN.zs'
def read(p):return json.loads(p.read_text())
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 meta={r['item_id']:r for r in read(a.meta/'ResidualNativeModelRemakeCore.v1.json')};q=read(a.ready/'room_readiness.json')
 missing=[dict(p,npc=r['npc']) for r in q for p in r['missing']];assert len(missing)==92
 kinds={r['item_id']:r['kind'] for r in read(a.residual/'ResidualRoomResourceCore.v1.json')}
 rows=[p for p in missing if kinds[p['item_id']] in ('Music','FishingRod') or meta[p['item_id']]['requested_model']=='FtrArcadegameMahjong'];assert len(rows)==5
 names={meta[p['item_id']]['native_model_field'] for p in rows}
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()=='ca01708ede6aa6f1b4aa9250d334732ad8a91d20'
 paths=[]
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not line:continue
  m,p=line.decode().split('\t',1);_,kind,blob=m.split()
  if kind!='blob' or not p.endswith(SUFFIX):continue
  n=Path(p).name[:-len(SUFFIX)]
  for base in names:
   if n==base or re.fullmatch(re.escape(base)+r'(?:ReBody|ReFabric|RePattern|ReColor)[0-9]+(?:_[A-Za-z0-9]+)?',n):paths.append(dict(path=p,stem=n,git_blob=blob,target=base))
 assert names<={r['stem'] for r in paths}
 result=[dict(placement=p,identity=meta[p['item_id']],kind=kinds[p['item_id']]) for p in rows]
 def save(n,o):(a.out/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
 save('FinalSpecialSourceCore.v1.json',result);save('special_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=paths,runtime_verified=False));(a.out/'selected_paths.txt').write_text(''.join('/'+p['path']+'\n' for p in paths))
 print('FINAL_SPECIAL',json.dumps([dict(npc=p['npc'],item_id=p['item_id'],label=meta[p['item_id']]['requested_model'],native_model=meta[p['item_id']]['native_model_field'],kind=kinds[p['item_id']],free_param=p['free_param_u32'],additional_param=p['additional_param']) for p in rows]));print(json.dumps(dict(placements=5,paths=len(paths),models=len(names),runtime_verified=False)))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('meta','ready','residual','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
