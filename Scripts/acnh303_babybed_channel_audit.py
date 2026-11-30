#!/usr/bin/env python3
"""Original BRTI component selectors and FMAT UV-related source options."""
import argparse,hashlib,json,struct
from pathlib import Path
from acnh303_babybed_texture_export import extract
from probe_acnh_babybed_textures import NCA,babybed_sources

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def run(root,material,out):
    out.mkdir(parents=True,exist_ok=False)
    evidence=json.loads(material.read_text())
    require(evidence["schema"]=="acnh303-babybed-material-core-v1" and not evidence["errors"],"material schema")
    sources={s["source"]:s for s in evidence["sources"]}
    rows=[]
    for rel in babybed_sources():
        stem=Path(rel).name.split(".")[0]
        data,containers=extract(root/NCA/"1"/rel,rel)
        require(sha(data)==sources[stem]["source_sha256"],"source digest")
        for c in containers:
            b=c["bntx_bytes"]
            for t in c["native_textures"]:
                p=int(t["brti_offset_hex"],16)
                require(p+0x5c<=len(b) and b[p:p+4]==b"BRTI" and b[0xc:0xe]==b"\xff\xfe","BRTI layout")
                fmt=struct.unpack_from("<I",b,p+0x1c)[0]
                require(fmt==int(t["format_hex"],16),"format identity")
                selectors=list(b[p+0x58:p+0x5c])
                require(all(0<=x<=5 for x in selectors),"unknown channel selector")
                row={"source":stem,"texture":t["name"],"format":t["format_hex"],"bntx_sha256":sha(b),
                    "selectors_raw":selectors,"gpu_component_source_candidates":dict(zip("RGBA",(["0","1","R","G","B","A"][x] for x in selectors)))}
                rows.append(row)
                print("BABYBED_BRTI_CHANNEL "+json.dumps(row,separators=(",",":")))
    require(len(rows)==37,"texture coverage")
    materials=[]
    for f in sources["FtrBabybed"]["fres"]:
        for m in f["materials"]:
            a=m["sections"]["shader_assign"]
            opts=[o for o in a["options"] if any(k in o["key"].lower() for k in ("texcoord","tex_coord","_uv","uv_","expand","tex_srt","select_albedo","select_normal","select_spec","select_mix"))]
            row={"material":m["name"],"attribute_assignments":a["attribute_assignments"],
                "sampler_assignments":a["sampler_assignments"],"selected_options":opts,"samplers":m["sections"]["samplers"],
                "tex_srt_parameters":[x for x in m["sections"]["shader_params"] if "tex_srt" in x["name"].lower()]}
            materials.append(row);print("BABYBED_UV_OPTIONS "+json.dumps(row,separators=(",",":")))
    require(len(materials)==3,"FMAT coverage")
    report={"schema":"acnh303-babybed-channel-audit-v1","texture_rows":rows,"materials":materials,
        "selector_names_reference_candidates":True,"uv_runtime_mapping_verified":False,"native_runtime_verified":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print("BABYBED_CHANNEL_SUMMARY "+json.dumps({"textures":len(rows),"materials":len(materials),
      "mix2":[r for r in rows if r["texture"]=="mReFabric_Mix2"]},separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","material","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.material,a.out)
