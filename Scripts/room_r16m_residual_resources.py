#!/usr/bin/env python3
"""Exact residual resource inventory, independent of conditional scene readiness."""
import argparse,collections,hashlib,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 ready=read(a.ready/'room_readiness.json');keys=read(a.ready/'color_key_index.json');req=read(a.req/'room_requirements.json')
 key=lambda p:(p['item_id'],p['free_param_u32'],p['additional_param'])
 covered={(p['item_id'],p['free_param'],p['additional_param']) for p in keys};assert len(covered)==len(keys)==1990
 rr={r['npc']:r for r in ready};assert len(rr)==len(req)==417
 paths={(p['role'],p['item_id']):p for p in read(a.paths/'OriginalRoomAssetPathCore.v1.json')}
 gaps={(p['npc'],p['ordinal']):p for p in read(a.wall/'WallDisplayTransformGapCore.v1.json')}
 rows=[];rooms=[]
 for r in req:
  npc=r['npc'];missing=[p for p in r['placements'] if key(p) not in covered];q=rr[npc]
  assert len(missing)==q['total_resource_gaps']==len(q['missing']) and collections.Counter(key(p) for p in missing)==collections.Counter(key(p) for p in q['missing'])
  why={p['item_id']:p for p in q['blockers']}
  for p in missing:
   k=key(p);b=why[p['item_id']];path=paths['placement',p['item_id']];g=gaps.get((npc,p['ordinal']))
   rows.append(dict(npc=npc,ordinal=p['ordinal'],item_id=k[0],free_param=k[1],additional_param=k[2],model=path['model'],kind=path['kind'],reason=b['reason'],path_status=path['status'],wall_display_gap=bool(g and g['wall_local_uv'] is None and g['layer'] in (2,3,4,5)),runtime_verified=False))
  if missing:rooms.append(dict(npc=npc,missing=len(missing)))
 assert len(rows)==107 and len(rooms)==69 and sum(len(r['placements']) for r in req)==5173
 assert len({(r['npc'],r['ordinal']) for r in rows})==107
 groups=collections.defaultdict(list)
 for r in rows:groups[(r['item_id'],r['free_param'],r['additional_param'])].append(r)
 tuples=[dict(item_id=k[0],free_param=k[1],additional_param=k[2],model=v[0]['model'],reason=v[0]['reason'],instances=len(v),rooms=sorted({r['npc'] for r in v})) for k,v in sorted(groups.items())]
 report=dict(placements=len(rows),rooms=len(rooms),distinct_keys=len(tuples),distinct_models=len({r['item_id'] for r in rows}),reason_histogram=dict(collections.Counter(r['reason'] for r in rows)),kind_histogram=dict(collections.Counter(r['kind'] for r in rows)),overlap_wall_gap=sum(r['wall_display_gap'] for r in rows),runtime_verified=False)
 for n,v in [('ResidualRoomResourceCore.v1.json',rows),('missing_keys.json',tuples),('room_priority.json',sorted(rooms,key=lambda r:(r['missing'],r['npc']))),('report.json',report)]:save(a.out/n,v)
 db=sqlite3.connect(a.out/'ResidualRoomResourceCore.v1.sqlite3');db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,item_id INTEGER,free_param INTEGER,additional_param INTEGER,reason TEXT,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO placement VALUES(?,?,?,?,?,?,?)',[(r['npc'],r['ordinal'],r['item_id'],r['free_param'],r['additional_param'],r['reason'],json.dumps(r)) for r in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report));print('MISSING_KEYS',json.dumps(tuples,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('ready','req','paths','wall','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
