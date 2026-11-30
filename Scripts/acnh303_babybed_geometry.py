#!/usr/bin/env python3
"""Native Babybed geometry and shape-to-reference-context shader selection."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
import acnh_formats as af
from probe_acnh_babybed_textures import NCA,nested_files,babybed_sources
from acnh303_round47_cedar_fmat import parse_fres
from acnh303_parasol_shader_evidence import check,unpack,u64,name,keys
from acnh303_parasol_geometry import inspect_glb
from acnh303_round35_export_animated_glb import readglb
from acnh303_media_l3 import is_texture_only_switch_fres

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def run(root,wmdlt,shader,out):
    out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((shader/"manifest.json").read_text())
    require(manifest["schema"]=="acnh303-park-uber-key-table-v1","shader evidence schema")
    rm={m["material"]:m for m in manifest["materials"]}
    require(set(rm)=={"mBody","mReBody","mReFabric"},"shader material identities")
    rows=[];shape_rows=[]
    for rel in babybed_sources():
        stem=Path(rel).name.split(".")[0]
        raw=(root/NCA/"1"/rel).read_bytes()
        leaves=[b for _,b in nested_files(raw,rel,af) if b[:4]==b"FRES"]
        require(len(leaves)==1,"FRES coverage "+stem)
        b=leaves[0]
        row={"source":stem,"source_sha256":sha(raw),"bfres_sha256":sha(b)}
        rows.append(row)
        if stem!="FtrBabybed":
            require(is_texture_only_switch_fres(b),"expected texture only "+stem)
            row["status"]="texture_only_fres";continue
        require(unpack(b,8,"I")[0]==0x90000,"BFRES version")
        f=parse_fres(b)
        require(f["model_count"]==1 and len(f["materials"])==3,"base material/model count")
        mats=[m["name"] for m in f["materials"]]
        require(set(mats)==set(rm),"FMAT identities")
        model=u64(b,0x28);first=u64(b,model+0x28);dic=u64(b,model+0x30)
        count=unpack(b,dic+4,"I")[0]
        require(0<count<=256,"shape count")
        shape_keys=keys(b,dic,count)
        for i,k in enumerate(shape_keys):
            p=first+i*0x60;check(b,p,0x60)
            require(b[p:p+4]==b"FSHP" and name(b,u64(b,p+8))==k,"shape identity "+k)
            fvtx=u64(b,p+0x10);check(b,fvtx,4)
            require(b[fvtx:fvtx+4]==b"FVTX","vertex pointer")
            idx,mat,bone,vtx,skinbones,weight,lods,keycount,target=unpack(b,p+0x50,"5H4B")
            require(idx==i and mat<len(mats) and lods>0 and weight<=8,"shape fields")
            candidates=rm[mats[mat]]["context_candidates"]
            matches=[c for c in candidates if c["unresolved_options"]==[{"name":"gsys_weight","choice_index":weight+1,"value":str(weight)}]]
            shape_rows.append({"mesh":k,"material":mats[mat],"material_index":mat,"fshp_offset":p,
                "vertex_skin_count":weight,"bone_index":bone,"vertex_buffer_index":vtx,"lod_count":lods,
                "candidate_count":len(matches),"reference_program":matches[0] if len(matches)==1 else None,
                "unresolved_context_candidates":candidates if len(matches)!=1 else []})
        with tempfile.TemporaryDirectory(prefix="babybed-fres-") as td:
            src=Path(td)/"source.bfres";src.write_bytes(b)
            target=out/"FtrBabybed.glb"
            proc=subprocess.run([str(wmdlt.resolve()),"DECODE",str(src),"--dest",str(target.resolve())],capture_output=True,text=True,timeout=180)
            row.update(converter_exit=proc.returncode,converter_stdout_tail=proc.stdout[-1500:],converter_stderr_tail=proc.stderr[-1500:])
            require(proc.returncode==0 and target.is_file(),"geometry converter failure")
            row["glb"]=inspect_glb(target)
            _,g,buf=readglb(target)
            by_mesh={}
            for mesh in g["meshes"]:
                require(len(mesh["primitives"])==1,"multiple primitives")
                by_mesh[mesh["name"]]=g["materials"][mesh["primitives"][0]["material"]]["name"]
            require(by_mesh=={s["mesh"]:s["material"] for s in shape_rows},"GLB native shape/material mismatch")
            row["status"]="validated_geometry_candidate"
        for shape in shape_rows:print("BABYBED_SHAPE_PROGRAM "+json.dumps(shape,separators=(",",":")))
        print("BABYBED_GEOMETRY "+json.dumps(row["glb"],separators=(",",":")))
    summary={"sources":len(rows),"geometry_candidates":sum(r["status"]=="validated_geometry_candidate" for r in rows),
        "texture_only_sources":sum(r["status"]=="texture_only_fres" for r in rows),"shapes":len(shape_rows),
        "unique_reference_program_matches":sum(s["candidate_count"]==1 for s in shape_rows)}
    report={"schema":"acnh303-babybed-geometry-program-v1","summary":summary,"sources":rows,"shape_programs":shape_rows,
        "native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print("BABYBED_GEOMETRY_SUMMARY "+json.dumps(summary,separators=(",",":")))
    require(summary["sources"]==16 and summary["geometry_candidates"]==1 and summary["texture_only_sources"]==15,"source coverage")
    require(summary["shapes"]==summary["unique_reference_program_matches"],"unresolved shape shader selection")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","wmdlt","shader","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.wmdlt,a.shader,a.out)
