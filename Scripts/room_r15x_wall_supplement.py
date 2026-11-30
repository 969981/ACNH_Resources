#!/usr/bin/env python3
"""Prepare the 22 exact-path wall identities left outside R15X batch12.
This is a source extraction plan, not a shader/material acceptance claim.
"""
import argparse,hashlib,json
from pathlib import Path
WALLS = (
    'RoomSpWallMonitor00','RoomTexWallFactory00','RoomTexWallRattan00',
    'RoomTexWallPegboard02','RoomTexWallGeek00','RoomTexWallSkyscraper00',
    'RoomSpWallServer00','RoomTexWallDiner00','RoomTexWallMushForest00',
    'RoomTexWallKitty00','RoomTexWallPurin00','RoomTexWallKikilala00',
    'RoomTexWallCinnamon00','RoomTexWallMymelody00','RoomTexWallKeroppi00',
    'RoomTexWallManor00','RoomTexWallPegboard03','RoomTexWallStucco04',
    'RoomSpWallLabo00','RoomSpWallSF00','RoomTexWallTile00','RoomSpWallSplatoon00',
)
def main(paths,out):
    out.mkdir(parents=True,exist_ok=True)
    data=json.loads(paths.read_text())
    surfaces=sorted([r for r in data if r['role']=='surface' and r['kind']=='wall' and r['model'] in WALLS],key=lambda r:r['item_id'])
    assert len(surfaces)==len(WALLS)==22 and {r['model'] for r in surfaces}==set(WALLS)
    assert all(r['status']=='exact_base' and r['base_sources'] for r in surfaces)
    selected={p['path']:p for r in surfaces for p in r['base_sources']+r['variant_candidates']}
    batch=dict(targets=[],surfaces=surfaces,clock_candidates=[],selected_paths=sorted(selected.values(),key=lambda r:r['path']),planning_only=True,runtime_verified=False)
    (out/'surface_supplement.json').write_text(json.dumps(batch,ensure_ascii=False,indent=2)+'\n')
    (out/'selected_paths.txt').write_text(''.join('/'+p+'\n' for p in sorted(selected)))
    print(json.dumps(dict(surface_identities=len(surfaces),source_paths=len(selected),source_catalog_sha256=hashlib.sha256(paths.read_bytes()).hexdigest(),runtime_verified=False)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--paths',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();main(a.paths,a.out)
