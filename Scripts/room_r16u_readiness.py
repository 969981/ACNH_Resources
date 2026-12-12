#!/usr/bin/env python3
"""Increment existing exact keys; preserve all unrelated blockers."""
import argparse,collections,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True);old=read(a.prior/'report.json');assert old['ready']==5081 and old['full_resources']==359
 keys={(x['item_id'],x['free_param'],x['additional_param']):x for x in read(a.prior/'color_key_index.json')};assert len(keys)==1997
 for v in read(a.converted/'color_variants.json'):
  if v['status']!='color_preview':continue
  assert v['item_id'] in (2432,2492)
  assert __import__('hashlib').sha256((a.converted/'color'/v['file']).read_bytes()).hexdigest()==v['sha256']
  k=(v['item_id'],v['free_param'],v['additional_param']);assert k not in keys
  keys[k]=dict(item_id=k[0],free_param=k[1],additional_param=k[2],batch='musict',file=v['file'],sha256=v['sha256'])
 rows=[];new=[];gains=0
 for r in read(a.prior/'room_readiness.json'):
  miss=[p for p in r['missing'] if (p['item_id'],p['free_param_u32'],p['additional_param']) not in keys];ids={p['item_id'] for p in miss};gains+=len(r['missing'])-len(miss)
  q=dict(r,missing=miss,missing_model_ids=sorted(ids),ready=r['actual']-len(miss),total_resource_gaps=len(miss)+len(r['missing_surface_ids']),blockers=[b for b in r['blockers'] if b['item_id'] in ids or b['item_id'] in r['missing_surface_ids']])
  if r['total_resource_gaps'] and not q['total_resource_gaps']:new.append(r['npc'])
  rows.append(q)
 assert len(rows)==417 and sum(r['actual'] for r in rows)==5173 and gains==2
 report=dict(actual=5173,ready=sum(r['ready'] for r in rows),both_surfaces=417,full_furniture=sum(not r['missing'] for r in rows),full_resources=sum(not r['total_resource_gaps'] for r in rows),rooms=417,geometry_model_ids_with_color=len({k[0] for k in keys}),color_keys=len(keys),surfaces=307,new_rooms=sorted(new),new_ready_placements=gains,runtime_verified=False)
 assert report['ready']==5081+gains and report['full_resources']==359+len(new)
 save(a.out/'room_readiness.json',rows);save(a.out/'color_key_index.json',[keys[k] for k in sorted(keys)]);save(a.out/'new_room_ids.json',sorted(new));save(a.out/'report.json',report);save(a.out/'special_surface_bindings.json',read(a.prior/'special_surface_bindings.json'))
 db=sqlite3.connect(a.out/'room_readiness.sqlite3');db.execute('CREATE TABLE room(npc TEXT PRIMARY KEY,actual INTEGER,ready INTEGER,total_resource_gaps INTEGER,record_json TEXT)');db.executemany('INSERT INTO room VALUES(?,?,?,?,?)',[(r['npc'],r['actual'],r['ready'],r['total_resource_gaps'],json.dumps(r)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close();print(json.dumps(report))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('prior','converted','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
