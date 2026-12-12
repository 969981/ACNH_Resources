#!/usr/bin/env python3
"""Conditional room transforms; no runtime or scene-origin claims."""
import argparse, collections, hashlib, json, sqlite3
from pathlib import Path
PINS={
'VillagerRoomCore.v2-static.json':'aae7ba7c12c8e0e6b0ff9e8524bfb23ba3c5e9e1d873d011c402bc80c1de6bcb',
'FurniturePlacementCore.v1.json':'9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2',
'UpperFurnitureHeightCandidates.v2.json':'dea1eef73e51a5ea52825ef9c25712fb18d2bebed7e1c90ecebf6b2bd3a8817e',
'wall_actor_center_candidates.json':'891359b115cefb7ff50bae58195ef91e41a89dab36427606d7b64a9716e32e8d',
'native_windows.json':'3f9b3f912322cf9d1eba9bc156033e11daf32c9f2181a0de1db2410d8b86be88'}
def load(p):
    b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==PINS[p.name],p;return json.loads(b)
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf8')
def main(inputs,out):
    out.mkdir(parents=True,exist_ok=True)
    rooms,catalog,upper,walls,native=[load(inputs/n) for n in PINS]
    def index(rows,key):
        d={key(r):r for r in rows};assert len(d)==len(rows);return d
    byid=index(catalog,lambda r:r['item_id']);key=lambda r:(r['npc'],r['ordinal'])
    u=index(upper,key);w=index(walls,key)
    assert (len(rooms),len(byid),len(u),len(w))==(417,11178,852,608)
    ins={r['va']:r['instruction'] for a in native.values() for r in a['rows']}
    checks={'0x153b0c0':'bl #0x1470a84','0x153b118':'fmov s2, #0.50000000','0x153b12c':'bl #0x93a950','0x153b144':'stur s0, [x29, #-8]','0x153b1a4':'tbz w9, #3, #0x153b458','0x153b1ac':'cmp w9, #1','0x153b264':'bl #0x1a5033c','0x153b448':'fadd s0, s8, s0'}
    # Verify exact instruction text and semantics from accepted artifact.
    for a,v in checks.items():assert ins[a]==v,(a,ins[a],v)
    counts=collections.Counter();rows=[]
    for room in rooms:
        for p in room['placements']:
            k=key(p);layer=p['layer'];marker=p['is_room_marker'];c=byid[p['item_id']]
            q=dict(npc=k[0],ordinal=k[1],item_id=p['item_id'],model=p['model'],layer=layer,marker=marker,rotation=p['rotation'],anchor=[p['unit_x'],p['unit_z']],ordinary_profile=False,grid_center_xz=None,wall_local_uv=None,parent_item_id=None,parent_ordinal=None,parent_support_offset=None,base_height=None,native_xyz=None,runtime_verified=False)
            counts['records']+=1;counts['markers']+=int(marker)
            if layer in (0,1):
                x,z=q['anchor'];a,b=p['static_occupancy_v2'];q['grid_center_xz']=[5*(x+a/2),5*(z+b/2)]
                assert q['grid_center_xz']==[(5*x+5*(x+a-1)+5)/2,(5*z+5*(z+b-1)+5)/2]
                counts['grid_centers']+=1
                if not marker:
                    counts['entity_grid_centers']+=1
                    q['ordinary_profile']=bool(c['ordinary_instance_profile']['ordinary_profile'] and not(p['system_param']&0x3c) and p['additional_param']==0)
                    counts['ordinary_entities']+=int(q['ordinary_profile'])
                if layer==1:
                    h=u[k];assert h['item_id']==p['item_id'] and h['marker']==marker
                    q.update(parent_item_id=h['parent_item_id'],parent_ordinal=h['parent_ordinal'],parent_support_offset=h['parent_support_offset']['value'])
                    counts['upper_offsets']+=1
            elif 2<=layer<=5:
                h=w[k];assert h['item_id']==p['item_id']
                if h['conditional_actor_center'] is not None:
                    x,_,z=h['conditional_actor_center'];q['wall_local_uv']=[x,z];counts['wall_uv']+=1
            elif layer==6:counts['rug_pending']+=1
            else:raise ValueError(layer)
            rows.append(q)
    assert dict(counts)==dict(records=6003,markers=830,grid_centers=5229,entity_grid_centers=4419,ordinary_entities=4383,upper_offsets=852,wall_uv=538,rug_pending=166),counts
    assert len(index(rows,key))==6003
    dump(out/'FurnitureTransformCore.v1-conditional.json',rows)
    db=sqlite3.connect(out/'FurnitureTransformCore.v1-conditional.sqlite3');db.execute('CREATE TABLE transform(npc TEXT,ordinal INTEGER,layer INTEGER,item_id INTEGER,record_json TEXT,PRIMARY KEY(npc,ordinal))');db.executemany('INSERT INTO transform VALUES(?,?,?,?,?)',[(q['npc'],q['ordinal'],q['layer'],q['item_id'],json.dumps(q,separators=(',',':'))) for q in rows]);db.commit();assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';assert db.execute('SELECT COUNT(*) FROM transform').fetchone()[0]==6003;db.close()
    pilots={npc:[q for q in rows if q['npc']==npc] for npc in ('ant00','cat23','squ17')};dump(out/'pilot_transforms.json',pilots)
    report=dict(counts,rooms=417,native_instruction_checks=len(checks),native_xyz_verified=0,pilots={n:dict(records=len(v),grid_centers=sum(q['grid_center_xz'] is not None for q in v),upper_offsets=sum(q['parent_support_offset'] is not None for q in v),wall_uv=sum(q['wall_local_uv'] is not None for q in v),markers=sum(q['marker'] for q in v)) for n,v in pilots.items()});dump(out/'report.json',report);print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.inputs,a.out)
