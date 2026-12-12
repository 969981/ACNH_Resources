#!/usr/bin/env python3
"""Join original packed records, conditional wall gaps and display inputs. No synthetic matrices."""
import argparse,collections,hashlib,json,sqlite3,struct
from pathlib import Path
def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,o): p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def index(rows):
 d={(r['npc'],r['ordinal']):r for r in rows};assert len(d)==len(rows);return d
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 pp=a.rooms/'placements.json';assert sha(pp)=='71c28c17dbd5aa6894ca985dfec733309d058e210d07b7c1c41fb26a1c472b6b'
 p=index(read(pp));t=index(read(a.trans/'FurnitureTransformCore.v1-conditional.json'));b=index(read(a.binding/'ClothingDisplayPlacementCore.v1.json'))
 assert len(p)==len(t)==6003 and len(b)==46 and p.keys()==t.keys()
 cat={x['item_id']:x for x in read(a.trans/'FurniturePlacementCore.v1.json')};assert len(cat)==11178
 results=[]
 for k,x in sorted(t.items()):
  wall=x['layer'] in (2,3,4,5)
  if not (k in b or (wall and x['wall_local_uv'] is None)):continue
  q=p[k];assert q['item_id']==x['item_id'] and q['layer']==x['layer']
  raw=int(q['packed_item_hex'],16).to_bytes(8,'little');item,h2,h3,free=struct.unpack('<HBBI',raw)
  assert (item,h2,h3,free)==(q['item_id'],q['system_param'],q['additional_param'],q['free_param_u32'])
  binding=b.get(k);c=cat[item]
  if binding:assert binding['item_id']==item and binding['layer']==x['layer'] and binding['free_param']==free and binding['additional_param']==h3
  results.append(dict(npc=k[0],ordinal=k[1],item_id=item,model=x['model'],layer=x['layer'],anchor=x['anchor'],packed_item_hex=q['packed_item_hex'],header_byte2=h2,header_bit3=(h2>>3)&1,additional_param=h3,free_param=free,marker=x['marker'],kind_enum=c['kind_enum'],half_cells=c['half_cells'],ordinary_profile=c['ordinary_instance_profile'],wall_local_uv=x['wall_local_uv'],grid_center_xz=x['grid_center_xz'],display_binding=binding,actor_flags=None,attachment_matrix=None,native_xyz=None,runtime_verified=False))
 gaps=[r for r in results if r['layer'] in (2,3,4,5) and r['wall_local_uv'] is None]
 assert len(gaps)==70 and sum(r['marker'] for r in gaps)==20
 pilots=[r for r in results if (r['npc'],r['ordinal']) in {('der11',5),('der12',10)}]
 assert { (r['npc'],r['ordinal'],r['item_id'],r['layer'],tuple(r['anchor'])) for r in pilots}=={('der11',5,6036,2,(31,25)),('der12',10,1071,3,(32,25))}
 report=dict(records=len(results),binding_records=sum(r['display_binding'] is not None for r in results),wall_gaps=len(gaps),marker_gaps=sum(r['marker'] for r in gaps),nonmarker_gaps=sum(not r['marker'] for r in gaps),gap_kind_histogram=dict(collections.Counter(str(r['kind_enum']) for r in gaps if not r['marker'])),pilot_count=len(pilots),attachment_matrices_verified=0,runtime_verified=False)
 save(a.out/'WallDisplayTransformGapCore.v1.json',results);save(a.out/'pilot_masks.json',pilots);save(a.out/'report.json',report)
 db=sqlite3.connect(a.out/'WallDisplayTransformGapCore.v1.sqlite3');db.execute('CREATE TABLE placement(npc TEXT,ordinal INTEGER,item_id INTEGER,layer INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO placement VALUES(?,?,?,?,?)',[(r['npc'],r['ordinal'],r['item_id'],r['layer'],json.dumps(r,ensure_ascii=False)) for r in results]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';db.close()
 print(json.dumps(report));print('PILOT_MASKS',json.dumps([{k:v for k,v in r.items() if k!='display_binding'} for r in pilots],ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('rooms','trans','binding','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
