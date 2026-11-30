#!/usr/bin/env python3
"""R12 verify PBC record layout and horizontal room coordinates from pinned evidence."""
import argparse,collections,hashlib,json,re,struct,zipfile
from pathlib import Path
def load(p,digest):
 assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
 z=zipfile.ZipFile(p);assert z.testzip() is None;return z
def run(surface,placement,out):
 out.mkdir(parents=True,exist_ok=True)
 pbc=[]
 with load(surface,'c189c6c43dbef53fbef0bff224b572dccdad5e40bbcaafcff4eb795d61f40f52') as z:
  floors={r['name']:r for r in json.loads(z.read('floor_planes.json'))}
  furniture={r['name']:r for r in json.loads(z.read('furniture_planes.json'))}
  inventory={r['name']:r for r in json.loads(z.read('pbc_inventory.json'))}
  for name in sorted(z.namelist()):
   m=re.fullmatch(r'(RoomMdlFloor(\d+)x(\d+))_pbc_1\.bin',name)
   if not m:continue
   stem,w,d=m[1],int(m[2]),int(m[3]);b=z.read(name)
   assert hashlib.sha256(b).hexdigest()==inventory[stem+'_pbc']['leaves'][0]['sha256']
   magic,nx,nz,ox,oz=struct.unpack_from('<4sIIii',b)
   assert (magic,nx,nz,ox,oz)==(b'pbc\0',2*w,2*d,-w,-d)
   assert len(b)==20+52*nx*nz
   counts=collections.Counter(b[i:i+52].hex() for i in range(20,len(b),52))
   assert counts=={(bytes(48)+bytes([13])*4).hex():nx*nz}
   bounds=[ox*5,oz*5,(ox+nx)*5,(oz+nz)*5]
   assert any([p['bounds'][0][0],p['bounds'][0][2],p['bounds'][1][0],p['bounds'][1][2]]==bounds and p['y']==0 for p in floors[stem]['exact_label_plane_candidates'])
   pbc.append(dict(name=stem,grid=[nx,nz],origin=[ox,oz],cells=nx*nz,bytes=len(b),local_bounds_xz=bounds,record_hex=next(iter(counts)),field_semantics_verified=False))
 assert len(pbc)==16 and sum(r['cells'] for r in pbc)==3136
 with load(placement,'3ef1a7ac373023e79b5912ea81692abba1cbe081bc712243bc5fdeca7d59c1dc') as z:
  rows=json.loads(z.read('room_placement_evidence.json'));support=json.loads(z.read('support_candidates.json'))
 byroom=collections.defaultdict(list);candidate=[]
 for r in rows:
  if r['layer'] not in (0,1,6):continue
  w,d=r['width_half_units'],r['depth_or_height_half_units']
  if r['native_rotation_code']%2:w,d=d,w
  x,z=r['unit_x'],r['unit_z'];assert 26<=x<x+w<=38 and 26<=z<z+d<=38
  byroom[r['label']].append((x,z,x+w,z+d))
  candidate.append(dict(villager_id=r['villager_id'],label=r['label'],ordinal=r['ordinal'],item_id=r['item_id'],layer=r['layer'],rotation_code=r['native_rotation_code'],local_bounds_candidate=[(x-32)*5,(z-32)*5,(x+w-32)*5,(z+d-32)*5],runtime_verified=False))
 assert len(candidate)==5395 and len(byroom)==417
 full=sum((min(x[0] for x in rr),min(x[1] for x in rr),max(x[2] for x in rr),max(x[3] for x in rr))==(26,26,38,38) for rr in byroom.values())
 assert full==412 and len(support)==852 and all(len(r['modes']['corner'])==1 and r['modes']['corner'][0]['child_coverage']==1 for r in support)
 pilot=[]
 for r in support:
  if r['label'] not in ('cat23','squ17','ant00'):continue
  p=r['modes']['corner'][0];m=furniture[p['model_name']]
  planes=[dict(node=mesh['node'],**pl) for mesh in m['mesh_planes'] for pl in mesh['planes'] if pl['y']>0 and pl['area_xz']>5]
  pilot.append(dict(label=r['label'],ordinal=r['ordinal'],item_id=r['item_id'],parent=p,plane_candidates=planes,native_height=None))
 assert len(pilot)==13
 summary=dict(pbc_files=16,pbc_cells=3136,pbc_header_bytes=20,pbc_record_bytes=52,uniform_record=True,visual_floor_bounds_matches=16,room_count=417,horizontal_placements=len(candidate),full_6x6_envelope_rooms=full,wall_placements=len(rows)-len(candidate),support_full_footprint=852,pilot_support_placements=len(pilot),pilot_support_distinct_parents=len({p['parent']['model_name'] for p in pilot}),runtime_verified=False)
 for name,data in [('summary.json',summary),('pbc_grid.json',pbc),('horizontal_placement_candidates.json',candidate),('pilot_support_planes.json',pilot)]:
  (out/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 print(json.dumps(summary))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--surface',type=Path,required=True);p.add_argument('--placement',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.surface,a.placement,a.out)
