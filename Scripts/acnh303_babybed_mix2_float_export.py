#!/usr/bin/env python3
"""Export original mip0 BC5 float RG, no 8-bit quantization."""
import argparse,hashlib,json,struct
from pathlib import Path
from acnh303_babybed_texture_export import extract
from acnh303_bc5_normal_core import layout,decode_mip
from probe_acnh_babybed_textures import NCA
def run(root,core,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads(core.read_text())
    assert m["schema"]=="acnh303-babybed-mix2-material-core-v1" and m["synthetic_cases"]==1500
    assert len(m["albedo_alpha"])==7 and all(x["bc1_alpha_zero"]==x["alpha_mismatch_pixels"]==0 for x in m["albedo_alpha"])
    rel="Model/FtrBabybed.Nin_NX_NVN.zs"
    _,cs=extract(root/NCA/"1"/rel,rel);assert len(cs)==1
    c=cs[0];b=c["bntx_bytes"];digest=hashlib.sha256(b).hexdigest()
    assert digest=="de1fb3c499b9b8afca55d77441792c977f2d4ae75af68eba196d03a6cd47ba3e"
    t=next(x for x in c["native_textures"] if x["name"]=="mReFabric_Mix2")
    info=layout(b,t);assert info["format"]==0x1e01 and info["channel_mapping"]==[2,3,3,3]
    v,_,_=decode_mip(b,info,0);r=v[::2];g=v[1::2]
    assert len(r)==len(g)==16384
    for k,x in (("r",r),("g",g)):
        for n,z in (("min",min(x)),("max",max(x)),("mean",sum(x)/len(x))):assert abs(m["mix2_float_stats"][k+"_"+n]-z)<1e-9
    raw=struct.pack("<"+"f"*len(v),*v);(out/"mix2.rg32f").write_bytes(raw)
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-babybed-mix2-float-v1","width":128,"height":128,"bntx_sha256":digest,"sha256":hashlib.sha256(raw).hexdigest(),"parameters":m["parameters"],"row_order":"native decoded top to bottom","native_runtime_verified":False},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","core","out"):p.add_argument("--"+n,type=Path,required=True)
    v=p.parse_args();run(v.root,v.core,v.out)
