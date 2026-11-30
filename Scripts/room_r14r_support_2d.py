#!/usr/bin/env python3
"""R14R static 2D layout candidate SDK; never infer native tabletop Y."""
import argparse,csv,hashlib,json,zlib,collections,struct,math
from pathlib import Path
WALL_AXES={2:(1,0),3:(0,-1),4:(-1,0),5:(0,1)}
def wall_project(kind,x,z,origin_x,origin_z,min_x,min_z):
    """0153E900 horizontal projection only, caller supplies resolved origin/bounds."""
    ax,az=WALL_AXES[kind]
    return (x-origin_x)*ax+(z-origin_z)*az+5*(min_z if kind in (3,5) else min_x)
def wall_unproject(kind,u,origin_x,origin_z,min_x,min_z):
    """Mathematical inverse on fixed wall line; not a claim of native ABI."""
    ax,az=WALL_AXES[kind];d=u-5*(min_z if kind in (3,5) else min_x)
    return origin_x+ax*d,origin_z+az*d
def occupied(w,d,rot,rotation_mode):
    """01AFB7FC candidate, explicit caller-supplied rotation mode."""
    if rot not in range(4) or w<=0 or d<=0:raise ValueError("invalid grid")
    return (d,w) if rotation_mode!=1 and rot%2 else (w,d)
def support_rect(w,d,rot,kind,*,eligible,rotation_mode,size_enum=None,anchor=(0,0)):
    """01500520 branch transcription; all native selectors must be supplied.
    Inclusive half-cell bounds. None means rejected or unknown; no height.
    """
    if eligible is not True or kind not in range(1,7):return None
    ow,od=occupied(w,d,rot,rotation_mode);x,z=anchor
    if kind in (1,5):return (x,z,x+ow-1,z+od-1)
    if kind==6:
        return (x+1,z+1,x+2,z+2) if size_enum==2 else None
    sw,sd=(w//2,d) if kind in (2,3) else (w,d//2)
    if rot%2:sw,sd=sd,sw
    if sw<=0 or sd<=0:return None
    shift_x=(kind==2 and rot==2) or (kind==3 and rot==0) or (kind==4 and rot==1)
    shift_z=(kind==2 and rot==1) or (kind==3 and rot==3) or (kind==4 and rot==0)
    if shift_x:x+=sw
    if shift_z:z+=sd
    return x,z,x+sw-1,z+sd-1
def selftest():
    n=0
    for kind in WALL_AXES:
        for u in (-10,0,2.5,40,85):
            x,z=wall_unproject(kind,u,17,23,2,3)
            assert wall_project(kind,x,z,17,23,2,3)==u;n+=1
    expected={2:[(0,0,1,1),(0,2,1,3),(2,0,3,1),(0,0,1,1)],
              3:[(2,0,3,1),(0,0,1,1),(0,0,1,1),(0,2,1,3)],
              4:[(0,1,3,1),(1,0,1,3),(0,0,3,0),(0,0,0,3)]}
    for kind,rects in expected.items():
        for rot,rect in enumerate(rects):
            assert support_rect(4,2,rot,kind,eligible=True,rotation_mode=0)==rect;n+=1
    for kind in (1,5):
        for rot in range(4):
            w,d=occupied(4,2,rot,0)
            assert support_rect(4,2,rot,kind,eligible=True,rotation_mode=0)==(0,0,w-1,d-1);n+=1
    for rot in range(4):
        assert support_rect(4,4,rot,6,eligible=True,rotation_mode=0,size_enum=2)==(1,1,2,2);n+=1
        assert support_rect(4,4,rot,6,eligible=True,rotation_mode=0,size_enum=5) is None;n+=1
    assert support_rect(4,2,0,1,eligible=None,rotation_mode=0) is None;n+=1
    assert occupied(4,2,1,1)==(4,2);n+=1
    return n
def build(identity,sizes,out):
    data=json.loads(identity.read_text("utf8"))
    with sizes.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    assert len(rows)==28
    labels={}
    for r in rows:
        label=r["hash_87BF00E8"];crc=zlib.crc32(label.encode())
        assert crc not in labels
        labels[crc]=r
    assert len(data)==len({m["model"] for m in data})==110
    result=[]
    for m in data:
        row=dict(model=m["model"],item_id=None,itemparam_row=None,size_label=None,half_cells=None,occupancy_by_rotation=None,
                 support_type=None,rotation_mode=None,eligible=None,native_support_rect=None,native_support_height=None,runtime_verified=False)
        if len(m["items"])==1:
            i=m["items"][0];crc=int(i["csv_values"]["E06FB090"])
            assert int.from_bytes(bytes.fromhex(i["raw_fields"]["E06FB090"]),"little")==crc
            r=labels[crc];w=int(r["hash_16B8F524"]);d=int(r["hash_BCB13DAF"])
            row.update(item_id=i["id"],itemparam_row=i["row"],itemparam_row_sha256=i["sha256"],size_crc32=crc,size_label=r["hash_87BF00E8"],size_config_id=int(r["hash_54706054"]),size_config_row=int(r["_row_index"]),half_cells=[w,d],
                       occupancy_by_rotation=[list(occupied(w,d,k,0)) for k in range(4)],occupancy_status="static_candidate_assuming_rotation_mode_0")
        result.append(row)
    count=sum(x["item_id"] is not None for x in result)
    assert count==109
    summary=dict(models=len(result),identity_matched=count,static_size_matched=count,rotation_candidates=count*4,native_support_rect_verified=0,native_support_height_verified=0,tests=selftest(),size_distribution=dict(collections.Counter(x["size_label"] for x in result if x["size_label"])),runtime_verified=False)
    out.mkdir(parents=True,exist_ok=True)
    for name,obj in (("FurnitureSupportCore.2d-candidate.json",result),("report.json",summary)):
        (out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print(json.dumps(summary))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--selftest",action="store_true");p.add_argument("--identity",type=Path);p.add_argument("--sizes",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.selftest:print("R14R_SELFTEST",selftest())
    else:build(a.identity,a.sizes,a.out)
