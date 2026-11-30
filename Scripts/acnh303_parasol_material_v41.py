#!/usr/bin/env python3
"""Append a preview-only COLOR_0 accessor with alpha one; preserve original bytes."""
import argparse,copy,collections,hashlib,json,math,struct
from pathlib import Path
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_geometry import access,inspect_glb
from acnh303_parasol_material_preview import write_glb
def sha(b):return hashlib.sha256(b).hexdigest()
def run(v4,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads((v4/"manifest.json").read_text())
    assert m["schema"]=="acnh303-parasol-material-v4-pbr-candidate"
    outputs=[]
    for src in m["outputs"]:
        raw,g,b=readglb(v4/src["file"]);assert sha(raw)==src["sha256"]
        original=bytes(b);old=copy.deepcopy(g);changes=[];new_indices={}
        for mesh in g["meshes"]:
            for prim in mesh["primitives"]:
                if g["materials"][prim["material"]]["name"]!="mReBody":continue
                attrs=prim["attributes"];assert "COLOR_0" in attrs
                idx=attrs["COLOR_0"];a=g["accessors"][idx]
                assert a["type"]=="VEC4"
                typ=a["componentType"];assert typ in (5121,5123,5126)
                assert typ==5126 or a.get("normalized") is True
                fmt,maxval={5121:("B",255),5123:("H",65535),5126:("f",1.0)}[typ]
                values=access(g,b,idx,("VEC4",))
                assert len(values)==g["accessors"][attrs["POSITION"]]["count"]
                assert all(math.isfinite(v) and 0<=v<=maxval for row in values for v in row)
                if idx not in new_indices:
                    b.extend(b"\0"*(-len(b)%4));off=len(b)
                    for row in values:b.extend(struct.pack("<"+fmt*4,*row[:3],maxval))
                    vi=len(g["bufferViews"]);g["bufferViews"].append({"buffer":0,"byteOffset":off,"byteLength":len(b)-off,"target":34962})
                    ni=len(g["accessors"]);na={"bufferView":vi,"componentType":typ,"count":len(values),"type":"VEC4"}
                    if typ!=5126:na["normalized"]=True
                    g["accessors"].append(na);new_indices[idx]=ni
                ni=new_indices[idx];attrs["COLOR_0"]=ni
                hist=collections.Counter(row[3] for row in values)
                changes.append({"mesh":mesh.get("name"),"original_accessor":idx,"preview_accessor":ni,"component_type":typ,
                    "vertices":len(values),"alpha_min":min(hist)/maxval,"alpha_max":max(hist)/maxval,
                    "alpha_zero":hist[0],"alpha_one":hist[maxval],"alpha_below_half":sum(n for v,n in hist.items() if v<maxval/2),
                    "alpha_histogram":[[float(v/maxval),n] for v,n in sorted(hist.items())]})
                check=access(g,b,ni,("VEC4",));assert all(x[:3]==y[:3] and y[3]==maxval for x,y in zip(values,check))
        assert changes and any(x["alpha_one"]<x["vertices"] for x in changes)
        assert bytes(b[:len(original)])==original
        # Every original JSON record is identical except explicitly redirected COLOR_0 references.
        restored=copy.deepcopy(g)
        for mesh,original_mesh in zip(restored["meshes"],old["meshes"]):
            for p,q in zip(mesh["primitives"],original_mesh["primitives"]):
                if p["attributes"].get("COLOR_0")!=q["attributes"].get("COLOR_0"):
                    p["attributes"]["COLOR_0"]=q["attributes"]["COLOR_0"]
        restored["accessors"]=restored["accessors"][:len(old["accessors"])]
        restored["bufferViews"]=restored["bufferViews"][:len(old["bufferViews"])]
        assert restored==old
        g.setdefault("extras",{})["acnh_vertex_alpha_preview"]={"original_accessors_preserved":True,"policy":"mReBody COLOR_0 alpha=1; RGB unchanged","native_semantics_verified":False}
        body=src["body"];dest=out/f"FtrWherearenParasol_body{body}_material_v41_color_alpha_candidate.glb"
        write_glb(dest,g,b)
        final,g2,b2=readglb(dest);assert bytes(b2[:len(original)])==original
        for x in changes:
            orig=access(g2,b2,x["original_accessor"],("VEC4",));preview=access(g2,b2,x["preview_accessor"],("VEC4",))
            maximum={5121:255,5123:65535,5126:1.0}[x["component_type"]]
            assert len(orig)==len(preview) and all(a[:3]==p[:3] and p[3]==maximum for a,p in zip(orig,preview))
        row={"body":body,"file":dest.name,"sha256":sha(final),"source_sha256":sha(raw),"changes":changes,"geometry":inspect_glb(dest)}
        outputs.append(row)
        print("PARASOL_V41_VERTEX_ALPHA "+json.dumps({**{k:v for k,v in row.items() if k not in ("geometry","changes")},"changes":[{k:v for k,v in x.items() if k!="alpha_histogram"} for x in changes]},separators=(",",":")))
    assert sorted(x["body"] for x in outputs)==[0,1]
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-parasol-material-v41-color-alpha-candidate","outputs":outputs,"native_render_verified":False,"sku_enabled":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("v4","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.v4,a.out)
