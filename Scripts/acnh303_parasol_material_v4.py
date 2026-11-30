#!/usr/bin/env python3
"""Portable PBR preview derived from verified V3 and native sampling evidence.

No native shader equivalence claim. Preserve original bytes and images. Explicitly
record assumptions for channel semantics, normal reconstruction and emission.
"""
import argparse,hashlib,io,json,math
from pathlib import Path
from PIL import Image
from acnh303_parasol_material_v3 import image_bytes
from acnh303_parasol_material_preview import append_png,write_glb
from acnh303_parasol_geometry import inspect_glb
from acnh303_round35_export_animated_glb import readglb

def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def png(im):
    s=io.BytesIO();im.save(s,format="PNG");return s.getvalue()
def load_texture(g,b,ref):
    raw=image_bytes(g,b,ref["gltf_texture_index"])
    assert sha(raw)==ref["png_sha256"]
    im=Image.open(io.BytesIO(raw));im.load();return im
def encode(v):return max(0,min(255,round((v*0.5+0.5)*255)))
def normal_candidate(im):
    assert "R" in im.getbands() and "G" in im.getbands()
    r,g=im.getchannel("R"),im.getchannel("G")
    dst=bytearray();clamped=0
    for a,b in zip(r.tobytes(),g.tobytes()):
        x,y=a/127.5-1,b/127.5-1
        z2=1-x*x-y*y
        if z2<0:
            clamped+=1
            length=math.hypot(x,y)
            x,y=x/length,y/length
        z=math.sqrt(max(0,z2))
        dst.extend((encode(x),encode(y),encode(z)))
    return Image.frombytes("RGB",im.size,bytes(dst)),clamped
