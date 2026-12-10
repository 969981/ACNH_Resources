#!/usr/bin/env python3
"""R15B: full original ItemParam height catalog; no world-Y claims."""
import argparse,csv,hashlib,json,math,sqlite3,struct,collections
from pathlib import Path
PINS={"ItemParam.bcsv":"9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609","ItemParam.csv":"ff4637555a07a649070b19677b3c633c853d3ada7c784bb4de4cf35ca5ba26f0","FurniturePlacementCore.v1.json":"9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2","VillagerRoomCore.v2-static.json":"aae7ba7c12c8e0e6b0ff9e8524bfb23ba3c5e9e1d873d011c402bc80c1de6bcb","support_item_identity.json":"507fd42b88a1eb89cbd5a8d6678cdf05caad86012c0fd85b96158cb624cf4808"}
FIELDS={"extent_param":("C187C516",44),"support_offset_param":("B662662C",244)}
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):
    b=p.read_bytes();assert sha(b)==PINS[p.name],p;return b
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
def decode(b):
    assert len(b)==4
    f=struct.unpack("<f",b)[0]
    return {"raw_hex":b.hex(),"value":f if math.isfinite(f) else None,"status":"nonfinite" if not math.isfinite(f) else "positive" if f>0 else "zero" if f==0 else "negative"}
def main(root,catpath,roompath,identity,out):
    out.mkdir(parents=True,exist_ok=True)
    raw=load(root/"e10617820db06889e1638499478da0de_NCA/1/Bcsv/ItemParam.bcsv")
    p=root/"UnPack/1/Bcsv/ItemParam.csv";load(p)
    with p.open(encoding="utf-8-sig",newline="") as f:params=list(csv.DictReader(f))
    cat=json.loads(load(catpath));rooms=json.loads(load(roompath));pilot=json.loads(load(identity))
    assert len(params)==len(cat)==11178 and len(rooms)==417
    byid={};status=collections.Counter()
    for n,(r,c) in enumerate(zip(params,cat)):
        o=int(r["_row_offset_raw"]);d=raw[o:o+548];ident=int(r["hash_54706054"])
        assert len(d)==548 and sha(d)==c["itemparam_sha256"] and ident==c["item_id"] and n==c["itemparam_row"]==int(r["_row_index"])
        fields={}
        for name,(h,off) in FIELDS.items():
            b=d[off:off+4];assert int.from_bytes(b,"little")==int(r["hash_"+h])
            fields[name]=decode(b);status[name+":"+fields[name]["status"]]+=1
        assert ident not in byid
        byid[ident]={"item_id":ident,"model":c["model"],"itemparam_row":n,"itemparam_sha256":sha(d),"place_enum":c["place_enum"],"place_label":c["place_label"],"parameters":fields,"native_world_y":None,"runtime_verified":False}
    for m in pilot:
        if len(m["items"])!=1:continue
        i=m["items"][0];q=byid[i["id"]];assert i["sha256"]==q["itemparam_sha256"]
        for name,(h,_) in FIELDS.items():assert q["parameters"][name]["raw_hex"]==i["raw_fields"][h]
    assert sum(len(m["items"])==1 for m in pilot)==109
    support=[q for q in byid.values() if 1<=q["place_enum"]<=6];assert len(support)==406
    placements=[];parents=set();roomids=set();markers=0
    for room in rooms:
        pp={p["ordinal"]:p for p in room["placements"]}
        for p in pp.values():
            if p["layer"]!=1:continue
            hits=p["parent_candidates_v2"];assert len(hits)==1
            parent=pp[hits[0]];q=byid[parent["item_id"]]
            assert 1<=q["place_enum"]<=6
            parents.add(q["item_id"]);roomids.add(room["npc"]);markers+=int(p["is_room_marker"])
            placements.append({"npc":room["npc"],"ordinal":p["ordinal"],"item_id":p["item_id"],"parent_ordinal":hits[0],"parent_item_id":q["item_id"],"parent_model":q["model"],"parent_support_offset":q["parameters"]["support_offset_param"],"marker":p["is_room_marker"],"native_world_y":None,"runtime_verified":False})
    assert (len(placements),len(parents),len(roomids),markers)==(852,110,354,14)
    patch=byid[13627];assert patch["model"]=="FtrPatchworkTableL" and patch["itemparam_row"]==10216
    dump(out/"ItemHeightParameters.v1.json",list(byid.values()));dump(out/"FurnitureSupportHeightCore.v1-parameters.json",support);dump(out/"UpperFurnitureHeightCandidates.v2.json",placements)
    db=sqlite3.connect(out/"ItemHeightParameters.v1.sqlite3")
    db.execute("CREATE TABLE item_height(item_id INTEGER PRIMARY KEY,model TEXT,place_enum INTEGER,extent REAL,support_offset REAL,record_json TEXT NOT NULL)")
    db.executemany("INSERT INTO item_height VALUES(?,?,?,?,?,?)",[(q["item_id"],q["model"],q["place_enum"],q["parameters"]["extent_param"]["value"],q["parameters"]["support_offset_param"]["value"],json.dumps(q,separators=(",",":"))) for q in byid.values()]);db.commit()
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert db.execute("SELECT COUNT(*) FROM item_height").fetchone()[0]==11178
    db.close()
    report={"items":len(byid),"support_type_items":len(support),"upper":len(placements),"unique_parents":len(parents),"rooms_with_upper":len(roomids),"markers":markers,"pilot_row_matches":109,"field_status":dict(status),"patchwork_table":patch,"upper_positive_support_offsets":sum(p["parent_support_offset"]["status"]=="positive" for p in placements),"native_world_y_verified":0}
    dump(out/"report.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--catalog",type=Path,required=True);p.add_argument("--rooms",type=Path,required=True);p.add_argument("--identity",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root,a.catalog,a.rooms,a.identity,a.out)
