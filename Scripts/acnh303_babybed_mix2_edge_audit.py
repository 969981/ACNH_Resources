#!/usr/bin/env python3
"""Audit actual rendered edge diagnostics without assigning a physical lobe."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
def run(root):
    m=json.loads((root/"render-manifest.json").read_text())
    assert m["schema"]=="acnh303-babybed-mix2-edge-render-v1" and m["resolution"]==[1024,1024]
    modes=("mask","dot","g","edge_full","edge_simple");views=("front","rear")
    rows={};sheet=Image.new("RGB",(5*256,2*280),(230,230,230));draw=ImageDraw.Draw(sheet)
    for r in m["records"]:
        key=r["view"],r["mode"];assert key not in rows and r["mix2_candidate"]["float_roundtrip"]
        p=root/r["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==r["file_sha256"]
        with Image.open(p) as im:
            assert im.mode=="RGBA" and im.size==(1024,1024)
            arr=np.asarray(im).copy();thumb=im.resize((256,256),Image.Resampling.LANCZOS)
        rows[key]=(r,arr)
        x=modes.index(key[1])*256;y=views.index(key[0])*280
        sheet.paste(thumb,(x,y+24),thumb);draw.text((x+8,y+5),key[0]+" "+key[1],fill=(20,20,20))
    assert set(rows)=={(v,k) for v in views for k in modes}
    reports=[]
    for view in views:
        ref,mask=rows[view,"mask"];inside=(mask[:,:,0]>=250)&(mask[:,:,3]>250)
        assert inside.sum()>100
        opaque=mask[:,:,3]>127
        for mode in modes:
            r,a=rows[view,mode]
            assert all(r[k]==ref[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale","projected_span","source_glb_sha256","float_sha256"))
            assert np.array_equal(a[:,:,3]>127,opaque),"silhouette"
        full=rows[view,"edge_full"][1];simple=rows[view,"edge_simple"][1]
        d=np.abs(full[:,:,:3].astype(np.int16)-simple[:,:,:3].astype(np.int16))
        assert d[inside].max()<=1,"width=1 formula image disagreement"
        # PNG is Standard display transformed, so report encoded intensity,
        # not an inferred linear-space GPU scalar.
        values=full[:,:,0][inside];g=rows[view,"g"][1][:,:,0][inside];dot=rows[view,"dot"][1][:,:,0][inside]
        row={"view":view,"fabric_interior_pixels":int(inside.sum()),"edge_positive_pixels":int((values>0).sum()),
            "edge_positive_fraction":float((values>0).mean()),"edge_display_max":int(values.max()),
            "edge_display_mean":float(values.mean()),"g_display_range":[int(g.min()),int(g.max())],
            "dot_display_range":[int(dot.min()),int(dot.max())],"full_simple_rgb_max_difference":int(d[inside].max()),
            "full_simple_rgb_changed_pixels":int(np.any(d[inside]!=0,axis=1).sum()),"native_runtime_verified":False}
        reports.append(row);print("BABYBED_EDGE_DIAGNOSTIC "+json.dumps(row,separators=(",",":")))
    sheet.save(root/"contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-babybed-mix2-edge-diagnostic-v1","render_count":10,
      "reports":reports,"native_runtime_verified":False,"production_render_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);run(p.parse_args().root)
