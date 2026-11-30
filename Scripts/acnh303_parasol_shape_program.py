#!/usr/bin/env python3
"""Select reference-context programs using actual FSHP VertexSkinCount; inspect opacity pixels."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
from PIL import Image
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,SOURCES,gitsha
from probe_acnh_babybed_textures import nested_files
from acnh303_parasol_material_preview import native_materials
from acnh303_parasol_shader_evidence import check,unpack,u64,name,keys
from acnh303_round35_export_animated_glb import readglb
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def run(root,render,geometry,pixels,shader,out):
    out.mkdir(parents=True,exist_ok=False)
    src=root/NCA/"1"/"Model/FtrWherearenParasol.Nin_NX_NVN.zs"
    raw=src.read_bytes();assert gitsha(raw)==SOURCES["FtrWherearenParasol"]
    b=next(v for _,v in nested_files(raw,str(src),af) if v[:4]==b"FRES")
    assert sha(b)=="b59a21b66d8bb526ab2c79cd5c96552b14d16365cf340395773877f1c0fa1acd"
    ri=read(render/"manifest.json");assert ri["bfres_sha256"]==sha(b)
    rm={m["material"]:m for m in ri["materials"]}
    materials=native_materials(b)
    base,g,buf=readglb(geometry/"FtrWherearenParasol.glb")
    assert sha(base)=="277bc2beabb2925f3a92adb74fcacc40626589552c1c5faff2f79ec5170c2a9e"
    mesh_mats={}
    for mesh in g["meshes"]:
        assert len(mesh["primitives"])==1
        mesh_mats[mesh["name"]]=g["materials"][mesh["primitives"][0]["material"]]["name"]
    assert len(mesh_mats)==3
    model=u64(b,0x28);first=u64(b,model+0x28);dic=u64(b,model+0x30)
    assert b[first:first+4]==b"FSHP"
    shape_keys=keys(b,dic,3)
    assert set(shape_keys)==set(mesh_mats)
    rows=[]
    # v9 shape: 4-byte magic, flags, nine pointers, then packed tail.
    # Confirm exact names, dictionary order, FVTX magic and material index.
    for i,k in enumerate(shape_keys):
        p=first+i*0x60
        check(b,p,0x60);assert b[p:p+4]==b"FSHP",(i,p)
        n=name(b,u64(b,p+8));assert n==k
        fvtx=u64(b,p+0x10);check(b,fvtx,4);assert b[fvtx:fvtx+4]==b"FVTX"
        idx,mat,bone,vtx,skinbones,weight,lods,keycount,target=unpack(b,p+0x50,"5H4B")
        assert idx==i and mat<len(materials) and lods>0 and weight<=8
        mn=materials[mat]["name"];assert mesh_mats[n]==mn
        boneptr=u64(b,p+0x20)
        if skinbones:assert boneptr>0
        boneids=list(unpack(b,boneptr,"H"*skinbones)) if skinbones else []
        candidates=[c for c in rm[mn]["context_candidates"] if c["unresolved_options"]==[{"name":"gsys_weight","choice_index":weight+1,"value":str(weight)}]]
        assert len(candidates)==1,(n,weight,candidates)
        rows.append({"mesh":n,"fshp_offset":p,"material":mn,"material_index":mat,"bone_index":bone,"vertex_buffer_index":vtx,"vertex_skin_count":weight,"skin_bone_indices":boneids,"lod_count":lods,"reference_program":candidates[0]})
    md=read(shader/"manifest.json");px=read(pixels/"manifest.json")
    assert md["bfres_sha256"]==sha(b) and px["brti_name_bound_count"]==12
    opacity=[]
    for m in md["materials"]:
        if m["name"]!="mReBody":continue
        options={o["key"]:o["value"] for o in m["sections"]["shader_assign"]["options"]}
        opacity_options={k:v for k,v in options.items() if any(x in k for x in ("alpha","opacity","opa_trans","op0","op_tex","tex_op"))}
    for s in px["sources"]:
        if not s["stem"].startswith("FtrWherearenParasolReBody"):continue
        for bn in s["bntx"]:
            for x in bn["pngs"]:
                if x["brti_name"] not in ("mReBody_OP","mReBody_Alb"):continue
                p=pixels/x["path"];assert sha(p.read_bytes())==x["sha256"] and x["brti_name_binding_verified"]
                with Image.open(p) as im:
                    im.load();rgba=im.convert("RGBA");hist=rgba.histogram();channels=[]
                    for i,n in enumerate("RGBA"):
                        h=hist[i*256:(i+1)*256];assert sum(h)==im.width*im.height
                        channels.append({"channel":n,"min":next(j for j,v in enumerate(h) if v),"max":max(j for j,v in enumerate(h) if v),"distinct":sum(v>0 for v in h),"below_half":sum(h[:128]),"histogram":h})
                    opacity.append({"stem":s["stem"],"texture":x["brti_name"],"sha256":x["sha256"],"original_mode":im.mode,"size":list(im.size),"channels":channels})
    assert len(opacity)==4
    report={"schema":"acnh303-parasol-shape-program-v1","bfres_sha256":sha(b),"mesh_programs":rows,"opacity_options":opacity_options,"opacity_pixels":opacity,"native_runtime_verified":False,"opacity_channel_semantics_verified":False}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("PARK_UBER_SHAPE_PROGRAMS "+json.dumps(rows,separators=(",",":")))
    print("PARK_UBER_OPACITY "+json.dumps({"options":opacity_options,"pixels":[{**r,"channels":[{k:v for k,v in c.items() if k!="histogram"} for c in r["channels"]]} for r in opacity]},separators=(",",":")))
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("root","render","geometry","pixels","shader","out"):a.add_argument("--"+n,type=Path,required=True)
    v=a.parse_args();run(v.root,v.render,v.geometry,v.pixels,v.shader,v.out)
