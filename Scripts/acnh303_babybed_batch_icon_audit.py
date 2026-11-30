#!/usr/bin/env python3
"""Verify 56 actual RGBA renders against the pinned source GLBs."""
import argparse,hashlib,json,shutil
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(root,candidate,out):
    out.mkdir(parents=True,exist_ok=False)
    src=json.loads((candidate/"manifest.json").read_text())
    require(src["schema"]=="acnh303-babybed-batch-preview-v1","source schema")
    models={(r["body"],r["fabric"]):r for r in src["outputs"]}
    expected={(b,f) for b in range(8) for f in range(7)}
    require(set(models)==expected and len(src["outputs"])==56,"source matrix")
    manifests=sorted(root.rglob("render-manifest.json"))
    require(len(manifests)==8,"shard count")
    seen=set();rows=[];camera=None;mask=None;min_iou=1.0
    sheet=Image.new("RGB",(7*200,8*224),(236,236,236));draw=ImageDraw.Draw(sheet)
    for file in manifests:
        m=json.loads(file.read_text())
        require(m["schema"]=="acnh303-babybed-batch-icon-shard-v1" and m["resolution"]==[1024,1024] and m["samples"]==32 and len(m["records"])==7,"shard schema")
        for r in m["records"]:
            key=(r["body"],r["fabric"]);require(key in expected and key not in seen and key[0]==m["body"],"duplicate or invalid combination")
            seen.add(key);model=models[key]
            require(r["source_glb_sha256"]==model["sha256"]==sha(candidate/model["file"]),"model digest")
            require(r["uv"]==1 and r["view"]=="front" and not r["material_graph_modified"],"render policy")
            require(r["fabric_albedo_uv_links"]==[{"node":"UV Map","type":"UVMAP","uv_map":"UVMap.001"}],"actual UV1 binding")
            cam={k:r[k] for k in ("bounds","camera_location","camera_rotation","ortho_scale","projected_span")}
            if camera is None:camera=cam
            require(cam==camera,"camera mismatch")
            p=file.parent/r["file"];require(p.is_file() and sha(p)==r["file_sha256"],"image digest")
            with Image.open(p) as im:
                require(im.size==(1024,1024) and im.mode=="RGBA","RGBA dimensions")
                pixels=np.asarray(im).copy();thumb=im.resize((200,200),Image.Resampling.LANCZOS)
            alpha=pixels[:,:,3];opaque=alpha>127;ys,xs=np.where(alpha>0)
            require(len(xs)>0 and opaque.sum()>1024*1024*.05 and np.any(alpha==0),"empty/opaque background")
            margin=int(min(xs.min(),ys.min(),1023-xs.max(),1023-ys.max()));require(margin>=32,"clipped geometry")
            if mask is None:mask=opaque.copy()
            iou=float((mask&opaque).sum()/(mask|opaque).sum());require(iou>=.99,"variant silhouette")
            min_iou=min(min_iou,iou)
            rgb=pixels[:,:,:3][opaque].tobytes()
            dest=out/p.name;shutil.copyfile(p,dest);require(sha(dest)==r["file_sha256"],"copy digest")
            b,f=key;sheet.paste(thumb,(f*200,b*224+24),thumb);draw.text((f*200+8,b*224+6),f"B{b} / F{f}",fill=(20,20,20))
            row={"body":b,"fabric":f,"file":dest.name,"sha256":sha(dest),"source_glb_sha256":model["sha256"],
                "opaque_pixels":int(opaque.sum()),"transparent_pixels":int((alpha==0).sum()),"margin_min":margin,
                "mask_iou_vs_first":iou,"opaque_rgb_sha256":hashlib.sha256(rgb).hexdigest()}
            rows.append(row);print("BABYBED_ICON_AUDIT "+json.dumps(row,separators=(",",":")))
    require(seen==expected,"matrix incomplete")
    sheet.save(out/"contact-sheet.png")
    summary={"models":56,"renders":len(rows),"unique_png_sha256":len({r["sha256"] for r in rows}),
        "unique_opaque_rgb_sha256":len({r["opaque_rgb_sha256"] for r in rows}),"min_mask_iou":min_iou,
        "min_margin":min(r["margin_min"] for r in rows)}
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-babybed-batch-icons-v1","summary":summary,"camera":camera,
      "rows":sorted(rows,key=lambda r:(r["body"],r["fabric"])),"native_runtime_verified":False,
      "production_render_enabled":False,"sku_enabled":False},indent=2)+"\n")
    print("BABYBED_ICON_SUMMARY "+json.dumps(summary,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    v=p.parse_args();run(v.root,v.candidate,v.out)
