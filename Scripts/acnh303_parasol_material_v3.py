#!/usr/bin/env python3
"""Build an explicitly approximate alpha-mask GLB preview with verified source pixels."""
import argparse,hashlib,io,json
from pathlib import Path
from PIL import Image,ImageChops
from acnh303_parasol_material_preview import append_png,write_glb
from acnh303_parasol_geometry import inspect_glb
from acnh303_round35_export_animated_glb import readglb
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def image_bytes(g,b,i):
    tex=g["textures"][i];im=g["images"][tex["source"]];v=g["bufferViews"][im["bufferView"]]
    off=v.get("byteOffset",0);assert v.get("buffer",0)==0 and off+v["byteLength"]<=len(b)
    return bytes(b[off:off+v["byteLength"]])
def run(v2,shape,render,out):
    out.mkdir(parents=True,exist_ok=False)
    v=read(v2/"manifest.json");s=read(shape/"manifest.json");r=read(render/"manifest.json")
    assert v["schema"]=="acnh303-parasol-material-v2-evidence" and s["schema"]=="acnh303-parasol-shape-program-v1"
    assert s["bfres_sha256"]==r["bfres_sha256"]
    ri={m["material"]:{x["name"]:x["values"] for x in m["render_infos"]} for m in r["materials"]}
    assert ri["mReBody"]["gsys_render_state_mode"]==["mask"] and ri["mReBody"]["gsys_alpha_test_enable"]==["true"]
    assert ri["mReBody"]["gsys_alpha_test_func"]==["gequal"] and ri["mReBody"]["gsys_alpha_test_value"]==[0.5]
    assert ri["mLight"]["gsys_render_state_mode"]==["opaque"]
    assert all(ri[m]["gsys_render_state_display_face"]==["front"] for m in ri)
    assert s["opacity_options"]["material_alpha"]=="10" and s["opacity_options"]["material_alpha_channel"]=="3" and s["opacity_options"]["opacity_texcoord"]=="0"
    mesh_programs={m["mesh"]:m for m in s["mesh_programs"]}
    assert len(mesh_programs)==3
    results=[]
    for src in v["outputs"]:
        f=v2/src["file"];raw,g,b=readglb(f);assert sha(raw)==src["sha256"]
        body=g["extras"]["acnh_native"]["body_index"]
        original_binary=bytes(b)
        mat=next(m for m in g["materials"] if m["name"]=="mReBody")
        native=mat["extras"]["acnh_native"];refs={x["texture"]:x for x in native["texture_bindings"]}
        def load(n):
            ref=refs[n];data=image_bytes(g,b,ref["gltf_texture_index"]);assert sha(data)==ref["png_sha256"]
            im=Image.open(io.BytesIO(data));im.load();return im
        alb=load("mReBody_Alb").convert("RGB")
        op=load("mReBody_OP").convert("RGBA")
        channels=op.split()
        diffs={n:sum(ImageChops.difference(channels[3],c).histogram()[1:]) for n,c in zip("RGBA",channels)}
        # Equal histograms are not enough: compare every pixel before recording equivalence.
        assert not any(diffs.values()),diffs
        assert op.size==(512,512) and alb.size==(384,384)
        assert sum(channels[3].histogram()[:128])==54346
        # Preserve the higher-resolution opacity image; resample only RGB for this preview.
        rgb=alb.resize(op.size,Image.Resampling.BILINEAR)
        combined=rgb.convert("RGBA");combined.putalpha(channels[3])
        stream=io.BytesIO();combined.save(stream,format="PNG");png=stream.getvalue()
        with Image.open(io.BytesIO(png)) as test:
            test.load();assert test.getchannel("A").tobytes()==channels[3].tobytes()
        idx=append_png(g,b,png,"mReBody_Alb_OP_preview")
        mat["pbrMetallicRoughness"]["baseColorTexture"]={"index":idx,"texCoord":0}
        mat["alphaMode"]="MASK";mat["alphaCutoff"]=0.5;mat["doubleSided"]=False
        native["alpha_preview"]={"source":"mReBody_OP","channel":"A (RGBA pixel-equivalent verified)","cutoff":0.5,
            "source_sha256":refs["mReBody_OP"]["png_sha256"],"derived_png_sha256":sha(png),"native_alpha_computation_verified":False,"rgb_resampling":"bilinear 384 to 512"}
        native["unbound_to_pbr"]=["Nrm","Mix","Emi"]
        native["limits"]="Approximate alpha mask preview; shader source enum 10 not executed. OP source channel is a candidate; original textures remain embedded."
        light=next(m for m in g["materials"] if m["name"]=="mLight");light["alphaMode"]="OPAQUE";light["doubleSided"]=False
        for mesh in g["meshes"]:
            m=mesh_programs[mesh["name"]]
            mesh.setdefault("extras",{})["acnh_reference_program"]={**m["reference_program"],"vertex_skin_count":m["vertex_skin_count"],"runtime_verified":False}
        assert bytes(b[:len(original_binary)])==original_binary
        dest=out/("FtrWherearenParasol_body%d_material_v3_alpha_candidate.glb"%body)
        write_glb(dest,g,b);info=inspect_glb(dest)
        result,g2,b2=readglb(dest)
        assert info["meshes"]==3 and info["image_count"]==9 and info["texture_count"]==9
        assert bytes(b2[:len(original_binary)])==original_binary
        assert image_bytes(g2,b2,idx)==png
        results.append({"body":body,"file":dest.name,"sha256":sha(result),"source_v2_sha256":sha(raw),"op_channel_pixel_differences":diffs,"alpha_pixels_below_cutoff":54346,"alpha_pixels_total":262144,"derived_png_sha256":sha(png),"geometry":info})
        print("PARASOL_V3_ALPHA "+json.dumps({k:v for k,v in results[-1].items() if k!="geometry"},separators=(",",":")))
    assert sorted(x["body"] for x in results)==[0,1]
    report={"schema":"acnh303-parasol-material-v3-alpha-candidate","outputs":results,"native_render_verified":False,"native_alpha_computation_verified":False,"composite_icon_rendered":False,"sku_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("v2","shape","render","out"):a.add_argument("--"+n,type=Path,required=True)
    v=a.parse_args();run(v.v2,v.shape,v.render,v.out)
