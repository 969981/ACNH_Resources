#!/usr/bin/env python3
"""Controlled normal precision comparison. Pixel changes do not prove native fidelity."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

def sha(b):return hashlib.sha256(b).hexdigest()
def run(root):
    m=json.loads((root/"render-manifest.json").read_text("utf-8"))
    assert m["schema"]=="acnh303-parasol-v53-normal-hd-preview-v1" and m["resolution"]==[1024,1024]
    modes=("legacy_normal","float_normal")
    views=("front","rear")
    rows={};results=[]
    sheet=Image.new("RGB",(1024,2160),(235,235,235));draw=ImageDraw.Draw(sheet)
    for r in m["records"]:
        key=(r["body"],r["mode"],r["view"]);assert key not in rows
        p=root/r["file"];assert sha(p.read_bytes())==r["file_sha256"]
        with Image.open(p) as im:
            assert im.size==(1024,1024) and im.mode=="RGBA"
            a=np.asarray(im).copy()
        alpha=a[:,:,3];ys,xs=np.where(alpha>0)
        assert len(xs)>0 and np.count_nonzero(alpha>127)>1024*1024*.05 and np.any(alpha==0)
        margins=[int(xs.min()),int(ys.min()),1023-int(xs.max()),1023-int(ys.max())]
        assert min(margins)>=32 and not r["material_graph_modified"]
        rows[key]=(r,a)
        x=modes.index(key[1])*512;y=(key[0]*2+views.index(key[2]))*540
        thumb=Image.fromarray(a).resize((512,512),Image.Resampling.LANCZOS)
        sheet.paste(thumb,(x,y+24),thumb)
        draw.text((x+8,y+6),f"Body{key[0]} {key[2]} {key[1]}",fill=(20,20,20))
    assert set(rows)=={(b,m,v) for b in (0,1) for m in modes for v in views}
    for body in (0,1):
        for view in views:
            (r,a),(q,b)=(rows[(body,mode,view)] for mode in modes)
            assert all(r[k]==q[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale","projected_span"))
            am,bm=a[:,:,3]>127,b[:,:,3]>127
            common=am&bm
            iou=float(common.sum()/(am|bm).sum());assert iou>=.99
            diff=np.abs(a[:,:,:3].astype(np.int16)-b[:,:,:3].astype(np.int16))
            d=diff[common]
            count=int(np.count_nonzero(np.any(d!=0,axis=1)))
            row={"body":body,"view":view,"opaque_legacy":int(am.sum()),"opaque_float_normal":int(bm.sum()),
                 "mask_iou":iou,"alpha_equal":bool(np.array_equal(a[:,:,3],b[:,:,3])),
                 "rgba_equal":bool(np.array_equal(a,b)),"common_opaque_pixels":int(common.sum()),
                 "rgb_changed_shared":count,"rgb_changed_fraction":float(count/common.sum()),
                 "rgb_mae":float(d.mean()),"rgb_max_error":int(d.max()),
                 "mean_signed_rgb_delta_float_minus_legacy":(b[:,:,:3][common].astype(np.float64)-a[:,:,:3][common]).mean(axis=0).tolist(),
                 "imported_graph_equal":r["imported_material_graphs"]==q["imported_material_graphs"],
                 "material_graphs_legacy":r["imported_material_graphs"],"material_graphs_float_normal":q["imported_material_graphs"]}
            row["normal_images_legacy"]=r["normal_images"]
            row["normal_images_float"]=q["normal_images"]
            assert all(r["normal_images"][k]["size"]==q["normal_images"][k]["size"] for k in r["normal_images"])
            row["rgb_p95_abs_error"]=float(np.percentile(d,95))
            row["rgb_pixels_abs_error_gt2"]=int(np.count_nonzero(np.any(d>2,axis=1)))
            results.append(row)
            print("PARASOL_V53_NORMAL_COMPARISON "+json.dumps({k:v for k,v in row.items() if not k.startswith("material_graphs")},separators=(",",":")))
            heat=np.zeros((1024,1024,4),np.uint8)
            heat[:,:,:3]=np.minimum(diff*8,255).astype(np.uint8)
            heat[:,:,3]=np.where(common,255,0)
            Image.fromarray(heat).save(root/f"body{body}_{view}_normal_diff_x8.png")
    sheet.save(root/"contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-parasol-v53-normal-comparison-v1","comparisons":results,
         "render_count":8,"preview_passed":True,"native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False},indent=2)+"\n","utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);run(p.parse_args().root)
