#!/usr/bin/env python3
"""Join actual packed original room records to clothing display candidates."""
import argparse,collections,hashlib,json,struct,sqlite3
from pathlib import Path
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def main(rooms,binding,out):
 out.mkdir(parents=True,exist_ok=True)
 src=rooms/'placements.json';raw=read(src);idx={(p['npc'],p['ordinal']):p for p in raw};assert len(idx)==len(raw)==6003
 clothes=read(binding/'ClothingDisplayPlacementCore.v1.json');assert len(clothes)==46
 results=[];hist=collections.Counter()
 for c in clothes:
  p=idx[c['npc'],c['ordinal']];assert p['item_id']==c['item_id'] and p['layer']==c['layer']
  b=int(p['packed_item_hex'],16).to_bytes(8,'little');item,head2,head3,free=struct.unpack('<HBBI',b)
  assert item==p['item_id'] and head2==p['system_param'] and head3==p['additional_param']==c['additional_param'] and free==p['free_param_u32']==c['free_param']
  bit=(head2>>3)&1;hist[(p['layer'],head2,bit)]+=1
  results.append(dict(npc=p['npc'],ordinal=p['ordinal'],item_id=item,model=p['model'],layer=p['layer'],packed_item_hex=p['packed_item_hex'],byte2=head2,byte3=head3,free_param=free,byte2_bit3=bit,source_room_record=p['raw'],ctor_input_verified=False,actor_flags=None,attachment_matrix=None,runtime_verified=False))
 wall=[r for r in results if r['layer'] in (2,3,4,5)];floor=[r for r in results if r['layer']==0]
 assert len(wall)==40 and len(floor)==6
 report=dict(records=len(results),wall_bit3_histogram=dict(collections.Counter(r['byte2_bit3'] for r in wall)),floor_bit3_histogram=dict(collections.Counter(r['byte2_bit3'] for r in floor)),layer_byte2_histogram=[dict(layer=k[0],byte2=k[1],bit3=k[2],count=v) for k,v in sorted(hist.items())],source_sha256=sha(src.read_bytes()),ctor_input_verified=0,room_preview_keys=0,runtime_verified=False)
 (out/'ClothingPackedRoomRecordCore.v1.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
 (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 db=sqlite3.connect(out/'ClothingPackedRoomRecordCore.v1.sqlite3');db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,item_id INTEGER,layer INTEGER,byte2 INTEGER,bit3 INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO placement VALUES(?,?,?,?,?,?,?)',[(r['npc'],r['ordinal'],r['item_id'],r['layer'],r['byte2'],r['byte2_bit3'],json.dumps(r,ensure_ascii=False)) for r in results]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for a in ('rooms','binding','out'):p.add_argument('--'+a,type=Path,required=True)
 a=p.parse_args();main(a.rooms,a.binding,a.out)
