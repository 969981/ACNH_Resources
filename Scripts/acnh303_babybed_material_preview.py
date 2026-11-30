#!/usr/bin/env python3
"""Evidence-bound Babybed albedo/normal preview; Mix and UV semantics remain candidates."""
import argparse,copy,hashlib,io,json,tempfile,re
from pathlib import Path
from PIL import Image
from acnh303_babybed_texture_export import extract,convert
from acnh303_bc5_normal_core import layout,decode_mip,normal_xyz
from acnh303_parasol_material_preview import append_png,write_glb
from acnh303_parasol_material_v3 import image_bytes
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_geometry import inspect_glb
from probe_acnh_babybed_textures import NCA

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def png(im):
    f=io.BytesIO();im.save(f,format="PNG");return f.getvalue()
def run(root,wimgt,geometry,plan,out):
    out.mkdir(parents=True,exist_ok=False)
    geom=json.loads((geometry/"manifest.json").read_text())
    require(geom["schema"]=="acnh303-babybed-geometry-program-v1","geometry schema")
    geom_record=next(s for s in geom["sources"] if s["source"]=="FtrBabybed")
    raw,original,buf=readglb(geometry/"FtrBabybed.glb")
    require(sha(raw)==geom_record["glb"]["sha256"],"geometry digest")
    plan_doc=json.loads(plan.read_text())
    require(plan_doc["schema"]=="acnh303-babybed-variant-name-plan-v1" and len(plan_doc["combinations"])==56,"variant plan")
    samples=[x for x in plan_doc["combinations"] if (x["body"],x["fabric"]) in ((0,0),(7,6))]
    require(len(samples)==2,"sample coverage")
    needed={r["candidate"]["source"] for s in samples for r in s["references"]}
    cache={}
    for stem in sorted(needed):
        rel="Model/"+stem+".Nin_NX_NVN.zs"
        _,containers=extract(root/NCA/"1"/rel,rel)
        require(len(containers)==1,"BNTX count")
        c=containers[0];b=c["bntx_bytes"]
        with tempfile.TemporaryDirectory() as td:
            decoded=convert(wimgt,b,Path(td),180)
            require(len(decoded)==len(c["native_textures"]),"PNG count")
            by_index={}
            for path,_,_ in decoded:
                match=re.fullmatch(r"decoded\.img([0-9]{3})\.png",path.name)
                if match:idx=int(match[1])
                elif len(decoded)==1 and path.name=="decoded.png":idx=0
                else:raise ValueError(f"{stem}: unexpected decoder filename {path.name}")
                require(idx not in by_index,"duplicate PNG index")
                by_index[idx]=path
            require(set(by_index)==set(range(len(c["native_textures"]))),"decoder index coverage")
            print("BABYBED_PNG_INDEX "+json.dumps({"source":stem,"files":{str(k):v.name for k,v in by_index.items()}},separators=(",",":")))
            for t in c["native_textures"]:
                file=by_index[t["index"]]
                raw_png=file.read_bytes()
                with Image.open(io.BytesIO(raw_png)) as im:
                    require(im.size==(t["width"],t["height"]),"PNG size")
                result={"raw":raw_png,"format":t["format_hex"],"bntx_sha256":sha(b),"index":t["index"]}
                if t["name"].endswith("_Nrm"):
                    info=layout(b,t)
                    require(info["format"]==0x1e02 and info["channel_mapping"][:2]==[2,3],"normal encoding")
                    values,_,_=decode_mip(b,info,0);xyz,outside=normal_xyz(values,True)
                    result.update(normal=png(Image.frombytes("RGB",(t["width"],t["height"]),xyz)),normal_pixel_sha256=sha(xyz),outside=outside)
                cache[stem,t["name"]]=result
    outputs=[]
    for sample in samples:
        for fabric_uv in (0,1):
            g=copy.deepcopy(original);b=bytearray(buf);bindings=[]
            for m in g["materials"]:
                name=m["name"];refs=[r for r in sample["references"] if r["material"]==name]
                require(len(refs)==(4 if name=="mReFabric" else 3),"material refs")
                pbr=m.setdefault("pbrMetallicRoughness",{})
                pbr.update(baseColorFactor=[1,1,1,1],metallicFactor=0.0,roughnessFactor=0.9)
                for r in refs:
                    t=r["texture"];c=r["candidate"];e=cache[c["source"],t]
                    require(e["bntx_sha256"]==c["bntx_sha256"] and e["index"]==c["index"] and e["format"]==c["format_hex"],"texture evidence mismatch")
                    kind=t.rsplit("_",1)[-1]
                    payload=e["normal"] if kind=="Nrm" else e["raw"]
                    idx=append_png(g,b,payload,t+("_float_xyz" if kind=="Nrm" else ""))
                    uv=fabric_uv if name=="mReFabric" and kind=="Alb" else 0
                    if kind=="Alb":pbr["baseColorTexture"]={"index":idx,"texCoord":uv}
                    elif kind=="Nrm":m["normalTexture"]={"index":idx,"texCoord":uv,"scale":1.0}
                    else:require(kind in ("Mix","Mix2"),"unexpected texture")
                    bindings.append({"material":name,"texture":t,"source":c["source"],"texture_index":idx,
                       "png_sha256":sha(payload),"bntx_sha256":e["bntx_sha256"],"bound_to_pbr":kind in ("Alb","Nrm"),
                       "uv_candidate":uv if kind in ("Alb","Nrm") else None,"normal_pixel_sha256":e.get("normal_pixel_sha256")})
                m["alphaMode"]="OPAQUE"
            g.setdefault("extras",{})["acnh_babybed_preview"]={"body":sample["body"],"fabric":sample["fabric"],
                "fabric_albedo_uv_candidate":fabric_uv,"bindings":bindings,"native_runtime_verified":False,
                "mix_semantics_verified":False,"production_render_enabled":False}
            dest=out/f"FtrBabybed_b{sample['body']}_f{sample['fabric']}_fabric_uv{fabric_uv}.glb"
            write_glb(dest,g,b)
            final,check,b2=readglb(dest)
            require(bytes(b2[:len(buf)])==bytes(buf),"geometry bytes changed")
            for key in ("nodes","meshes","accessors"):require(check[key]==original[key],"geometry changed "+key)
            require(check["bufferViews"][:len(original["bufferViews"])]==original["bufferViews"],"source views changed")
            for r in bindings:require(sha(image_bytes(check,b2,r["texture_index"]))==r["png_sha256"],"embedded PNG digest")
            info=inspect_glb(dest)
            require(info["meshes"]==3 and info["texture_count"]==10 and len(bindings)==10,"GLB coverage")
            row={"body":sample["body"],"fabric":sample["fabric"],"fabric_albedo_uv_candidate":fabric_uv,
                "file":dest.name,"sha256":sha(final),"source_geometry_sha256":sha(raw),"bindings":bindings,
                "native_runtime_verified":False}
            outputs.append(row);print("BABYBED_PREVIEW "+json.dumps({**row,"bindings":[{k:v for k,v in x.items() if k!="bntx_sha256"} for x in bindings]},separators=(",",":")))
    require(len(outputs)==4,"preview coverage")
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-babybed-albedo-normal-preview-v1",
        "outputs":outputs,"native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","wimgt","geometry","plan","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.wimgt,a.geometry,a.plan,a.out)
