#!/usr/bin/env python3
"""Recover actual FurnitureTops display assets from native name conversion.
No room readiness promotion until display-state and attachment rules are proven."""
import argparse,collections,hashlib,json,subprocess
from pathlib import Path
ROOT='e10617820db06889e1638499478da0de_NCA/1/Model'
TREE='ca01708ede6aa6f1b4aa9250d334732ad8a91d20'
SUFFIX='.Nin_NX_NVN.zs'
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def sha(b):return hashlib.sha256(b).hexdigest()
def main(core,out):
 out.mkdir(parents=True,exist_ok=True)
 joins=read(core/'ClothingDisplayCore.v1.json')
 assert len(joins)==37 and all(r['status']=='exact_domain_join' for r in joins)
 native={
 '01533310':['DAT_0520f260 = "Player"','DAT_0520f270 = "Furniture"'],
 '01529f40':['FUN_01ade370','&DAT_0520f258,&DAT_0520f268','FUN_01ada670','FUN_0152da00','param_1 + 0x1298'],
 '0152a7e0':['FUN_01ade370','&DAT_0520f258,&DAT_0520f268','FUN_01ada670','FUN_0152da00','param_1 + 0x1298'],
 '0152da00':['param_1 + 0x1300','param_1 + 0x1398','FUN_0074ed40'],
 '01532800':['FUN_01ade5d0','"FtrTorso"','"FtrShoptorso"'],
 '0152df00':['s_TorsoHead_049a78b0','s_PictureBindPosition_049a78ba','s_mTops_049a76da','s_mTopsFront_049a76e0','s_mTopsBack_049a76eb','s_mTopsLeft_049a76f5','s_mTopsRight_049a76ff'],
 }
 anchors={}
 for n,need in native.items():
  p=Path('derived/3.0.3/ghidra12.2/c')/n[4:6]/(n+'.c');b=p.read_bytes()
  assert all(x in b.decode() for x in need),(n,[x for x in need if x not in b.decode()])
  anchors[n]=dict(path=str(p),sha256=sha(b),anchors=need)
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()==TREE
 tree={}
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not line:continue
  meta,path=line.decode().split('\t',1);_,kind,blob=meta.split()
  if kind=='blob' and path.endswith(SUFFIX):
   stem=Path(path).name[:-len(SUFFIX)];assert stem not in tree;tree[stem]=dict(stem=stem,path=path,git_blob=blob)
 assert len(tree)==60166
 rows=[];sources={}
 for j in joins:
  form=j['player_model'];assert form.startswith('PlayerTops')
  model='Furniture'+form[len('Player'):]
  torso=j['torso'];hanger=j['hanger_model']
  candidates=[model,torso,hanger]
  if torso.startswith('FtrTorso'):candidates.append(torso.replace('FtrTorso','FtrShoptorso',1))
  hits=[tree[n] for n in dict.fromkeys(candidates) if n in tree]
  for s in hits:sources[s['path']]=s
  rows.append(dict(item_id=j['item_id'],model=j['model'],player_form=form,furniture_form=model,furniture_source=tree.get(model),torso=torso,hanger=hanger,candidates=hits,missing=[n for n in candidates if n not in tree],runtime_verified=False,room_preview_accepted=False))
 forms={r['furniture_form'] for r in rows}
 report=dict(items=len(rows),unique_furniture_forms=len(forms),exact_furniture_forms=len({r['furniture_form'] for r in rows if r['furniture_source']}),exact_item_forms=sum(r['furniture_source'] is not None for r in rows),source_paths=len(sources),runtime_verified=False,accepted_room_preview_keys=0)
 assert len(forms)==17
 save(out/'FurnitureClothingSourceCore.v1.json',dict(report=report,native_anchors=anchors,items=rows))
 save(out/'furniture_clothing_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=sorted(sources.values(),key=lambda r:r['path']),planning_only=True,runtime_verified=False))
 (out/'selected_paths.txt').write_text(''.join('/'+s+'\n' for s in sorted(sources)))
 save(out/'report.json',report);print(json.dumps(report))
 print('FORMS',json.dumps(sorted(forms)));print('MISSING',json.dumps(sorted({s for r in rows for s in r['missing']})))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('core','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.core,a.out)
