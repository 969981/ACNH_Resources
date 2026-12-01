#!/usr/bin/env python3
"""Recover conditional display resource selection, not a runtime attachment matrix."""
import argparse,collections,hashlib,json,sqlite3,subprocess
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def sha(b):return hashlib.sha256(b).hexdigest()
def main(binding,furniture,out):
 out.mkdir(parents=True,exist_ok=True)
 checks={
 '0152744c':['param_1[0x252] = 0','*(undefined4 *)(param_1 + 0x253) = 0','+ 0x129c) = *param_2','+ 0x129e) = *(undefined1 *)(param_2 + 1)','+ 0x129f) = *(undefined1 *)((long)param_2 + 3)','*(undefined4 *)(param_1 + 0x254) = uVar3'],
 '01527740':['param_1 + 0x253','uVar8 = 0x100','uVar8 = 0x400','FUN_01b0b03c','FUN_01b0b124'],
 '01529f40':['bVar2 = *(byte *)(param_1 + 0x129e)','if ((bVar2 >> 3 & 1) == 0)','>> 1 & 1','>> 10 & 1','FUN_01ade5d0','FUN_01532800','FUN_038d0770','FUN_01ada670','FUN_0152da00'],
 '0152a7e0':['bVar2 = *(byte *)(param_1 + 0x129e)','if ((bVar2 >> 3 & 1) == 0)','>> 1 & 1','>> 10 & 1','FUN_01ade5d0','FUN_01532800','FUN_038d0770','FUN_01ada670','FUN_0152da00'],
 '015281a0':['uVar7 = FUN_01ad78cc','case 3:','case 7:','FUN_01529f40','case 4:','FUN_0152a7e0'],
 '01473460':['lVar6 + 0x1298) & 0x101','lVar11 + 0x30','+ 0x220'],
 '0152da00':['param_1 + 0x1300','param_1 + 0x1398','FUN_0074ed40'],
 }
 evidence={}
 for n,ss in checks.items():
  p=Path('derived/3.0.3/ghidra12.2/c')/n[4:6]/(n+'.c');b=p.read_bytes();assert all(s in b.decode() for s in ss),(n,[s for s in ss if s not in b.decode()])
  evidence[n]=dict(path=str(p),sha256=sha(b),anchors=ss)
 rows=read(binding/'ClothingDisplayPlacementCore.v1.json');items={r['item_id']:r for r in read(furniture/'FurnitureClothingDisplayCore.v1.json')}
 assert len(rows)==46 and len(items)==37
 # These are conditional branch predictions only. No layer-to-item-bit conversion.
 def branch(case,head3,bit1,bit10,bit2):
  if head3:
   return dict(primary='FurnitureTops' if bit1 else 'Hanger',extra=None if bit1 else 'FurnitureTops',override_table=False)
  if bit1:
   return dict(primary='PlayerTops',extra='Torso_if_empty_aux_slot' if case in (3,7) else None,override_table=bool(bit2 and case in (3,7)))
  return dict(primary='ShopTorso' if bit10 else 'Torso',extra='PlayerTops',override_table=bool(bit2 and case in (3,7)))
 truth=[]
 for case in (3,4,7):
  for h in (0,1):
   for b1 in (0,1):
    for b10 in (0,1):
     for b2 in (0,1):
      truth.append(dict(dispatch=case,item_header_bit3=h,actor_bit1=b1,actor_bit10=b10,actor_bit2=b2,**branch(case,h,b1,b10,b2)))
 assert len(truth)==48
 placements=[]
 for p in rows:
  r=items[p['item_id']]
  placements.append(dict(npc=p['npc'],ordinal=p['ordinal'],item_id=p['item_id'],layer=p['layer'],form_candidates=dict(player=r['player_form'],furniture=r['furniture_form'],hanger=r['hanger'],torso=r['torso']),free_param=p['free_param'],additional_param=p['additional_param'],item_header_byte2=None,actor_flags=None,dispatch=None,conditional_branches=truth,attachment_matrix=None,runtime_verified=False))
 assert len(placements)==46
 # Separately enumerate exact original arcade family source paths.
 root='e10617820db06889e1638499478da0de_NCA/1/Model';tree='ca01708ede6aa6f1b4aa9250d334732ad8a91d20';suffix='.Nin_NX_NVN.zs'
 assert subprocess.check_output(['git','rev-parse','HEAD:'+root]).decode().strip()==tree
 selected=[];names=set()
 for line in subprocess.check_output(['git','ls-tree','-r','-z','HEAD','--',root]).split(b'\0'):
  if not line:continue
  meta,path=line.decode().split('\t',1);_,kind,blob=meta.split()
  if kind!='blob' or not path.endswith(suffix):continue
  stem=Path(path).name[:-len(suffix)]
  if 'arcadegame' in stem.casefold():
   assert stem not in names;names.add(stem);selected.append(dict(stem=stem,path=path,git_blob=blob))
 assert 'FtrArcadegameMahjong' in names
 save(out/'arcade_source_plan.json',dict(targets=[],surfaces=[],clock_candidates=[],selected_paths=sorted(selected,key=lambda s:s['path']),runtime_verified=False))
 (out/'selected_paths.txt').write_text(''.join('/'+s['path']+'\n' for s in selected))
 save(out/'NativeDisplaySelectionCore.v1.json',dict(evidence=evidence,truth_table=truth,placements=placements,runtime_verified=False))
 db=sqlite3.connect(out/'NativeDisplaySelectionCore.v1.sqlite3');db.execute('CREATE TABLE branch(dispatch INTEGER,header_bit3 INTEGER,actor_bit1 INTEGER,actor_bit10 INTEGER,actor_bit2 INTEGER,record_json TEXT,PRIMARY KEY(dispatch,header_bit3,actor_bit1,actor_bit10,actor_bit2))');db.executemany('INSERT INTO branch VALUES(?,?,?,?,?,?)',[(r['dispatch'],r['item_header_bit3'],r['actor_bit1'],r['actor_bit10'],r['actor_bit2'],json.dumps(r)) for r in truth]);db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO placement VALUES(?,?,?)',[(p['npc'],p['ordinal'],json.dumps(p)) for p in placements]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 report=dict(branch_rows=len(truth),placement_rows=len(placements),native_functions=len(evidence),arcade_source_paths=len(selected),resolved_actor_flags=0,resolved_attachment_matrices=0,room_preview_keys=0,runtime_verified=False);save(out/'report.json',report);print(json.dumps(report));print('ARCADE_STEMS',json.dumps(sorted(names)))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('binding','furniture','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.binding,a.furniture,a.out)
