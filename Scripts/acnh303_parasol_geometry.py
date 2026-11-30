#!/usr/bin/env python3
"""Parasol original FRES geometry and texture-only classification, real GLB export."""
import argparse,hashlib,json,math,struct,subprocess,tempfile
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,SOURCES,gitsha
from probe_acnh_babybed_textures import nested_files
from acnh303_fres_forensics import native_preflight,magic_offsets
from acnh303_media_l3 import validate_glb,is_texture_only_switch_fres
from acnh303_round35_export_animated_glb import readglb
def sha(b):return hashlib.sha256(b).hexdigest()
def access(doc,buf,i,types):
    a=doc["accessors"][i]
    assert a["type"] in types and "sparse" not in a
    v=doc["bufferViews"][a["bufferView"]]
    assert v.get("buffer",0)==0
    fmt={5121:"B",5123:"H",5125:"I",5126:"f"}[a["componentType"]]
    count={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
    size=struct.calcsize("<"+fmt*count)
    stride=v.get("byteStride",size);off=v.get("byteOffset",0)+a.get("byteOffset",0)
    n=a["count"];end=off+(n-1)*stride+size
    assert n>0 and size<=stride and off>=v.get("byteOffset",0) and end<=v.get("byteOffset",0)+v["byteLength"]<=len(buf)
    return [struct.unpack_from("<"+fmt*count,buf,off+j*stride) for j in range(n)]
def inspect_glb(p):
    info=validate_glb(p);raw,g,buf=readglb(p)
    meshes=[]
    for mesh in g["meshes"]:
        for prim in mesh["primitives"]:
            attrs=prim["attributes"];pos=access(g,buf,attrs["POSITION"],("VEC3",))
            assert all(math.isfinite(x) for v in pos for x in v)
            bounds=[[min(v[k] for v in pos) for k in range(3)],[max(v[k] for v in pos) for k in range(3)]]
            assert any(a<b for a,b in zip(*bounds))
            inds=access(g,buf,prim["indices"],("SCALAR",)) if "indices" in prim else [(i,) for i in range(len(pos))]
            assert all(isinstance(v[0],int) and 0<=v[0]<len(pos) for v in inds)
            mode=prim.get("mode",4)
            if mode==4:assert len(inds)%3==0
            uv={}
            for key in attrs:
                if key.startswith("TEXCOORD_"):
                    coords=access(g,buf,attrs[key],("VEC2",))
                    assert len(coords)==len(pos) and all(math.isfinite(x) for v in coords for x in v)
                    uv[key]={"count":len(coords),"bounds":[[min(v[k] for v in coords) for k in range(2)],[max(v[k] for v in coords) for k in range(2)]]}
            mat=prim.get("material")
            if mat is not None:assert 0<=mat<len(g.get("materials",[]))
            meshes.append({"mesh":mesh.get("name"),"vertices":len(pos),"indices":len(inds),"mode":mode,"bounds":bounds,"uv":uv,"attributes":sorted(attrs),"material_index":mat})
    return {**info,"sha256":sha(raw),"primitive_details":meshes,"material_names":[m.get("name") for m in g.get("materials",[])],"texture_count":len(g.get("textures",[])),"image_count":len(g.get("images",[]))}
def run(root,wmdlt,out):
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for stem,expected in SOURCES.items():
        rel=Path(NCA)/"1"/"Model"/(stem+".Nin_NX_NVN.zs")
        raw=(root/rel).read_bytes();assert gitsha(raw)==expected
        leaves=[(name,b) for name,b in nested_files(raw,str(rel),af) if b[:4]==b"FRES"]
        assert len(leaves)==1
        name,b=leaves[0];assert struct.unpack_from("<I",b,0x1c)[0]==len(b)
        counts={m.decode():magic_offsets(b,m) for m in (b"FMDL",b"FMAT",b"FSHP",b"FVTX",b"FSKL",b"BNTX")}
        row={"stem":stem,"source_sha256":sha(raw),"bfres_sha256":sha(b),"section_magic_offsets":counts,"preflight":native_preflight(b)}
        rows.append(row)
        if is_texture_only_switch_fres(b):
            row["status"]="texture_only_fres";continue
        with tempfile.TemporaryDirectory(prefix="parasol-fres-") as d:
            src=Path(d)/"source.bfres";src.write_bytes(b)
            target=out/(stem+".glb")
            proc=subprocess.run([str(wmdlt.resolve()),"DECODE",str(src),"--dest",str(target.resolve())],capture_output=True,text=True,timeout=180)
            row.update(converter_exit=proc.returncode,converter_stdout_tail=proc.stdout[-1500:],converter_stderr_tail=proc.stderr[-1500:])
            if proc.returncode or not target.is_file():
                row["status"]="converter_failed";continue
            try:row["glb"]=inspect_glb(target);row["status"]="validated_geometry_candidate"
            except Exception as e:row["status"]="invalid_glb";row["error"]=str(e)
    report={"schema":"acnh303-parasol-geometry-evidence-v1","rows":rows,"geometry_candidates":sum(r["status"]=="validated_geometry_candidate" for r in rows),"texture_only_sources":sum(r["status"]=="texture_only_fres" for r in rows),"native_material_binding_verified":False,"native_render_verified":False,"composite_icon_rendered":False}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_GEOMETRY",json.dumps(report,ensure_ascii=False,separators=(",",":")))
    assert report["geometry_candidates"]>=1 and report["geometry_candidates"]+report["texture_only_sources"]==3
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("root","wmdlt","out"):a.add_argument("--"+n,type=Path,required=True)
    v=a.parse_args();run(v.root,v.wmdlt,v.out)
