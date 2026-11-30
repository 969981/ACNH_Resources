#!/usr/bin/env python3
"""Audit 1024px transparent preview icons; distinguish coverage from native fidelity."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
def run(root):
    m=json.loads((root/"render-manifest.json").read_text());assert m["resolution"]==[1024,1024]
    records={};rows=[]
    sheet=Image.new("RGB",(1024,1080),(235,235,235));draw=ImageDraw.Draw(sheet)
    for r in m["records"]:
        k=(r["body"],r["view"]);assert k not in records
        f=root/r["file"];assert hashlib.sha256(f.read_bytes()).hexdigest()==r["file_sha256"]
        with Image.open(f) as im:
            assert im.mode=="RGBA" and im.size==(1024,1024);a=np.asarray(im).copy()
        alpha=a[:,:,3];mask=alpha>127;ys,xs=np.where(alpha>0)
        assert len(xs)>0 and mask.sum()>1024*1024*0.05 and np.any(alpha==0)
        margins=[int(xs.min()),int(ys.min()),1023-int(xs.max()),1023-int(ys.max())]
        assert min(margins)>=32,"icon too close to edge"
        assert not r["material_graph_modified"]
        row={"body":k[0],"view":k[1],"opaque_pixels":int(mask.sum()),"nonzero_pixels":len(xs),"transparent_pixels":int((alpha==0).sum()),
             "edge_margins_ltrb":margins,"rgba_sha256":hashlib.sha256(a.tobytes()).hexdigest()}
        rows.append(row);records[k]=(r,a);print("PARASOL_HD_AUDIT "+json.dumps(row,separators=(",",":")))
        x=k[0]*512;y=("front","rear").index(k[1])*540
        im=Image.fromarray(a).resize((512,512),Image.Resampling.LANCZOS);sheet.paste(im,(x,y+24),im)
        draw.text((x+8,y+6),f"Body{k[0]} {k[1]}",fill=(20,20,20))
    assert set(records)=={(b,v) for b in (0,1) for v in ("front","rear")}
    variants=[]
    for view in ("front","rear"):
        (r0,a),(r1,b)=(records[(i,view)] for i in (0,1))
        assert all(r0[k]==r1[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale"))
        am,bm=a[:,:,3]>127,b[:,:,3]>127;common=am&bm
        row={"view":view,"mask_iou":float(common.sum()/(am|bm).sum()),
             "rgb_changed_shared":int(np.count_nonzero(np.any(a[:,:,:3][common]!=b[:,:,:3][common],axis=1)))}
        assert row["mask_iou"]>=0.99 and row["rgb_changed_shared"]>0
        variants.append(row);print("PARASOL_HD_VARIANT "+json.dumps(row,separators=(",",":")))
    sheet.save(root/"contact-sheet.png")
    (root/"pixel-audit.json").write_text(json.dumps({"schema":"acnh303-parasol-hd-preview-audit-v1","rows":rows,"variants":variants,
        "preview_passed":True,"native_render_verified":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args();run(a.root)
