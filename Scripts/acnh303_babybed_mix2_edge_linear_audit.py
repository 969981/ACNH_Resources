#!/usr/bin/env python3
"""Audit undithered scene-linear Float32 EXR diagnostics; no PBR lobe assignment."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
import OpenEXR,Imath
def read_exr(path):
    f=OpenEXR.InputFile(str(path))
    try:
        h=f.header();d=h["dataWindow"];w=d.max.x-d.min.x+1;hh=d.max.y-d.min.y+1
        assert (w,hh)==(1024,1024)
        pt=Imath.PixelType(Imath.PixelType.FLOAT)
        assert all(h["channels"][k].type==pt for k in "RGBA"),"not Float32 RGBA"
        data=np.stack([np.frombuffer(f.channel(k,pt),dtype=np.float32).reshape(hh,w) for k in "RGBA"],axis=-1)
        assert np.isfinite(data).all(),"nonfinite"
        return data
    finally:f.close()
def run(root):
    m=json.loads((root/"render-manifest.json").read_text())
    assert m["schema"]=="acnh303-babybed-mix2-edge-linear-render-v1"
    modes=("mask","dot","g","edge_full","edge_simple");views=("front","rear")
    rows={}
    for r in m["records"]:
        key=r["view"],r["mode"];assert key not in rows and r["mix2_candidate"]["float_roundtrip"]
        p=root/r["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==r["file_sha256"]
        rows[key]=r,read_exr(p)
    assert set(rows)=={(v,k) for v in views for k in modes}
    reports=[]
    for view in views:
        ref,mask=rows[view,"mask"];inside=(mask[:,:,0]>=.999)&(mask[:,:,3]>=.999)
        assert inside.sum()>100
        opaque=mask[:,:,3]>.5
        for mode in modes:
            r,x=rows[view,mode]
            assert all(r[k]==ref[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale","projected_span","source_glb_sha256","float_sha256"))
            assert np.array_equal(x[:,:,3]>.5,opaque),"silhouette"
        full=rows[view,"edge_full"][1][:,:,:3][inside]
        simple=rows[view,"edge_simple"][1][:,:,:3][inside]
        d=np.abs(full-simple)
        assert float(d.max())<=1e-5,"linear equivalent formula"
        values=full[:,0];g=rows[view,"g"][1][:,:,0][inside];dot=rows[view,"dot"][1][:,:,0][inside]
        assert float(values.min())>=-1e-6 and float(values.max())<=.31,"edge range"
        row={"view":view,"fabric_interior_pixels":int(inside.sum()),"edge_positive_pixels_gt_1e_6":int((values>1e-6).sum()),
            "edge_positive_fraction_gt_1e_6":float((values>1e-6).mean()),"edge_linear_min":float(values.min()),
            "edge_linear_max":float(values.max()),"edge_linear_mean":float(values.mean()),
            "g_linear_range":[float(g.min()),float(g.max())],"dot_linear_range":[float(dot.min()),float(dot.max())],
            "full_simple_max_abs_difference":float(d.max()),"full_simple_mean_abs_difference":float(d.mean()),
            "full_simple_changed_pixels_gt_1e_6":int(np.any(d>1e-6,axis=1).sum()),"native_runtime_verified":False}
        reports.append(row);print("BABYBED_EDGE_LINEAR "+json.dumps(row,separators=(",",":")))
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-babybed-mix2-edge-linear-diagnostic-v1",
        "render_count":10,"linear_float32":True,"reports":reports,"native_runtime_verified":False,"production_render_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);run(p.parse_args().root)
