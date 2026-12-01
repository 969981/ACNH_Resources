#!/usr/bin/env python3
"""Rank bounded original model-tree candidates for remaining special furniture, not accepted aliases."""
import argparse,collections,json,re,subprocess
from pathlib import Path
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model';SUFFIX='.Nin_NX_NVN.zs'
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 rows=json.loads((a.residual/'ResidualRoomResourceCore.v1.json').read_text())
 targets={'FtrOfficeClock':'office.*clock|clock.*office','FtrElectricbass':'electric.*bass|bass.*electric','FtrPatchworkTableL':'patchwork.*table|table.*patchwork','FtrDoorPlateSkull':'door.*(?:plate|deco).*skull|skull.*door'}
 assert sum(r['model'] in targets for r in rows)==15
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()=='ca01708ede6aa6f1b4aa9250d334732ad8a91d20'
 candidates=[]
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not line:continue
  meta,path=line.decode().split('\t',1);_,kind,blob=meta.split()
  if kind!='blob' or not path.endswith(SUFFIX):continue
  stem=Path(path).name[:-len(SUFFIX)]
  for target,pat in targets.items():
   if not re.search(pat,stem,re.I):continue
   role='exact_casefold' if stem.casefold()==target.casefold() else 'layout_icon' if stem.startswith('Layout_') else 'variant_candidate' if re.search(r'(?:ReBody|ReFabric|ReColor|RePattern)[0-9]+',stem) else 'name_candidate'
   candidates.append(dict(target=target,stem=stem,path=path,git_blob=blob,role=role,mapping_verified=False))
 assert len({(r['target'],r['path']) for r in candidates})==len(candidates)
 result=dict(targets=[dict(model=n,placements=sum(r['model']==n for r in rows),keys=sorted({(r['free_param'],r['additional_param']) for r in rows if r['model']==n}),candidates=[r for r in candidates if r['target']==n]) for n in targets],runtime_verified=False)
 (a.out/'SpecialFurnitureAliasCandidates.v1.json').write_text(json.dumps(result,indent=2)+'\n')
 print('ALIAS_CANDIDATES',json.dumps({n:[(r['stem'],r['role']) for r in candidates if r['target']==n] for n in targets}));print(json.dumps(dict(targets=4,placements=15,candidates=len(candidates),accepted_keys=0)))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--residual',type=Path,required=True);p.add_argument('--out',type=Path,required=True);main(p.parse_args())