def run(v3,evidence,out):
    out.mkdir(parents=True,exist_ok=False)
    v=read(v3/"manifest.json");e=read(evidence)
    assert v["schema"]=="acnh303-parasol-material-v3-alpha-candidate"
    assert e["schema"]=="acnh303-park-uber-maxwell-disassembly-v1"
    targets={t["material"]:t for t in e["targets"]}
    assert set(targets)=={"mLight","mReBody"}
    results=[]
    for src in v["outputs"]:
        raw,g,b=readglb(v3/src["file"])
        assert sha(raw)==src["sha256"]
        body=g["extras"]["acnh_native"]["body_index"]
        original=bytes(b);original_views=json.loads(json.dumps(g["bufferViews"]))
        original_images=json.loads(json.dumps(g["images"]))
        original_textures=json.loads(json.dumps(g["textures"]))
        original_geometry={k:json.loads(json.dumps(g[k])) for k in ("meshes","accessors","nodes")}
        derived=[];materials=[]
        for m in g["materials"]:
            name=m["name"];t=targets[name]
            assert t["reference_handle_bindings"]["all_archive_slot_names_present"]
            rows={r["material_texture"]:r for r in t["reference_handle_bindings"]["material_rows"]}
            expected={"Alb":("rgb","cTexAlbedo"),"Nrm":("rg","cTexNormal"),"Mix":("rgb" if name=="mReBody" else "rga","cTexSpecM")}
            expected.update({"OP":("a","cTexOpacity")} if name=="mReBody" else {"Emi":("rgb","cTexEmission")})
            for key,(mask,reflection) in expected.items():
                row=rows[name+"_"+key]
                assert row["mask"]==mask and reflection in row["reflection_names_at_slot"]
            native=m["extras"]["acnh_native"];refs={x["texture"]:x for x in native["texture_bindings"]}
            def source(key):return load_texture(g,b,refs[name+"_"+key])
            def add(im,kind):
                data=png(im);idx=append_png(g,b,data,name+"_"+kind+"_v4_candidate")
                derived.append({"texture":idx,"material":name,"kind":kind,"sha256":sha(data),"size":list(im.size)})
                return idx
            n=source("Nrm");normal,clamped=normal_candidate(n)
            normal_idx=add(normal,"NormalXYZ")
            m["normalTexture"]={"index":normal_idx,"texCoord":0,"scale":1.0}
            mix=source("Mix")
            rough="B" if name=="mReBody" else "A"
            assert all(c in mix.getbands() for c in ("R","G",rough)),(name,mix.mode)
            orm=Image.merge("RGB",(mix.getchannel("G"),mix.getchannel(rough),mix.getchannel("R")))
            orm_idx=add(orm,"ORM")
            pbr=m["pbrMetallicRoughness"]
            pbr.update(metallicRoughnessTexture={"index":orm_idx,"texCoord":0},metallicFactor=1.0,roughnessFactor=1.0)
            m["occlusionTexture"]={"index":orm_idx,"texCoord":0,"strength":1.0}
            if name=="mLight":
                emi=source("Emi")
                assert all(c in emi.getbands() for c in "RGB")
                # glTF samples emissiveTexture in sRGB. Native transfer and
                # edge-emission equations are unresolved; this is a preview.
                m["emissiveTexture"]={"index":refs[name+"_Emi"]["gltf_texture_index"],"texCoord":0}
                m["emissiveFactor"]=[1.0,1.0,1.0]
                m.setdefault("extensions",{})["KHR_materials_emissive_strength"]={"emissiveStrength":2.0}
                extensions=g.setdefault("extensionsUsed",[])
                if "KHR_materials_emissive_strength" not in extensions:extensions.append("KHR_materials_emissive_strength")
            native["pbr_v4_candidate"]={"program":t["program"],"normal":"RG UNORM to signed XY, positive sqrt Z; outside disk normalized; no Y flip; scale 1 candidate",
                "mix_to_orm":{"R":"G","G":rough,"B":"R"},"factor_policy":"unit PBR factors, native multipliers not yet recovered",
                "emissive_strength_candidate":2.0 if name=="mLight" else None,"native_shader_equivalent":False}
            native["unbound_to_pbr"]=[]
            native["limits"]="Portable PBR preview; shader parameter arithmetic, normal orientation, lighting and color space not verified."
            materials.append({"name":name,"normal_source_mode":n.mode,"normal_size":list(n.size),"normal_clamped_pixels":clamped,"mix_source_mode":mix.mode,
                "mix_size":list(mix.size),"orm_source_channels":["G",rough,"R"],"normal_idx":normal_idx,"orm_idx":orm_idx})
        assert bytes(b[:len(original)])==original
        for k,old in original_geometry.items():assert g[k]==old
        assert g["bufferViews"][:len(original_views)]==original_views
        assert g["images"][:len(original_images)]==original_images
        assert g["textures"][:len(original_textures)]==original_textures
        dest=out/f"FtrWherearenParasol_body{body}_material_v4_pbr_candidate.glb"
        write_glb(dest,g,b)
        final,g2,b2=readglb(dest);info=inspect_glb(dest)
        assert info["meshes"]==3 and info["image_count"]==13 and info["texture_count"]==13
        assert bytes(b2[:len(original)])==original
        for k,old in original_geometry.items():assert g2[k]==old
        for d in derived:assert sha(image_bytes(g2,b2,d["texture"]))==d["sha256"]
        # Verify ORM channel equality again after GLB serialization.
        for m in g2["materials"]:
            refs={x["texture"]:x for x in m["extras"]["acnh_native"]["texture_bindings"]}
            name=m["name"];mix=load_texture(g2,b2,refs[name+"_Mix"])
            orm=Image.open(io.BytesIO(image_bytes(g2,b2,m["occlusionTexture"]["index"])));orm.load()
            for dest_ch,source_ch in zip("RGB",("G","B" if name=="mReBody" else "A","R")):
                assert orm.getchannel(dest_ch).tobytes()==mix.getchannel(source_ch).tobytes()
        result={"body":body,"file":dest.name,"sha256":sha(final),"source_v3_sha256":sha(raw),"geometry":info,"derived":derived,"materials":materials}
        results.append(result)
        print("PARASOL_V4_PBR "+json.dumps({k:v for k,v in result.items() if k!="geometry"},separators=(",",":")))
    assert sorted(x["body"] for x in results)==[0,1]
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-parasol-material-v4-pbr-candidate","outputs":results,
        "native_render_verified":False,"channel_arithmetic_verified":False,"normal_orientation_verified":False,
        "composite_icon_rendered":False,"sku_enabled":False},indent=2)+"\n","utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("v3","evidence","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.v3,a.evidence,a.out)
