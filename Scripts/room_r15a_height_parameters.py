#!/usr/bin/env python3
"""R15A: extract original height parameters and join upper placements.
Parameter evidence is not live Actor world Y; preserve that distinction.
"""
import argparse, collections, hashlib, json, math, struct
from pathlib import Path
PINS={"support_item_identity.json":"507fd42b88a1eb89cbd5a8d6678cdf05caad86012c0fd85b96158cb624cf4808","VillagerRoomCore.v2-static.json":"aae7ba7c12c8e0e6b0ff9e8524bfb23ba3c5e9e1d873d011c402bc80c1de6bcb"}
FIELDS={"extent_param":"C187C516","support_offset_param":"B662662C"}
def load(p):
    b=p.read_bytes()
    assert hashlib.sha256(b).hexdigest()==PINS[p.name],p
    return json.loads(b)
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def decode(i,key):
    b=bytes.fromhex(i["raw_fields"][key])
    assert len(b)==4 and int.from_bytes(b,"little")==int(i["csv_values"][key])
    v=struct.unpack("<f",b)[0]
    assert math.isfinite(v) and v>0
    return {"raw_hex":b.hex(),"value":v}
def main(identity,rooms,out):
    out.mkdir(parents=True,exist_ok=True)
    models=[];byid={}
    for r in load(identity):
        q={"model":r["model"],"item_id":None,"parameters":None,"native_support_height_verified":False}
        if len(r["items"])==1:
            i=r["items"][0];q.update(item_id=i["id"],row_sha256=i["sha256"],parameters={k:decode(i,f) for k,f in FIELDS.items()})
            assert i["id"] not in byid
            byid[i["id"]]=q
        models.append(q)
    assert len(models)==110 and len(byid)==109
    placements=[];counts=collections.Counter()
    for room in load(rooms):
        pp={p["ordinal"]:p for p in room["placements"]}
        for p in pp.values():
            if p["layer"]!=1:continue
            hits=p["parent_candidates_v2"];assert len(hits)==1
            parent=pp[hits[0]];match=byid.get(parent["item_id"]);marker=p["is_room_marker"]
            q={"npc":room["npc"],"ordinal":p["ordinal"],"item_id":p["item_id"],"parent_ordinal":hits[0],"parent_item_id":parent["item_id"],"parent_model":parent["model"],"marker":marker,"parent_support_offset_param":match["parameters"]["support_offset_param"]["value"] if match else None,"native_world_y":None,"runtime_verified":False}
            placements.append(q);counts["upper"]+=1;counts["marker"]+=int(marker)
            counts["joined"]+=int(match is not None);counts["joined_nonmarker"]+=int(match is not None and not marker)
    assert (counts["upper"],counts["marker"],counts["joined"],counts["joined_nonmarker"])==(852,14,851,837)
    missing=[p for p in placements if p["parent_support_offset_param"] is None]
    assert len(missing)==1 and missing[0]["parent_item_id"]==13627
    save(out/"FurnitureHeightParameters.v1.json",models);save(out/"UpperFurnitureHeightCandidates.v1.json",placements)
    report={"models":110,"parameter_models":109,"upper":852,"joined":851,"joined_nonmarker":837,"missing":missing,"native_world_y_verified":0,"runtime_verified":False}
    save(out/"report.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--identity",type=Path,required=True);p.add_argument("--rooms",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.identity,a.rooms,a.out)
