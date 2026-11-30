#!/usr/bin/env python3
"""Verify rendered PNG pixel evidence and produce a two-by-four contact sheet."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
def main(root):
    m=json.loads((root/"render-manifest.json").read_text())
    rows={(r["body"],r["version"],r["view"]):r for r in m["records"]}
    assert len(rows)==8
    images={}
    for k,r in rows.items():
        p=root/r["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==r["file_sha256"]
        im=Image.open(p).convert("RGBA");a=np.asarray(im)
        assert a.shape==(512,512,4) and np.any(a[:,:,3]>0) and np.any(a[:,:,3]==0)
        images[k]=a
    def coverage(a):
        alpha=a[:,:,3];coords=np.argwhere(alpha>0)
        return {"nonzero_alpha":int(np.count_nonzero(alpha)),"alpha_gt127":int(np.count_nonzero(alpha>127)),"alpha_255":int(np.count_nonzero(alpha==255)),"alpha_mean":float(alpha.mean()),"bbox_yx":[coords.min(axis=0).tolist(),coords.max(axis=0).tolist()] if len(coords) else None,"alpha_histogram":np.bincount(alpha.ravel(),minlength=256).tolist()}
    comparisons=[]
    sheet=Image.new("RGB",(1024,4*288),(235,235,235));draw=ImageDraw.Draw(sheet)
    for i,(body,view) in enumerate((b,v) for b in (0,1) for v in ("front","rear")):
        a,b=(images[(body,version,view)] for version in (3,4))
        r3,r4=(rows[(body,version,view)] for version in (3,4))
        assert r3["bounds"]==r4["bounds"] and r3["camera_location"]==r4["camera_location"] and r3["ortho_scale"]==r4["ortho_scale"]
        ma,mb=a[:,:,3]>127,b[:,:,3]>127
        both=ma&mb;union=ma|mb
        delta=np.abs(a[:,:,:3].astype(np.int16)-b[:,:,:3].astype(np.int16))
        row={"body":body,"view":view,"v3_visible_pixels":int(ma.sum()),"v4_visible_pixels":int(mb.sum()),
             "silhouette_iou":float(both.sum()/union.sum()),
             "v3_alpha_coverage":coverage(a),"v4_alpha_coverage":coverage(b),
             "sufficient_opaque_coverage_for_visual_review":bool(both.sum()>=512*512*0.02),"alpha_changed_pixels":int(np.count_nonzero(a[:,:,3]!=b[:,:,3])),
             "rgb_changed_in_shared_opaque_pixels":int(np.count_nonzero(np.any(delta[both]!=0,axis=1))),
             "rgb_mae_in_shared_opaque_pixels":float(delta[both].mean()),
             "v3_rgba_pixel_sha256":hashlib.sha256(a.tobytes()).hexdigest(),
             "v4_rgba_pixel_sha256":hashlib.sha256(b.tobytes()).hexdigest()}
        comparisons.append(row)
        assert row["rgb_changed_in_shared_opaque_pixels"]>0
        print("PARASOL_RENDER_DIFF "+json.dumps({k:v for k,v in row.items() if k not in ("v3_alpha_coverage","v4_alpha_coverage")},separators=(",",":")))
        for j,arr in enumerate((a,b)):
            im=Image.fromarray(arr).resize((256,256),Image.Resampling.LANCZOS)
            x=j*512+128;y=i*288+24
            sheet.paste(im,(x,y),im)
            draw.text((j*512+12,i*288+6),f"Body {body} | {view} | V{j+3}",fill=(30,30,30))
    diagnostics=[]
    for d in m.get("opaque_diagnostics",[]):
        p=root/d["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==d["file_sha256"]
        a=np.asarray(Image.open(p).convert("RGBA"));assert a.shape==(512,512,4)
        before=coverage(images[(d["body"],4,"front")]);after=coverage(a)
        row={"body":d["body"],"masked":before,"opaque_diagnostic":after}
        diagnostics.append(row)
        print("PARASOL_OPACITY_DIAGNOSTIC "+json.dumps({"body":d["body"],"masked":{k:v for k,v in before.items() if k!="alpha_histogram"},"opaque":{k:v for k,v in after.items() if k!="alpha_histogram"}},separators=(",",":")))
    assert len(diagnostics)==2
    sheet.save(root/"comparison-contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-parasol-render-pixel-diff-v1",
       "comparisons":comparisons,"opacity_diagnostics":diagnostics,"visual_review_coverage_passed":all(x["sufficient_opaque_coverage_for_visual_review"] for x in comparisons),"native_game_reference_available":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);main(p.parse_args().root)
