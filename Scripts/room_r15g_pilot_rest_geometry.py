#!/usr/bin/env python3
"""Reproduce the R15G static rest-pose geometry using the R14J native decoder."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
import trimesh
from room_r14j_skin_recovery import decode
PINS={"asset_evidence.json":"60cde00c31d16dd4dc34008b575dfa16dc4139aa6e3f067dee4fceebe0c72d5b","asset_inventory.json":"cf50f5d3e39c270e4f5031bea210cadd3df5c123e13b22dd56f6c016ce416909","pilot_rooms.json":"d37583c54a9348b07085df50a832189befebdff298b245118f43f80658bb480f"}
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):
    b=p.read_bytes();assert sha(b)==PINS[p.name];return json.loads(b)
def main(inp,out):
    out.mkdir(parents=True,exist_ok=True);dest=out/"glb";dest.mkdir(exist_ok=True)
    assets,inv,pilots=[load(inp/n) for n in PINS];rows=[]
    for r in inv:
        if r["kind"]!="placement":continue
        n=r["model"];row=dict(model=n,status="unavailable",runtime_verified=False);rows.append(row)
        leaves=[m for a in assets if a["model"]==n and a["role"]=="base" for m in a["leaves"] if m["format"]=="bfres" and "skeleton" in m]
        if len(leaves)!=1:row["reason"]="no_unique_bfres_skeleton";continue
        m=leaves[0];b=(inp/"raw"/m["file"]).read_bytes()
        assert sha(b)==m["sha256"]==m["skeleton"]["fres_sha256"]
        sc,rs,resid=decode(b,m["skeleton"])
        p=dest/(n+".glb");p.write_bytes(sc.export(file_type="glb"))
        re=trimesh.load(p,force="scene",process=False)
        assert sum(len(g.faces) for g in re.geometry.values())==sum(s["triangles"] for s in rs) and np.max(abs(sc.bounds-re.bounds))<1e-5
        row.update(status="neutral_rest_glb_validated",shapes=rs,inverse_rest_max_error=resid,source_sha256=sha(b),glb_sha256=sha(p.read_bytes()))
    ready={r["model"] for r in rows if r["status"]=="neutral_rest_glb_validated"};shapes=[s for r in rows for s in r.get("shapes",[])]
    assert len(rows)==41 and len(ready)==40 and len(shapes)==58 and sum(s["triangles"] for s in shapes)==51066
    assert [r["model"] for r in rows if r["model"] not in ready]==["FtrOfficeClock"]
    report=dict(targets=len(rows),models=len(ready),meshes=len(shapes),triangles=sum(s["triangles"] for s in shapes),max_bbox_error=max(s["native_bbox_max_abs_error"] for s in shapes),pilots={p["npc"]:dict(total=len(p["placements"]),ready=sum(r["model"] in ready for r in p["placements"])) for p in pilots},runtime_verified=False,material_status="neutral_only")
    for n,o in (("geometry.json",rows),("report.json",report)):(out/n).write_text(json.dumps(o,indent=2)+"\n")
    print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--inputs",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.inputs,a.out)
