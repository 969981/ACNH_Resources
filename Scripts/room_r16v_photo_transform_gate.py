#!/usr/bin/env python3
"""Per-placement photo component and original conditional transform gate, no synthetic matrices."""
import argparse,collections,hashlib,json,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 photo=read(a.photo/'PhotoDisplayComponentCore.v1.json');assert len(photo)==9
 trans=read(a.trans/'FurnitureTransformCore.v1-conditional.json');idx={(r['npc'],r['ordinal']):r for r in trans};assert len(idx)==6003
 catalog={r['item_id']:r for r in read(a.catalog/'FurniturePlacementCore.v1.json')};assert len(catalog)==11178
 ready=read(a.ready/'room_readiness.json');roomidx={r['npc']:r for r in ready};assert len(roomidx)==417 and sum(len(r['missing']) for r in ready)==90
 results=[]
 for p in photo:
  b=(a.photo/'glb'/p['file']).read_bytes();assert sha(b)==p['sha256']
  t=idx[p['npc'],p['ordinal']];assert t['item_id']==p['item_id'] and t['layer']==p['layer'] and not t['marker']
  matches=[q for q in roomidx[p['npc']]['missing'] if q['ordinal']==p['ordinal']];assert len(matches)==1
  q=matches[0];assert (q['item_id'],q['free_param_u32'],q['additional_param'])==(p['item_id'],p['free_param'],p['additional_param'])
  c=catalog[p['item_id']];wall=t['layer'] in (2,3,4,5)
  required=['wall_local_uv'] if wall else ['grid_center_xz','parent_support_offset'] if t['layer']==1 else ['grid_center_xz']
  gaps=[f for f in required if t.get(f) is None];uv=None
  if wall:
   assert t['wall_local_uv'] is None or len(t['wall_local_uv'])==2
   # Diagnostic footprint formula only, not the native special display transform.
   x,z=t['anchor'];w,h=c['half_cells'];uv=[5*(x+w/2),5*(z+h/2)]
  results.append(dict(npc=p['npc'],ordinal=p['ordinal'],item_id=p['item_id'],component=p['file'],component_sha256=p['sha256'],frame=p['conditional_frame'],layer=t['layer'],packed_item_hex=p['packed_item_hex'],kind_enum=c['kind_enum'],half_cells=c['half_cells'],original_transform=t,required_fields=required,missing_fields=gaps,conditional_transform_available=not gaps,diagnostic_footprint_uv_not_native=uv,room_missing_count=len(roomidx[p['npc']]['missing']),native_xyz=None,attachment_matrix=None,room_preview_accepted=False,runtime_verified=False))
 report=dict(records=len(results),wall=sum(x['layer'] in (2,3,4,5) for x in results),upper=sum(x['layer']==1 for x in results),conditional_transform_available=sum(x['conditional_transform_available'] for x in results),missing_field_histogram=dict(collections.Counter(f for x in results for f in x['missing_fields'])),room_preview_keys=0,runtime_verified=False)
 save(a.out/'PhotoPlacementTransformGateCore.v1.json',results);save(a.out/'report.json',report)
 db=sqlite3.connect(a.out/'PhotoPlacementTransformGateCore.v1.sqlite3');db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,item_id INTEGER,layer INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO placement VALUES(?,?,?,?,?)',[(x['npc'],x['ordinal'],x['item_id'],x['layer'],json.dumps(x,ensure_ascii=False)) for x in results]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report));print('PHOTO_TRANSFORM_GATES',json.dumps(results))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('photo','trans','catalog','ready','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
