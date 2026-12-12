#!/usr/bin/env python3
"""R14V: static upper-parent closure, explicit marker semantics, parametric wall transforms."""
import argparse,collections,hashlib,json,sqlite3,struct,html
from pathlib import Path
from room_r14r_support_2d import occupied,support_rect
from room_r14t_placement_core import wall_origin
PINS={"VillagerRoomCore.v1.json":"8fc4cbe981a4fc455f7c6614ab447c8bd02ff5a1de18945e1e5fe797378f084a","FurniturePlacementCore.v1.json":"9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2","windows.json":"35b51c2248038ef1af5d49827c39b4f8db0b2c35d626791a312fddbcd6abb488"}
AXES={2:(1,0),3:(0,-1),4:(-1,0),5:(0,1)}
def read(p):
    b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==PINS[p.name],p
    return json.loads(b)
def f32(v):return struct.unpack("<f",struct.pack("<f",v))[0]
def wall_forward(t,u,v,bounds,wall_min_z):
    """0153E6B0 from actual S0/S1/S2 return registers. Scene inputs explicit."""
    ox,oy,oz=wall_origin(t,bounds);a,b=AXES[t];m=bounds[1] if t in (3,5) else bounds[0]
    d=f32(f32(u)-f32(m*5));e=f32(f32(v)-f32(wall_min_z*5))
    return [f32(ox+a*d),f32(oy-e),f32(oz+b*d)]
def wall_inverse(t,x,y,z,bounds,wall_min_z):
    """0153E900 returns S0 horizontal, S1 zero, S2 vertical coordinate."""
    ox,oy,oz=wall_origin(t,bounds);a,b=AXES[t];m=bounds[1] if t in (3,5) else bounds[0]
    return [f32(f32(a*f32(x-ox)+b*f32(z-oz))+f32(m*5)),0.,f32(f32(oy-y)+f32(wall_min_z*5))]
def audit_windows(data):
    w={i["va"]:i["instruction"] for x in data.values() for i in x["rows"]}
    expected={"0x153e798":"ldr s8, [x0, #0x14]","0x153e85c":"scvtf s0, s8","0x153e884":"fsub s0, s5, s0","0x153e8cc":"fadd s0, s2, s0","0x153e8d4":"fadd s1, s5, s1","0x153e8d8":"fadd s2, s3, s2","0x153ea14":"scvtf s9, s0","0x153eb0c":"fadd s2, s9, s1","0x153eb14":"movi d1, #0000000000000000"}
    for a,i in expected.items():assert w[a].strip()==i,(a,w[a])
    return len(expected)
