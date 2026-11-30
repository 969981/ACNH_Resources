#!/usr/bin/env python3
"""Pixel and camera checks for controlled UV comparison."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
def run(root):
    m=json.loads((root/"render-manifest.json").read_text())
    assert m["schema"]=="acnh303-babybed-mix2-render-v1" and m["resolution"]==[1024,1024]
    rows={};results=[];sheet=Image.new("RGB",(1024,2160),(235,235,235));draw=ImageDraw.Draw(sheet)
    pairs=[(0,0),(7,6)];views=["front","rear"]
    for r in m["records"]:
        key=(r["body"],r["fabric"],r["mode"],r["view"]);assert key not in rows
        p=root/r["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==r["file_sha256"]
        with Image.open(p) as im:
            assert im.size==(1024,1024) and im.mode=="RGBA"
            a=np.asarray(im).copy()
        alpha=a[:,:,3];ys,xs=np.where(alpha>0)
        assert len(xs)>0 and np.count_nonzero(alpha>127)>1024*1024*.05 and np.any(alpha==0)
        assert min(xs.min(),ys.min(),1023-xs.max(),1023-ys.max())>=32
        rows[key]=(r,a)
        x=key[2]*512;y=(pairs.index(key[:2])*2+views.index(key[3]))*540
        thumb=Image.fromarray(a).resize((512,512),Image.Resampling.LANCZOS)
        sheet.paste(thumb,(x,y+24),thumb);draw.text((x+8,y+6),f"B{key[0]} F{key[1]} Mix2R{key[2]} {key[3]}",fill=(20,20,20))
    assert set(rows)=={(b,f,u,v) for b,f in pairs for u in (0,1) for v in views}
    for body,fabric in pairs:
        for view in views:
            r,a=rows[body,fabric,0,view];q,b=rows[body,fabric,1,view]
            assert all(r[k]==q[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale","projected_span"))
            assert r["source_glb_sha256"]==q["source_glb_sha256"] and r["float_sha256"]==q["float_sha256"]
            assert not r["material_graph_modified"] and q["material_graph_modified"] and q["mix2_candidate"]["float_roundtrip"] and q["mix2_candidate"]["mix2_uv"]=="UVMap"
            am,bm=a[:,:,3]>127,b[:,:,3]>127;common=am&bm
            iou=float(common.sum()/(am|bm).sum());assert iou>=.99
            d=np.abs(a[:,:,:3].astype(np.int16)-b[:,:,:3].astype(np.int16))
            dd=d[common];changed=int(np.count_nonzero(np.any(dd!=0,axis=1)))
            row={"body":body,"fabric":fabric,"view":view,"opaque_baseline":int(am.sum()),"opaque_candidate":int(bm.sum()),
                 "mask_iou":iou,"rgb_changed_pixels":changed,"rgb_changed_fraction":changed/int(common.sum()),
                 "rgb_mae":float(dd.mean()),"rgb_max_error":int(dd.max()),
                 "candidate_nodes":q["mix2_candidate"]}
            results.append(row);print("BABYBED_MIX2_RENDER_COMPARISON "+json.dumps(row,separators=(",",":")))
            heat=np.zeros_like(a);heat[:,:,:3]=np.minimum(d*4,255).astype(np.uint8);heat[:,:,3]=np.where(common,255,0)
            Image.fromarray(heat).save(root/f"b{body}_f{fabric}_{view}_uv_diff_x4.png")
    sheet.save(root/"contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-babybed-mix2-render-comparison-v1","comparisons":results,
      "render_count":8,"native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);run(p.parse_args().root)
