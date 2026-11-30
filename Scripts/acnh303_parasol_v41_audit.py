#!/usr/bin/env python3
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
def run(current,prior):
    m=json.loads((current/"manifest.json").read_text());old=json.loads((prior/"render-manifest.json").read_text())
    rows=[]
    for r in m["records"]:
        b,v=r["body"],r["view"]
        orig=next(x for x in old["records"] if (x["body"],x["view"],x["version"])==(b,v,4))
        ref=next(x for x in old["import_probes"] if (x["body"],x["view"],x["mode"])==(b,v,"original_image_ge"))
        assert all(r[k]==orig[k] for k in ("bounds","camera_location","ortho_scale"))
        def load(root,x):
            p=root/x["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==x["file_sha256"]
            a=np.asarray(Image.open(p).convert("RGBA"));assert a.shape==(512,512,4);return a
        a,z,o=load(current,r),load(prior,ref),load(prior,orig)
        mask,refmask=a[:,:,3]>127,z[:,:,3]>127
        overlap=mask&refmask
        row={"body":b,"view":v,"opaque_pixels":int(mask.sum()),"prior_opaque_pixels":int((o[:,:,3]>127).sum()),
             "manual_threshold_pixels":int(refmask.sum()),"mask_iou":float(overlap.sum()/(mask|refmask).sum()),
             "rgba_equal":bool(np.array_equal(a,z)),"rgb_mae_shared":float(np.abs(a[:,:,:3].astype(np.int16)-z[:,:,:3].astype(np.int16))[overlap].mean()) if overlap.any() else None}
        rows.append(row);print("PARASOL_V41_RENDER "+json.dumps(row,separators=(",",":")))
    assert {(x["body"],x["view"]) for x in rows}=={(b,v) for b in (0,1) for v in ("front","rear")} and len(rows)==4
    passed=all(x["mask_iou"]>=0.95 and x["opaque_pixels"]>x["prior_opaque_pixels"]*10 for x in rows)
    (current/"pixel-audit.json").write_text(json.dumps({"rows":rows,"preview_coverage_passed":passed,"native_render_verified":False},indent=2)+"\n")
    assert passed,"preview did not recover manual threshold silhouette"
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("current","prior"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.current,a.prior)
