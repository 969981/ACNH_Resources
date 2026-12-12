#!/usr/bin/env python3
"""Native display selection and exact original source acquisition; no readiness promotion."""
import argparse,collections,csv,hashlib,json,re,struct,subprocess
from pathlib import Path
ROOT="e10617820db06889e1638499478da0de_NCA/1/Model"
TREE="ca01708ede6aa6f1b4aa9250d334732ad8a91d20"
SUFFIX=".Nin_NX_NVN.zs"
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def main(req,ready,out):
 out.mkdir(parents=True,exist_ok=True)
 assert subprocess.check_output(['git','rev-parse','HEAD:'+ROOT]).decode().strip()==TREE
 tree={}
 for row in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',ROOT]).split(b'\0'):
  if not row:continue
  meta,path=row.decode().split('\t',1);mode,kind,blob=meta.split()
  if kind=='blob' and path.endswith(SUFFIX):
   stem=Path(path).name[:-len(SUFFIX)];assert stem not in tree;tree[stem]=dict(stem=stem,path=path,git_blob=blob)
 assert len(tree)==60166
 native={
 '01ada7a0':('0x46489ce7','0xd < bVar3','DAT_0532a7b0'),
 '01ada670':('FUN_01ada7a0','0x48ef0398'),
 '01ade5d0':('0x15d08d9a','PTR_DAT_04bc0150'),
 '01532800':('FUN_01ade5d0','"FtrTorso"','"FtrShoptorso"'),
 '01afe3e0':('uVar9 != 0x74','param_1 + 10) >> 3 & 1','"FtrBromideFrame"','"FtrBromideFrameWall"','*puVar4 & 7','"%sReBody%d"'),
 '01533310':('DAT_0520f1d0 = "FtrNpcPoster"','DAT_0520f1c0 = "mBody_Alb"'),
 '01529cd0':('local_34 == 0x75','__src = DAT_0520f1d0','FUN_01adf970','FUN_0074ed40'),
 '0152df00':('FUN_039a9540','DAT_0520f1b8'),
 }
 anchors={}
 for fn,needles in native.items():
  p=Path('derived/3.0.3/ghidra12.2/c')/fn[4:6]/(fn+'.c');b=p.read_bytes();s=b.decode();assert all(x in s for x in needles),(fn,[x for x in needles if x not in s]);anchors[fn]=dict(path=str(p),sha256=sha(b),anchors=needles)
 def table(n):
  p=Path('UnPack/1/Bcsv')/(n+'.csv');b=p.read_bytes();return list(csv.DictReader(b.decode('utf-8-sig').splitlines())),dict(path=str(p),sha256=sha(b))
 hang,hp=table('ItemOutfitHangerInfo');outfit,op=table('ItemOutfitInfo');forms,fp=table('ItemPlayerTopsForm')
 hi={int(r['hash_54706054']):r for r in hang};assert set(hi)==set(range(14)) and hi[1]['hash_48EF0398']=='FtrHangerTops'
 clothing=[r for r in outfit if r['hash_87BF00E8'] in ('Tops','Onepiece')];assert len(clothing)==2 and all(int(r['hash_46489CE7'])==1 for r in clothing)
 form_rows=[dict(form_id=int(r['hash_54706054']),form=r['hash_13AB5198'],player_model=r['hash_48EF0398'],torso=r['hash_15D08D9A'],uv_family=r['hash_4E3EE3DE'],other_family=r['hash_DF7AB4C3']) for r in forms if r['hash_13AB5198'].startswith('PlayerTops')]
 candidates=set(['FtrHangerTops','FtrBromideFrame','FtrBromideFrameWall','FtrNpcPoster'])
 for r in form_rows:
  candidates.update(n for n in (r['player_model'],r['torso']) if n)
  if r['torso'].startswith('FtrTorso'):candidates.add(r['torso'].replace('FtrTorso','FtrShoptorso',1))
 candidates.update(stem+str(i) for stem in ('FtrBromideFrameReBody','FtrBromideFrameWallReBody') for i in range(8))
 models={r['item_id']:r for r in read(req/'model_requirements.json')}
 missing=collections.Counter(p['item_id'] for r in read(ready/'room_readiness.json') for p in r['missing'])
 target_rows=[]
 for i in sorted(missing):
  r=models[i];kind=r['kind'];n=r['model']
  if kind not in ('OnePiece','Tops','Bromide','Poster','FishingRod'):continue
  stems=[]
  if kind in ('Bromide','Poster'):
   prefix='Bromide' if kind=='Bromide' else 'Poster';assert n.startswith(prefix);npc=n[len(prefix):]
   stems=[f'Layout_NpcBromide_{npc}',f'Layout_NpcPoster_{npc}',n]
  else:stems=[n]
  hits=[tree[s] for s in stems if s in tree];candidates.update(s['stem'] for s in hits)
  target_rows.append(dict(item_id=i,model=n,kind=kind,placements=missing[i],variants=r['variants'],exact_item_source_candidates=hits,unresolved_exact_stems=[s for s in stems if s not in tree],runtime_verified=False))
 cnt=collections.Counter(r['kind'] for r in target_rows);assert cnt==dict(OnePiece=25,Tops=12,Bromide=7,Poster=2,FishingRod=1),cnt
 selected=[tree[s] for s in sorted(candidates) if s in tree]
 report=dict(targets=len(target_rows),target_placements=sum(r['placements'] for r in target_rows),by_kind=dict(cnt),player_tops_form_rows=len(form_rows),candidate_stems=len(candidates),exact_source_paths=len(selected),unresolved_stems=sorted(candidates-set(tree)),accepted_preview_keys=0,runtime_verified=False)
 save(out/'SharedDisplaySourceCore.v1.json',dict(report=report,anchors=anchors,table_sources=[hp,op,fp],hanger_rows=hang,clothing_rows=clothing,form_rows=form_rows,targets=target_rows,source_candidates=selected))
 save(out/'shared_display_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=selected,planning_only=True,runtime_verified=False))
 (out/'selected_paths.txt').write_text(''.join('/'+s['path']+'\n' for s in selected))
 save(out/'report.json',report);print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('req','ready','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.req,a.ready,a.out)
