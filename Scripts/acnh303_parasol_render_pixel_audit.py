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
    diagnostics=[];diagnostic_images={}
    for d in m.get("opaque_diagnostics",[]):
        p=root/d["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==d["file_sha256"]
        a=np.asarray(Image.open(p).convert("RGBA"));assert a.shape==(512,512,4)
        body,view,mode=d["body"],d["view"],d["mode"]
        key=(body,view,mode);assert key not in diagnostic_images
        assert (d["alpha_bypassed"],d["backface_culling_disabled"])=={"alpha_only":(True,False),"culling_only":(False,True),"both":(True,True)}[mode]
        r=rows[(body,4,view)]
        assert d["camera_location"]==r["camera_location"] and d["ortho_scale"]==r["ortho_scale"]
        diagnostic_images[key]=a
        before=coverage(images[(body,4,view)]);after=coverage(a)
        row={"body":body,"view":view,"mode":mode,"masked":before,"diagnostic":after,
             "rgba_sha256":hashlib.sha256(a.tobytes()).hexdigest()}
        diagnostics.append(row)
        print("PARASOL_FACTORIAL "+json.dumps({"body":body,"view":view,"mode":mode,
            "baseline_pixels":before["alpha_gt127"],"diagnostic_pixels":after["alpha_gt127"],
            "rgba_sha256":row["rgba_sha256"]},separators=(",",":")))
    assert set(diagnostic_images)=={(b,v,m) for b in (0,1) for v in ("front","rear") for m in ("alpha_only","culling_only","both")}
    variants=[]
    for view in ("front","rear"):
        for mode in ("baseline","alpha_only","culling_only","both"):
            a,b=(images[(i,4,view)] if mode=="baseline" else diagnostic_images[(i,view,mode)] for i in (0,1))
            common=(a[:,:,3]>127)&(b[:,:,3]>127)
            delta=np.abs(a[:,:,:3].astype(np.int16)-b[:,:,:3].astype(np.int16))
            row={"view":view,"mode":mode,"shared_opaque_pixels":int(common.sum()),
                 "rgba_changed_pixels":int(np.count_nonzero(np.any(a!=b,axis=2))),
                 "rgb_changed_in_shared_opaque_pixels":int(np.count_nonzero(np.any(delta[common]!=0,axis=1))),
                 "rgb_mae_in_shared_opaque_pixels":float(delta[common].mean()) if common.any() else None}
            variants.append(row)
            print("PARASOL_BODY_VARIANT "+json.dumps(row,separators=(",",":")))
    candidate_modes=("op_ge","op_lt","op_ge_flip_v","op_lt_flip_v")
    candidates={};candidate_rows=[]
    for d in m.get("alpha_candidates",[]):
        k=(d["body"],d["view"],d["mode"]);assert k not in candidates and k[2] in candidate_modes
        body,view,mode=k
        assert (d["inverse"],d["flip_v"])==(mode.startswith("op_lt"),mode.endswith("flip_v"))
        r=rows[(body,4,view)];assert d["camera_location"]==r["camera_location"] and d["ortho_scale"]==r["ortho_scale"]
        p=root/d["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==d["file_sha256"]
        arr=np.asarray(Image.open(p).convert("RGBA"));assert arr.shape==(512,512,4)
        candidates[k]=arr
        mask=arr[:,:,3]>127;opaque=diagnostic_images[(body,view,"alpha_only")][:,:,3]>127
        base=images[(body,4,view)][:,:,3]>127
        row={"body":body,"view":view,"mode":mode,"opaque_pixels":int(mask.sum()),
             "opaque_reference_pixels":int(opaque.sum()),"reference_overlap_fraction":float((mask&opaque).sum()/opaque.sum()),
             "baseline_mask_iou":float((mask&base).sum()/(mask|base).sum()),
             "rgba_sha256":hashlib.sha256(arr.tobytes()).hexdigest()}
        candidate_rows.append(row)
        print("PARASOL_ALPHA_CANDIDATE "+json.dumps(row,separators=(",",":")))
    assert set(candidates)=={(b,v,m) for b in (0,1) for v in ("front","rear") for m in candidate_modes}
    contact=Image.new("RGB",(6*256,4*280),(235,235,235));labels=ImageDraw.Draw(contact)
    for i,(body,view) in enumerate((b,v) for b in (0,1) for v in ("front","rear")):
        for j,mode in enumerate(("baseline","opaque")+candidate_modes):
            arr=images[(body,4,view)] if mode=="baseline" else diagnostic_images[(body,view,"alpha_only")] if mode=="opaque" else candidates[(body,view,mode)]
            im=Image.fromarray(arr).resize((256,256),Image.Resampling.LANCZOS)
            contact.paste(im,(j*256,i*280+24),im)
            labels.text((j*256+4,i*280+4),f"Body{body} {view} {mode}",fill=(30,30,30))
    contact.save(root/"alpha-candidate-contact-sheet.png")
    import_rows=[];probe_keys=set()
    for d in m["import_probes"]:
        body,view,mode=d["body"],d["view"],d["mode"];k=(body,view,mode)
        assert k not in probe_keys and mode in ("original_image_ge","original_image_raw");probe_keys.add(k)
        r=rows[(body,4,view)];assert d["camera_location"]==r["camera_location"] and d["ortho_scale"]==r["ortho_scale"]
        p=root/d["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==d["file_sha256"]
        arr=np.asarray(Image.open(p).convert("RGBA"));assert arr.shape==(512,512,4)
        mask=arr[:,:,3]>127;reference=candidates[(body,view,"op_ge")];ref=reference[:,:,3]>127
        baseline=images[(body,4,view)]
        row={"body":body,"view":view,"mode":mode,"opaque_pixels":int(mask.sum()),
             "manual_ge_mask_iou":float((mask&ref).sum()/max(1,(mask|ref).sum())),
             "baseline_rgba_equal":bool(np.array_equal(arr,baseline)),
             "manual_ge_rgba_equal":bool(np.array_equal(arr,reference)),
             "rgba_sha256":hashlib.sha256(arr.tobytes()).hexdigest()}
        import_rows.append(row);print("PARASOL_IMPORT_ALPHA_PROBE "+json.dumps(row,separators=(",",":")))
    assert probe_keys=={(b,v,m) for b in (0,1) for v in ("front","rear") for m in ("original_image_ge","original_image_raw")}
    assert sorted(x["body"] for x in m["alpha_graphs"])==[0,1]
    sheet.save(root/"comparison-contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-parasol-render-pixel-diff-v4",
       "comparisons":comparisons,"opacity_diagnostics":diagnostics,"body_variant_comparisons":variants,"alpha_candidate_comparisons":candidate_rows,"alpha_candidate_native_verified":False,"import_alpha_probes":import_rows,"alpha_graphs":m["alpha_graphs"],"visual_review_coverage_passed":all(x["sufficient_opaque_coverage_for_visual_review"] for x in comparisons),"native_game_reference_available":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);main(p.parse_args().root)
