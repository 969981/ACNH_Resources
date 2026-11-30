#!/usr/bin/env python3
"""Audit original BRTI surface formats independently of PNG exporter behavior."""
import argparse,hashlib,json,struct
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import SOURCES,gitsha
from probe_acnh_babybed_textures import NCA,nested_files,valid_bntx_slices,parse_bntx

# BNTX research documents type byte and numerical encoding independently:
# https://github.com/Tyulis/3DSkit/blob/master/doc/BNTX.md
# https://nintendo-formats.com/libs/nw/bntx.html
TYPE={0x1a:"BC1",0x1b:"BC2",0x1c:"BC3",0x1d:"BC4",0x1e:"BC5",0x20:"BC7"}
NUMERIC={1:"UNORM",2:"SNORM",6:"SRGB"}
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for stem,expected in SOURCES.items():
        path=Path(NCA)/"1"/"Model"/(stem+".Nin_NX_NVN.zs")
        source=(root/path).read_bytes()
        require(gitsha(source)==expected,"source blob changed")
        for label,raw in nested_files(source,str(path),af):
            slices=[(0,raw)] if raw.startswith(b"BNTX") else list(valid_bntx_slices(raw))
            for off,b in slices:
                order="<" if b[0xc:0xe]==b"\xff\xfe" else ">"
                for tex in parse_bntx(b):
                    pos=int(tex["brti_offset_hex"],16)
                    fmt=struct.unpack_from(order+"I",b,pos+0x1c)[0]
                    require(fmt==int(tex["format_hex"],16),"format field disagreement")
                    mapping=list(b[pos+0x58:pos+0x5c])
                    row={"source":stem,"leaf":label,"bntx_sha256":sha(b),**tex,
                         "format_family":TYPE.get(fmt>>8,"other"),
                         "numeric_encoding":NUMERIC.get(fmt&255,"other"),
                         "channel_mapping_raw":mapping,
                         "normal_texture":tex["name"].endswith("_Nrm"),
                         "signed_gpu_sample_candidate":(fmt&255)==2,
                         "png_export_transfer_verified":False}
                    rows.append(row)
                    print("PARASOL_BRTI_FORMAT "+json.dumps(row,separators=(",",":")))
    normals=[x for x in rows if x["normal_texture"]]
    require(normals,"no native normal textures")
    require({"mLight_Nrm","mReBody_Nrm"}<={x["name"] for x in normals},"normal texture coverage")
    report={"schema":"acnh303-parasol-brti-format-audit-v1","textures":rows,"normal_count":len(normals),
        "normal_formats":sorted({x["format_hex"] for x in normals}),
        "signed_normal_count":sum(x["signed_gpu_sample_candidate"] for x in normals),
        "png_export_transfer_verified":False,"native_runtime_verified":False,"production_render_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")
    print("PARASOL_BRTI_SUMMARY "+json.dumps({k:v for k,v in report.items() if k!="textures"},separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