def profile(p,c):
    flags=p["system_param"];kind=c["kind_enum"];t=c["place_enum"]
    # 01AE59B0, 01AE7550, 01AEE3B4, 01AFB8E8:
    # valid ordinary records; bits2/3/4/5 clear. Exclude special enum A4/A6.
    # In bit3=0 path either special predicate returns mode0 or ordinary floor mode0.
    if not c["ordinary_instance_profile"]["kind_can_ftr"] or flags&0x3c or kind in (164,166) or not 0<=t<=9:return None,None
    w,d=c["half_cells"];r=flags&3
    if min(w,d)<=0:return None,None
    wh=list(occupied(w,d,r,0));rect=support_rect(w,d,r,t,eligible=True,rotation_mode=0,size_enum=c["size_enum"],anchor=(p["unit_x"],p["unit_z"]))
    return wh,list(rect) if rect is not None else None
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")
def main(rooms_path,catalog_path,windows_path,out):
    out.mkdir(parents=True,exist_ok=True)
    rooms=read(rooms_path);catalog={x["item_id"]:x for x in read(catalog_path)};windows=read(windows_path)
    assert len(rooms)==417 and len(catalog)==11178
    ins=audit_windows(windows);tests=0
    for bounds in [(26,26,37,37),(24,28,39,35),(-5,-3,10,12)]:
        for base in (0,22,24):
            for t in AXES:
                for u,v in [(132.5,112.5),(157.5,122.5),(177.5,137.5),(-12.5,0)]:
                    world=wall_forward(t,u,v,bounds,base);q=wall_inverse(t,*world,bounds,base)
                    assert abs(q[0]-u)<.0001 and abs(q[2]-v)<.0001 and q[1]==0
                    tests+=1
    old=0;changed=[];new=[];walls=[];markers=[];upper=[];allrows=[];counts=collections.Counter()
    for room in rooms:
        pp=room["placements"];candidates={}
        for p in pp:
            c=catalog[p["item_id"]];kind=c["kind_enum"];p["kind_label"]=c["kind_label"]
            p["is_room_marker"]=kind==182;p["resolved_replacement_item_id"]=None
            p["native_actor_parent_verified"]=False;p["native_y"]=None
            if p["layer"] in (0,1):
                wh,rect=profile(p,c);p["static_occupancy_v2"]=wh;p["static_support_rect_v2"]=rect
                if p["layer"]==0 and rect and not p["is_room_marker"]:candidates[p["ordinal"]]=rect
            if p["is_room_marker"]:markers.append(p);counts["marker"]+=1
            if p["layer"] in AXES:
                p["wall_transform_input"]={"type":p["layer"],"u":p["unit_x"]*5+2.5,"v":p["unit_z"]*5+2.5,"input_source":"03456118 cell-center candidate; actor offsets unverified","room_bounds":None,"wall_grid_min_z":None,"native_xyz":None}
                walls.append(p)
            allrows.append(p)
        for p in pp:
            if p["layer"]!=1:continue
            wh=p["static_occupancy_v2"];x,z=p["unit_x"],p["unit_z"];hits=[]
            if wh:
                for j,(a,b,c,d) in candidates.items():
                    if a<=x and b<=z and x+wh[0]-1<=c and z+wh[1]-1<=d:hits.append(j)
            p["parent_candidates_v2"]=hits
            p["parent_relation_status"]="marker_reserved_footprint" if p["is_room_marker"] else "static_containment_only"
            if p["parent_candidates"]:
                old+=1
                if p["parent_candidates"]!=hits:changed.append((room["npc"],p["ordinal"]))
            else:new.append(dict(npc=room["npc"],ordinal=p["ordinal"],item_id=p["item_id"],model=p["model"],kind=p["kind_label"],marker=p["is_room_marker"],parent_candidates=hits,parent_model=pp[hits[0]]["model"] if len(hits)==1 else None))
            upper.append(p)
    assert len(allrows)==6003 and old==824 and not changed and len(new)==28
    assert len(upper)==852 and all(len(p["parent_candidates_v2"])==1 for p in upper)
    assert len(markers)==830 and len(walls)==608
    report=dict(villagers=len(rooms),placements=len(allrows),upper_records=len(upper),old_unique=old,new_unique=len(new),unique_static_parent=len(upper),changed_old=len(changed),
        upper_marker_records=sum(p["is_room_marker"] for p in upper),upper_entity_records=sum(not p["is_room_marker"] for p in upper),
        marker_count=len(markers),marker_by_layer=dict(collections.Counter(p["layer"] for p in markers)),marker_by_model=dict(collections.Counter(p["model"] for p in markers)),
        wall_records=len(walls),wall_marker_records=sum(p["is_room_marker"] for p in walls),wall_transform_instruction_checks=ins,wall_synthetic_roundtrip_checks=tests,
        wall_native_xyz_verified=0,native_support_height_verified=0,runtime_verified=False)
    save(out/"VillagerRoomCore.v2-static.json",rooms);save(out/"upper_new28.json",new);save(out/"wall_inputs.json",walls);save(out/"room_markers.json",markers);save(out/"report.json",report)
    db=sqlite3.connect(out/"VillagerRoomCore.v2-static.sqlite3")
    db.executescript("CREATE TABLE room(npc TEXT PRIMARY KEY,record_json TEXT NOT NULL);CREATE TABLE placement(npc TEXT NOT NULL,ordinal INTEGER NOT NULL,item_id INTEGER NOT NULL,layer INTEGER NOT NULL,marker INTEGER NOT NULL,parent_ordinal INTEGER,record_json TEXT NOT NULL,PRIMARY KEY(npc,ordinal),FOREIGN KEY(npc) REFERENCES room(npc));CREATE INDEX placement_layer ON placement(layer,marker);")
    for r in rooms:
        db.execute("INSERT INTO room VALUES(?,?)",(r["npc"],json.dumps(r,separators=(",",":"))))
        for p in r["placements"]:
            h=p.get("parent_candidates_v2",[]);db.execute("INSERT INTO placement VALUES(?,?,?,?,?,?,?)",(r["npc"],p["ordinal"],p["item_id"],p["layer"],int(p["is_room_marker"]),h[0] if len(h)==1 else None,json.dumps(p,separators=(",",":"))))
    db.commit();assert db.execute("pragma integrity_check").fetchone()[0]=="ok"
    assert db.execute("select count(*) from placement where parent_ordinal is not null").fetchone()[0]==852
    db.close();print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--rooms",type=Path,required=True);p.add_argument("--catalog",type=Path,required=True);p.add_argument("--windows",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.rooms,a.catalog,a.windows,a.out)
