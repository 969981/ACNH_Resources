#!/usr/bin/env python3
"""Native Babybed FMAT, shader and BRTI inventory. Static evidence, no runtime override claim."""
import argparse,collections,hashlib,json
from pathlib import Path
import acnh_formats as af
from probe_acnh_babybed_textures import NCA,babybed_sources,nested_files,parse_bntx,valid_bntx_slices
from acnh303_round47_cedar_fmat import parse_fres
from acnh303_parasol_shader_evidence import unpack,u64,name,shader,sampler_records,params,check

def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    sources=[];errors=[];archive_models=collections.Counter();texture_locations=collections.defaultdict(list)
    for rel in babybed_sources():
        stem=Path(rel).name.split(".")[0]
        data=(root/NCA/"1"/rel).read_bytes()
        src={"source":stem,"path":rel,"source_sha256":sha(data),"fres":[],"textures":[]}
        sources.append(src)
        for leaf,raw in nested_files(data,rel,af):
            for off,b in ([(0,raw)] if raw.startswith(b"BNTX") else list(valid_bntx_slices(raw))):
                for tex in parse_bntx(b):
                    rec={**tex,"bntx_sha256":sha(b),"leaf":leaf,"embedded_offset":off}
                    src["textures"].append(rec);texture_locations[tex["name"]].append({"source":stem,**rec})
            if not raw.startswith(b"FRES"):continue
            try:
                require(unpack(raw,8,"I")[0]==0x90000,"unsupported BFRES version")
                f=parse_fres(raw)
                fr={"leaf":leaf,"sha256":sha(raw),"model_count":f["model_count"],"materials":[]}
                src["fres"].append(fr)
                for m in f["materials"]:
                    base=m["header_offset"]+8
                    nt,ns,np,volatile,size,raw_size=unpack(raw,base+0x94,"BBHHHH")
                    require(nt<=64 and ns<=64 and np<=4096,"unbounded FMAT arrays")
                    require(np==m["source_param_count"],"FMAT parameter count mismatch")
                    row={"name":m["name"],"model":m["model_name"],"offset":m["header_offset"],
                         "texture_count":nt,"sampler_count":ns,"parameter_count":np,"sections":{}}
                    fr["materials"].append(row)
                    refs=u64(raw,base+0x28)
                    check(raw,refs,nt*8)
                    row["texture_names"]=[name(raw,u64(raw,refs+8*i)) for i in range(nt)]
                    require(all(row["texture_names"]),"empty texture reference")
                    for section,fn in (
                        ("shader_assign",lambda:shader(raw,u64(raw,base+0x18))),
                        ("samplers",lambda:sampler_records(raw,base,ns)),
                        ("shader_params",lambda:params(raw,base,np,size))):
                        try:row["sections"][section]=fn()
                        except Exception as exc:
                            errors.append({"source":stem,"material":m["name"],"section":section,"error":str(exc)})
                    if "shader_assign" in row["sections"]:
                        a=row["sections"]["shader_assign"]
                        archive_models[(a["archive"],a["model"])]+=1
                    if "samplers" in row["sections"] and nt==ns:
                        row["sampler_texture_order_candidates"]=[{"sampler":s["name"],"texture":t} for s,t in zip(row["sections"]["samplers"],row["texture_names"])]
            except Exception as exc:
                errors.append({"source":stem,"leaf":leaf,"section":"fres","error":str(exc)})
        print("BABYBED_MATERIAL_SOURCE "+json.dumps({"source":stem,"fres":len(src["fres"]),"materials":sum(len(x["materials"]) for x in src["fres"]),
            "textures":[{"name":t["name"],"format":t["format_hex"],"width":t["width"],"height":t["height"]} for t in src["textures"]]},separators=(",",":")))
    require(len(sources)==16,"source coverage")
    materials=[(s["source"],m) for s in sources for f in s["fres"] for m in f["materials"]]
    refs=[]
    for stem,m in materials:
        for t in m.get("texture_names",[]):
            candidates=texture_locations.get(t,[])
            refs.append({"source":stem,"material":m["name"],"texture":t,
                         "candidate_sources":sorted({x["source"] for x in candidates}),
                         "same_container_name_match":any(x["source"]==stem for x in candidates),
                         "runtime_binding_verified":False})
    groups=[{"archive":a,"shader_model":b,"material_count":n} for (a,b),n in archive_models.items()]
    parameter_names=collections.Counter(p["name"] for _,m in materials for p in m["sections"].get("shader_params",[]))
    summary={"sources":len(sources),"materials":len(materials),"texture_records":sum(len(s["textures"]) for s in sources),
        "shader_groups":groups,"static_texture_refs":len(refs),"refs_with_name_candidates":sum(bool(x["candidate_sources"]) for x in refs),
        "same_container_name_matches":sum(x["same_container_name_match"] for x in refs),"errors":len(errors)}
    report={"schema":"acnh303-babybed-material-core-v1","summary":summary,"sources":sources,"texture_reference_candidates":refs,
        "parameter_name_counts":dict(sorted(parameter_names.items())),"errors":errors,"native_runtime_verified":False,
        "variant_override_verified":False,"production_render_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n","utf-8")
    print("BABYBED_MATERIAL_CORE "+json.dumps(summary,separators=(",",":")))
    for err in errors:print("BABYBED_MATERIAL_ERROR "+json.dumps(err,separators=(",",":")))
    require(materials,"no FMAT materials parsed")
    require(not errors,"FMAT section audit incomplete")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
