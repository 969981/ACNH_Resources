#!/usr/bin/env python3
"""Validate native FMAT texture references and create albedo-only preview GLBs."""
import argparse,copy,hashlib,json,struct
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,SOURCES,gitsha
from probe_acnh_babybed_textures import nested_files
from acnh303_round20_fres_arrays import u64,string_at,bounded
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_geometry import inspect_glb
from acnh303_media_l3 import validate_png
def sha(b):return hashlib.sha256(b).hexdigest()
def native_materials(data):
    # Switch v9 candidate offsets from pinned nintoolbox lib-bfres.c.
    assert data[:4]==b"FRES" and struct.unpack_from("<I",data,8)[0]==0x90000
    model=u64(data,0x28);assert bounded(data,model,0x60) and data[model:model+4]==b"FMDL"
    first=u64(data,model+0x38)
    rows=[]
    for off in (first,first+0xa8):
        assert bounded(data,off,0xa8) and data[off:off+4]==b"FMAT"
        base=off+8
        name=string_at(data,u64(data,base));arr=u64(data,base+0x28);n=data[base+0x94]
        assert name and 1<=n<=32 and bounded(data,arr,n*8)
        refs=[string_at(data,u64(data,arr+8*i)) for i in range(n)]
        assert all(refs)
        rows.append({"name":name,"offset":off,"texture_array_offset":arr,"texture_count":n,"texture_names":refs,
                     "shader_assign_pointer":u64(data,base+0x18)})
    assert {r["name"] for r in rows}=={"mLight","mReBody"}
    return rows
def append_png(g,buf,raw,name):
    while len(buf)%4:buf.append(0)
    off=len(buf);buf.extend(raw)
    views=g["bufferViews"];idx=len(views);views.append({"buffer":0,"byteOffset":off,"byteLength":len(raw)})
    images=g.setdefault("images",[]);im=len(images);images.append({"bufferView":idx,"mimeType":"image/png","name":name})
    samplers=g.setdefault("samplers",[])
    if not samplers:samplers.append({"wrapS":10497,"wrapT":10497,"magFilter":9729,"minFilter":9729})
    textures=g.setdefault("textures",[]);ti=len(textures);textures.append({"source":im,"sampler":0,"name":name})
    return ti
def write_glb(path,g,buf):
    g["buffers"][0]["byteLength"]=len(buf)
    j=json.dumps(g,ensure_ascii=False,separators=(",",":")).encode()
    j+=b" "*(-len(j)%4);buf+=b"\0"*(-len(buf)%4)
    path.write_bytes(struct.pack("<4sII",b"glTF",2,12+8+len(j)+8+len(buf))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(buf),b"BIN\0")+buf)
def run(root,geom,pixels,out):
    out.mkdir(parents=True,exist_ok=False)
    src=root/NCA/"1"/"Model/FtrWherearenParasol.Nin_NX_NVN.zs";raw=src.read_bytes()
    assert gitsha(raw)==SOURCES["FtrWherearenParasol"]
    data=next(b for _,b in nested_files(raw,str(src),af) if b[:4]==b"FRES")
    report={"schema":"acnh303-parasol-material-preview-v1","source_sha256":sha(raw),"bfres_sha256":sha(data),"native_render_verified":False,"composite_icon_rendered":False,"sku_enabled":False,"outputs":[]}
    try:
        mats=native_materials(data);report["native_material_texture_references"]=mats
        gp=geom/"FtrWherearenParasol.glb";base,g,buf=readglb(gp)
        assert sha(base)=="277bc2beabb2925f3a92adb74fcacc40626589552c1c5faff2f79ec5170c2a9e"
        assert [m["name"] for m in g["materials"]]==["mLight","mReBody"]
        pm=json.loads((pixels/"manifest.json").read_text("utf-8"));assert pm["brti_name_bound_count"]==12 and not pm["errors"]
        images={}
        for s in pm["sources"]:
            for b in s["bntx"]:
                for p in b["pngs"]:
                    path=pixels/p["path"];assert p["brti_name_binding_verified"] and sha(path.read_bytes())==p["sha256"]
                    validate_png(path);images[s["stem"],p["brti_name"]]=path
        byname={m["name"]:m for m in mats}
        for body in (0,1):
            model=copy.deepcopy(g);binary=bytearray(buf);bindings=[]
            for mat in model["materials"]:
                name=mat["name"];tex=name+"_Alb"
                assert tex in byname[name]["texture_names"],(name,byname[name]["texture_names"])
                stem="FtrWherearenParasol" if name=="mLight" else "FtrWherearenParasolReBody"+str(body)
                image=images[stem,tex];raw=image.read_bytes();idx=append_png(model,binary,raw,tex)
                pbr=mat.setdefault("pbrMetallicRoughness",{})
                pbr.update(baseColorTexture={"index":idx,"texCoord":0},baseColorFactor=[1,1,1,1],metallicFactor=0,roughnessFactor=1)
                mat.setdefault("extras",{})["preview_limit"]="albedo only; UV0 and repeat sampler are preview choices"
                bindings.append({"material":name,"texture":tex,"source":stem,"sha256":sha(raw)})
            target=out/("FtrWherearenParasol_body"+str(body)+"_preview.glb")
            write_glb(target,model,binary);info=inspect_glb(target)
            assert info["meshes"]==3 and info["image_count"]==2 and info["texture_count"]==2
            report["outputs"].append({"file":target.name,"sha256":sha(target.read_bytes()),"bindings":bindings,"geometry":info})
        report["status"]="albedo_preview_candidates"
    except Exception as e:
        report["status"]="blocked";report["error"]=repr(e)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_MATERIAL",json.dumps(report,ensure_ascii=False,separators=(",",":")))
    assert report["status"]=="albedo_preview_candidates" and len(report["outputs"])==2
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","geom","pixels","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.geom,a.pixels,a.out)
