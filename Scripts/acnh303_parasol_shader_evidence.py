#!/usr/bin/env python3
"""Extract Switch v9 material shader metadata. No shader execution or PBR equivalence claim."""
import argparse,hashlib,json,math,struct
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,SOURCES,gitsha
from probe_acnh_babybed_textures import nested_files
from acnh303_parasol_material_preview import native_materials
def sha(b):return hashlib.sha256(b).hexdigest()
def check(b,p,n):
    if not isinstance(p,int) or p<0 or n<0 or p+n>len(b):raise ValueError(f"out of bounds {p:#x}+{n:#x}")
def unpack(b,p,f):
    check(b,p,struct.calcsize("<"+f));return struct.unpack_from("<"+f,b,p)
def u64(b,p):return unpack(b,p,"Q")[0]
def u16(b,p):return unpack(b,p,"H")[0]
def name(b,p):
    if not p:return None
    n=u16(b,p);check(b,p+2,n+1)
    if b[p+2+n]!=0:raise ValueError("string not terminated")
    return b[p+2:p+2+n].decode("utf-8","strict")
def keys(b,p,n):
    if not n:
        if p and unpack(b,p+4,"I")[0]!=0:raise ValueError("nonempty zero-count dictionary")
        return []
    if not p:raise ValueError("missing dictionary")
    check(b,p,8+16*(n+1))
    if b[p:p+4] not in (b"_DIC",b"\0\0\0\0") or unpack(b,p+4,"I")[0]!=n:raise ValueError("dictionary count/header mismatch")
    out=[name(b,u64(b,p+8+16*(i+1)+8)) for i in range(n)]
    if not all(out) or len(set(out))!=n:raise ValueError("invalid dictionary keys")
    return out
def string_dict(b,base,n):
    vals,dic=unpack(b,base,"QQ")
    if n and not vals:raise ValueError("missing value table")
    k=keys(b,dic,n);check(b,vals,n*8)
    return [{"key":x,"value":name(b,u64(b,vals+8*i))} for i,x in enumerate(k)]
def shader(b,p):
    if not p:raise ValueError("missing ShaderAssign")
    check(b,p,0x48)
    rev,na,ns,no=unpack(b,p+0x40,"IBBH")
    assert no<=4096
    return {"archive":name(b,u64(b,p)),"model":name(b,u64(b,p+8)),"revision":rev,
            "attribute_assignments":string_dict(b,p+0x10,na),
            "sampler_assignments":string_dict(b,p+0x20,ns),
            "options":string_dict(b,p+0x30,no)}
def sampler_records(b,base,n):
    vals,dic=unpack(b,base+0x38,"QQ");k=keys(b,dic,n)
    if n and not vals:raise ValueError("missing sampler values")
    check(b,vals,32*n);rows=[]
    for i,x in enumerate(k):
        p=vals+32*i
        u,v,w,cmp,border,aniso,flags,lo,hi,bias=unpack(b,p,"6BH3f")
        if not all(math.isfinite(f) for f in (lo,hi,bias)):raise ValueError("nonfinite LOD")
        rows.append({"index":i,"name":x,"wrap_u":u,"wrap_v":v,"wrap_w":w,"compare_raw":cmp,
                     "border_raw":border,"anisotropic_raw":aniso,"filter_flags":flags,
                     "mip_filter_raw":flags&3,"mag_filter_raw":flags&12,"min_filter_raw":flags&48,
                     "min_lod":lo,"max_lod":hi,"lod_bias":bias,"raw_hex":b[p:p+32].hex()})
    return rows
def params(b,base,n,size):
    vals,dic=unpack(b,base+0x48,"QQ");raw=u64(b,base+0x58);k=keys(b,dic,n)
    if n and not vals or size and not raw:raise ValueError("missing parameter table")
    check(b,vals,n*32);check(b,raw,size)
    rows=[]
    for i,x in enumerate(k):
        p=vals+i*32
        stored=name(b,u64(b,p+8));typ,width,off,uniform,dep,depend=unpack(b,p+16,"BBHiHH")
        if stored!=x or off+width>size:raise ValueError(f"param record mismatch {x} {stored} {off}+{width}/{size}")
        data=b[raw+off:raw+off+width]
        row={"name":x,"type_raw":typ,"size":width,"data_offset":off,"uniform_offset_raw":uniform,
             "dependent_index":dep,"depend_index":depend,"raw_hex":data.hex()}
        # enum Float..Float4 12..15; only decode exact width, preserve all others.
        if 12<=typ<=15 and width==4*(typ-11):
            f=unpack(data,0,"f"*(typ-11))
            if all(math.isfinite(v) for v in f):row["float_values"]=list(f)
        rows.append(row)
    return rows
def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    p=root/NCA/"1"/"Model/FtrWherearenParasol.Nin_NX_NVN.zs"
    raw=p.read_bytes();assert gitsha(raw)==SOURCES["FtrWherearenParasol"]
    b=next(x for _,x in nested_files(raw,str(p),af) if x[:4]==b"FRES")
    assert sha(b)=="b59a21b66d8bb526ab2c79cd5c96552b14d16365cf340395773877f1c0fa1acd"
    report={"schema":"acnh303-parasol-shader-evidence-v1","bfres_sha256":sha(b),"materials":[],"errors":[],
            "native_render_verified":False,"channel_semantics_verified":False}
    for m in native_materials(b):
        base=m["offset"]+8;nt,ns,np,volatile,size,raw_size=unpack(b,base+0x94,"BBHHHH")
        assert nt==m["texture_count"] and ns<=64 and np<=4096
        row={**m,"sampler_count":ns,"parameter_count":np,"parameter_source_size":size,"sections":{}}
        report["materials"].append(row)
        for label,fn in (
            ("shader_assign",lambda:shader(b,m["shader_assign_pointer"])),
            ("samplers",lambda:sampler_records(b,base,ns)),
            ("shader_params",lambda:params(b,base,np,size)),
            ("slot_arrays_raw",lambda:{"at_0x80":list(unpack(b,u64(b,base+0x80),"q"*nt)) if u64(b,base+0x80) else None,"at_0x88":list(unpack(b,u64(b,base+0x88),"q"*ns)) if u64(b,base+0x88) else None})):
            try:row["sections"][label]=fn()
            except Exception as e:report["errors"].append({"material":m["name"],"section":label,"error":str(e)})
        # Pairing is an array-order candidate, not a proof of GPU runtime binding.
        if "samplers" in row["sections"] and nt==ns:
            row["sampler_texture_order_candidates"]=[{"sampler":s["name"],"texture":t} for s,t in zip(row["sections"]["samplers"],m["texture_names"])]
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_SHADER",json.dumps(report,ensure_ascii=False,separators=(",",":")))
    assert not report["errors"],report["errors"]
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
