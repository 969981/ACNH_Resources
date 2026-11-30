#!/usr/bin/env python3
"""Preserve full native material metadata in portable GLB candidates; audit original shader archive."""
import argparse,hashlib,json,struct
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,gitsha
from acnh303_parasol_material_preview import append_png,write_glb
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_geometry import inspect_glb
from acnh303_media_l3 import validate_png
SHADER_BLOB="b290dd85bf7ca23bc5b969a79e520048f5bde1af"
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def walk(b,path,depth=0):
    if depth>5:raise ValueError("archive nesting too deep")
    kind=af.detect(b)
    if kind in ("zstd","yaz0"):
        raw,_=af.decompress(b,limit=256*1024*1024)
        yield from walk(raw,path,depth+1)
    elif kind=="sarc":
        _,members=af.parse_sarc(b)
        for name,data in members:yield from walk(data,path+"/"+name,depth+1)
    else:yield path,b
def hits(b,word):
    needle=word.encode()+b"\0";positions=[];start=0;count=0
    while True:
        p=b.find(needle,start)
        if p<0:break
        if len(positions)<16:positions.append(p)
        count+=1;start=p+len(needle)
    return {"count":count,"first_offsets":positions}
def audit_archive(root,metadata):
    p=root/NCA/"1"/"Shader/Park_UBER_All.Nin_NX_NVN.szs"
    raw=p.read_bytes();assert gitsha(raw)==SHADER_BLOB
    terms={"Park_UBER","park_uber","_a0","_n0","_s0","_e0","_op0"}
    for m in metadata["materials"]:
        terms.update(x["key"] for x in m["sections"]["shader_assign"]["options"])
    rows=[]
    for path,b in walk(raw,p.name):
        relevant={}
        for t in sorted(terms):
            if t.encode()+b"\0" in b:relevant[t]=hits(b,t)
        rows.append({"member":path,"magic":b[:8].hex(),"bytes":len(b),"sha256":sha(b),"string_hits":relevant,
                     "bfsha_magic":hits(b,"FSHA"),"bnsh_magic_offsets":[i for i in range(0,min(len(b)-4,0x1000),4) if b[i:i+4]==b"BNSH"]})
    assert rows
    return {"path":str(p.relative_to(root)),"git_blob_sha1":SHADER_BLOB,"sha256":sha(raw),"bytes":len(raw),"members":rows,
            "string_hits_are_not_option_enum_or_program_binding_proof":True}
def run(root,shader,pixels,geometry,out):
    out.mkdir(parents=True,exist_ok=False)
    md=read(shader/"manifest.json");px=read(pixels/"manifest.json")
    assert md["schema"]=="acnh303-parasol-shader-evidence-v1" and not md["errors"]
    assert md["bfres_sha256"]=="b59a21b66d8bb526ab2c79cd5c96552b14d16365cf340395773877f1c0fa1acd"
    assert px["brti_name_bound_count"]==12 and not px["errors"]
    imgs={}
    for s in px["sources"]:
        for b in s["bntx"]:
            for p in b["pngs"]:
                f=pixels/p["path"];raw=f.read_bytes()
                assert p["brti_name_binding_verified"] and sha(raw)==p["sha256"]
                validate_png(f);imgs[s["stem"],p["brti_name"]]=raw
    archive=audit_archive(root,md)
    (out/"shader-archive.json").write_text(json.dumps(archive,ensure_ascii=False,indent=2)+"\n","utf-8")
    base,g0,buf0=readglb(geometry/"FtrWherearenParasol.glb")
    assert sha(base)=="277bc2beabb2925f3a92adb74fcacc40626589552c1c5faff2f79ec5170c2a9e"
    assert not g0.get("images") and not g0.get("textures")
    byname={m["name"]:m for m in md["materials"]}
    outputs=[]
    for body in (0,1):
        _,g,buf=readglb(geometry/"FtrWherearenParasol.glb")
        # Verified native sampler wrap/filter settings representable in glTF.
        g["samplers"]=[{"wrapS":10497,"wrapT":10497,"magFilter":9729,"minFilter":9987}]
        for mat in g["materials"]:
            m=byname[mat["name"]];s=m["sections"];opts={o["key"]:o["value"] for o in s["shader_assign"]["options"]}
            assert opts["albed_texcoord"]=="0" and opts["tex_coord0_uv"]=="0"
            assert all((x["wrap_u"],x["wrap_v"],x["filter_flags"])==(0,0,106) for x in s["samplers"])
            stem="FtrWherearenParasol" if mat["name"]=="mLight" else "FtrWherearenParasolReBody"+str(body)
            refs=[]
            for pair in m["sampler_texture_order_candidates"]:
                name=pair["texture"];raw=imgs[stem,name];idx=append_png(g,buf,raw,name)
                refs.append({**pair,"gltf_texture_index":idx,"png_sha256":sha(raw)})
                if name.endswith("_Alb"):
                    mat["pbrMetallicRoughness"]={"baseColorTexture":{"index":idx,"texCoord":0},"baseColorFactor":[1,1,1,1],"metallicFactor":0,"roughnessFactor":1}
            mat.setdefault("extras",{})["acnh_native"]={"shader":s["shader_assign"],"samplers":s["samplers"],"shader_params":s["shader_params"],"raw_slot_arrays":s["slot_arrays_raw"],"texture_bindings":refs,
                "unbound_to_pbr":["Nrm","Mix","OP","Emi"],"limits":"albedo-only rendering; native options/other embedded images preserved but not interpreted"}
        g.setdefault("extras",{})["acnh_native"]={"item_id":14735,"body_index":body,"native_render_verified":False,"shader_archive_git_blob":SHADER_BLOB}
        f=out/("FtrWherearenParasol_body%d_material_v2.glb"%body)
        write_glb(f,g,buf);info=inspect_glb(f)
        raw,g2,b2=readglb(f)
        assert info["meshes"]==3 and info["image_count"]==8 and info["texture_count"]==8
        for mat in g2["materials"]:
            for ref in mat["extras"]["acnh_native"]["texture_bindings"]:
                tex=g2["textures"][ref["gltf_texture_index"]];im=g2["images"][tex["source"]];v=g2["bufferViews"][im["bufferView"]]
                start=v["byteOffset"];assert sha(b2[start:start+v["byteLength"]])==ref["png_sha256"]
        outputs.append({"file":f.name,"sha256":sha(raw),"geometry":info,"embedded_native_images":8})
    report={"schema":"acnh303-parasol-material-v2-evidence","archive_member_count":len(archive["members"]),"archive_option_string_hits":len({k for r in archive["members"] for k in r["string_hits"]}),"outputs":outputs,"native_render_verified":False,"mix_channel_semantics_verified":False,"sku_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_MATERIAL_V2",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","shader","pixels","geometry","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.shader,a.pixels,a.geometry,a.out)
