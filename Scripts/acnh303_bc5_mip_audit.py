#!/usr/bin/env python3
"""Read-only multi-furniture native BC5 mip and content dedup inventory."""
import argparse,hashlib,json,struct
from pathlib import Path
from PIL import Image
from acnh303_bc5_normal_core import layout,decode_mip,normal_xyz,require
from acnh303_parasol_model_evidence import SOURCES,gitsha,NCA
from probe_acnh_babybed_textures import babybed_sources
from acnh303_babybed_texture_export import extract

def sha(b):return hashlib.sha256(b).hexdigest()
BASELINE={"FtrWherearenParasol":"c509f2fb42de75a0a46eaf735f920cd93665c4a6c4af3b7fdd757bbebf5a9898",
"FtrWherearenParasolReBody0":"30a6e64b6b2250d87e3af82e3a48e2b68a00ef0305691254007cd5ba33a1800a",
"FtrWherearenParasolReBody1":"30a6e64b6b2250d87e3af82e3a48e2b68a00ef0305691254007cd5ba33a1800a"}
def run(root,out):
    out.mkdir(parents=True,exist_ok=False);rows=[];inventory=[];groups={}
    sources=["Model/"+s+".Nin_NX_NVN.zs" for s in SOURCES]+babybed_sources()
    for rel in sources:
        stem=Path(rel).name.split(".")[0]
        data,containers=extract(root/NCA/"1"/rel,rel)
        if stem in SOURCES:require(gitsha(data)==SOURCES[stem],"parasol source digest")
        source={"source":stem,"git_blob_sha1":gitsha(data),"container_count":len(containers),"textures":[]}
        inventory.append(source)
        for c in containers:
            b=c["bntx_bytes"]
            for tex in c["native_textures"]:
                fmt=int(tex["format_hex"],16)
                source["textures"].append({**tex,"bntx_sha256":sha(b)})
                if fmt not in (0x1e01,0x1e02):continue
                info=layout(b,tex)
                if info["channel_mapping"][:2]!=[2,3]:
                    source["textures"][-1]["decode_status"]="nonidentity RG mapping not supported";continue
                for level in range(len(info["offsets"])):
                    values,blocks,meta=decode_mip(b,info,level)
                    normal_candidate=tex["name"].endswith("_Nrm")
                    row={"source":stem,"texture":tex["name"],"format":tex["format_hex"],
                         "bntx_sha256":sha(b),"channel_mapping":info["channel_mapping"],**meta,
                         "linear_bc5_sha256":sha(blocks),"normal_name_candidate":normal_candidate}
                    if normal_candidate:
                        xyz,outside=normal_xyz(values,fmt==0x1e02);digest=sha(xyz)
                        # Dedup keys include dimensions, native encoding and decoded XYZ.
                        key=f"{meta['width']}x{meta['height']}-{fmt:04x}-{digest}"
                        group=groups.setdefault(key,{"width":meta["width"],"height":meta["height"],"format":tex["format_hex"],
                            "pixel_sha256":digest,"references":[]})
                        group["references"].append({"source":stem,"texture":tex["name"],"level":level})
                        row.update(xyz_sha256=digest,outside_disk_pixels=outside,dedup_key=key)
                        if level==0 and stem in BASELINE:
                            require(digest==BASELINE[stem],"verified parasol mip0 regression")
                        if level==0:
                            file=out/(key+".png")
                            if not file.exists():Image.frombytes("RGB",(meta["width"],meta["height"]),xyz).save(file)
                    rows.append(row)
        print("BC5_SOURCE "+json.dumps({"source":stem,"textures":len(source["textures"]),
            "bc5_textures":sum(int(t["format_hex"],16) in (0x1e01,0x1e02) for t in source["textures"]),
            "decoded_levels":sum(x["source"]==stem for x in rows)},separators=(",",":")))
    require(len(inventory)==19,"source coverage")
    require(sum(x["source"] in SOURCES and x["level"]==0 and x.get("xyz_sha256")==BASELINE[x["source"]] for x in rows)==3,"parasol baseline coverage")
    summary={"sources":len(inventory),"textures":sum(len(x["textures"]) for x in inventory),
        "decoded_mip_levels":len(rows),"normal_mip_references":sum(len(x["references"]) for x in groups.values()),
        "unique_normal_mips":len(groups),"parasol_mip0_regressions_passed":3}
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-bc5-normal-core-v1","summary":summary,
        "inventory":inventory,"mips":rows,"dedup_groups":groups,"lower_mip_gpu_equivalence_verified":False,
        "native_runtime_verified":False,"production_render_enabled":False},indent=2)+"\n")
    print("BC5_CORE_SUMMARY "+json.dumps(summary,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    args=p.parse_args();run(args.root,args.out)
