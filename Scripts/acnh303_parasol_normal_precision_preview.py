#!/usr/bin/env python3
"""Append native BC5 float-reference normal previews, preserving source GLBs."""
import argparse,copy,hashlib,io,json
from pathlib import Path
from PIL import Image
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_material_preview import append_png,write_glb
from acnh303_parasol_material_v3 import image_bytes
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(candidate,precision,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads((candidate/"manifest.json").read_text())
    e=json.loads((precision/"manifest.json").read_text())
    require(m["schema"]=="acnh303-parasol-material-v41-color-alpha-candidate" and e["all_converter_rg_exact"],"source evidence")
    rows={x["source"]:x for x in e["rows"]}
    outputs=[]
    for src in m["outputs"]:
        raw,g,buf=readglb(candidate/src["file"]);require(sha(raw)==src["sha256"],"GLB digest")
        old=copy.deepcopy(g);before=bytes(buf);changes=[]
        for mat in g["materials"]:
            name=mat["name"]
            stem="FtrWherearenParasol" if name=="mLight" else f"FtrWherearenParasolReBody{src['body']}"
            ev=rows[stem]
            refs={x["texture"]:x for x in mat["extras"]["acnh_native"]["texture_bindings"]}
            source=image_bytes(g,buf,refs[name+"_Nrm"]["gltf_texture_index"])
            require(sha(source)==ev["png_sha256"],"native PNG digest")
            old_index=mat["normalTexture"]["index"]
            legacy=Image.open(io.BytesIO(image_bytes(g,buf,old_index))).convert("RGB")
            require(sha(legacy.tobytes())==ev["legacy_xyz_pixel_sha256"],"legacy XYZ reconstruction")
            new=(precision/ev["float_xyz_file"]).read_bytes()
            require(sha(new)==ev["float_xyz_sha256"],"precision PNG digest")
            idx=append_png(g,buf,new,name+"_NormalXYZ_float_reference")
            mat["normalTexture"]["index"]=idx
            changes.append({"material":name,"previous_index":old_index,"new_index":idx,"png_sha256":sha(new),
              "legacy_angular_mae_deg":ev["legacy_angular_mae_deg"],"float_angular_mae_deg":ev["float_angular_mae_deg"]})
        g.setdefault("extras",{})["acnh_normal_precision_preview"]={"native_runtime_verified":False,"changes":changes}
        dest=out/f"FtrWherearenParasol_body{src['body']}_float_normal_v5.glb"
        write_glb(dest,g,buf)
        final,check,b2=readglb(dest)
        require(bytes(b2[:len(before)])==before,"source binary changed")
        for c in changes:
            require(sha(image_bytes(check,b2,c["new_index"]))==c["png_sha256"],"appended normal digest")
        restored=copy.deepcopy(check)
        restored["extras"].pop("acnh_normal_precision_preview")
        for mat,prev in zip(restored["materials"],old["materials"]):mat["normalTexture"]=prev["normalTexture"]
        for k in ("bufferViews","images","textures"):restored[k]=restored[k][:len(old[k])]
        restored["buffers"]=old["buffers"]
        require(restored==old,"unexpected JSON changes")
        row={"body":src["body"],"file":dest.name,"sha256":sha(final),"source_sha256":sha(raw),"changes":changes}
        outputs.append(row);print("PARASOL_FLOAT_NORMAL_GLB "+json.dumps(row,separators=(",",":")))
    require(len(outputs)==2,"body coverage")
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-parasol-float-normal-preview-v1","outputs":outputs,
      "native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","precision","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.candidate,a.precision,a.out)
