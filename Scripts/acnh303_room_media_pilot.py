#!/usr/bin/env python3
"""Select exact source models for three native rooms, including their surface resources."""
import argparse,json,sqlite3,hashlib
from pathlib import Path
def run(db,out):
 assert hashlib.sha256(db.read_bytes()).hexdigest()=='c1bae9e45fd56659e8b7e0c2bbbdf9d0560b664d8e5688aed0127af642921882'
 with sqlite3.connect(db) as c:
  c.row_factory=sqlite3.Row
  placements=[dict(r) for r in c.execute("""SELECT v.label,r.role,r.ordinal,r.item_id,i.model_name,s.status FROM villager_room_item r JOIN villager_v2_profile v USING(villager_id) JOIN item i ON i.id=r.item_id JOIN room_item_model_status s ON s.item_id=r.item_id WHERE v.label IN ('cat23','squ17','ant00') AND r.role IN ('placement','wallpaper','flooring') ORDER BY v.label,r.role,r.ordinal""")]
  names={r['model_name'] for r in placements if r['status']=='exact_unique'}
  rows=[dict(zip(('name','path','blob'),r)) for r in c.execute("SELECT model_name,path,git_blob_sha FROM room_model_asset_candidate WHERE match_rule='exact_basename_stem' ORDER BY model_name,path") if r[0] in names]
 assert len(rows)==len(names)==len({r['name'] for r in rows})
 assert all(r['status'] in ('exact_unique','no_model_name') for r in placements)
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(rows,indent=2)+'\n')
 (out/'placements.json').write_text(json.dumps(placements,indent=2)+'\n')
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in rows))
 print('selected',len(rows),'placements',len(placements),'markers',sum(r['status']=='no_model_name' for r in placements))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.db,a.out)
