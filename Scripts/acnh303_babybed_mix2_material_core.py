#!/usr/bin/env python3
"""Executable local Mix2 arithmetic reference; not a complete native shader."""
import argparse,hashlib,json,math,struct
from pathlib import Path
from PIL import Image
from acnh303_babybed_texture_export import extract
from acnh303_bc5_normal_core import layout,decode_mip
from probe_acnh_babybed_textures import NCA

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def sat(v):return min(1.0,max(0.0,v))
def evaluate(rgb,alpha,r,g,edge_dot,blend,params):
    """Inputs are shader-domain samples, not PNG sRGB values; double precision."""
    require(len(rgb)==3 and all(math.isfinite(v) and 0<=v<=1 for v in (*rgb,alpha,r,g,edge_dot,blend)),"input domain")
    c0=[params[k] for k in (208,212,216)]
    c1=[params[k] for k in (224,228,232)]
    x=[sat(c+alpha*(l-c)) for l,c in zip(rgb,c1)]
    t=[sat(r*(v+params[220])) for v in x]
    y=[sat(v*c+q) for v,c,q in zip(x,c0,t)]
    z=[v+blend*(v*v-v) for v in y]
    edge=sat((1-edge_dot)**params[144]+2*g-1)
    return {"base":x,"modulation":t,"color":y,"polynomial":z,"edge":edge}
def alpha_bc1(b,t):
    p=int(t["brti_offset_hex"],16)
    u16=lambda o:struct.unpack_from("<H",b,p+o)[0]
    u32=lambda o:struct.unpack_from("<I",b,p+o)[0]
    require(b[p:p+4]==b"BRTI" and u32(0x1c)==0x1a06 and list(b[p+0x58:p+0x5c])==[2,3,4,5],"BC1 sRGB identity")
    tile=u16(0x12);bh=1<<(u32(0x34)&7)
    require(tile in (0,1) and bh<=32 and u32(0x2c)==1 and u32(0x30)==1,"BC1 layout")
    ptr=struct.unpack_from("<Q",b,p+0x70)[0]
    start=struct.unpack_from("<Q",b,ptr)[0]
    end=start+u32(0x50)
    if u16(0x16)>1:end=struct.unpack_from("<Q",b,ptr+8)[0]
    require(0<start<end<=len(b),"BC1 mip bounds")
    w,h=t["width"],t["height"];bw=(w+3)//4;hh=(h+3)//4
    out=bytearray(w*h);seen=set();three=0
    for y in range(hh):
        for x in range(bw):
            xb=x*8
            if tile==1:off=y*((bw*8+31)//32*32)+xb
            else:off=((y//(8*bh))*512*bh*((bw*8+63)//64)+(xb//64)*512*bh+((y%(8*bh))//8)*512+(xb%64//32)*256+(y%8//2)*64+(xb%32//16)*32+(y%2)*16+xb%16)
            require(off not in seen and off+8<=end-start,"BC1 block bounds");seen.add(off)
            a,c,idx=struct.unpack_from("<HHI",b,start+off)
            three+=a<=c
            for j in range(16):
                px=x*4+j%4;py=y*4+j//4
                if px<w and py<h:out[py*w+px]=0 if a<=c and (idx>>(2*j))&3==3 else 255
    return bytes(out),three
def run(root,evidence,batch,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads(evidence.read_text())
    require(m["schema"]=="acnh303-babybed-mix2-evidence-v1","evidence schema")
    prog=next(x for x in m["programs"] if x["program"]==5712)
    require(prog["variation"]==1696 and prog["fragment_sha256"]=="8d92ce830d2470dafa0879cd5e79ccf588253f8e4531a4c8f241c8938caae653","program identity")
    alb=next(x for x in prog["texture_sites"] if x["byte_offset"]==2440)
    mix=next(x for x in prog["texture_sites"] if x["byte_offset"]==2448)
    require(alb["archive_sampler"]=="_a0" and alb["component_mask"]=="rgba" and [(x["component"],x["register"]) for x in alb["candidate_component_registers"]]==[("r",2),("g",3),("b",8),("a",9)],"Albedo register mapping")
    require(mix["archive_sampler"]=="_ex0" and [(x["component"],x["register"]) for x in mix["candidate_component_registers"]]==[("r",10),("a",11)],"Mix2 mapping")
    life=prog["mix2_lifetime"]
    require(len(life["rgb_chains"])==3 and all(x["local_candidate"] for x in life["rgb_chains"]) and life["shared_blend_factor_same_writer"],"local arithmetic evidence")
    require(all(x["straight_line_candidate"] for d in life["downstream_rgb"] for x in d["intervals"]),"polynomial spans")
    require(all(x["straight_line_candidate"] for x in life["g_exponential"]["intervals"]),"edge spans")
    params={x["offset"]:x["value"] for x in m["mix2_uniform_candidates"]}
    require(set(params)=={124,144,208,212,216,220,224,228,232} and params[144]==1.0,"parameter coverage")
    plan=json.loads((batch/"manifest.json").read_text());require(plan["schema"]=="acnh303-babybed-batch-preview-v1","batch schema")
    index=json.loads((batch/"texture-index.json").read_text())["resources"]
    rows=[]
    for fabric in range(7):
        stem=f"FtrBabybedReFabric{fabric}"
        ref=next(x for x in plan["outputs"] if x["body"]==0 and x["fabric"]==fabric)
        binding=next(x for x in ref["bindings"] if x["texture"]=="mReFabric_Alb")
        rel="Model/"+stem+".Nin_NX_NVN.zs"
        _,containers=extract(root/NCA/"1"/rel,rel)
        require(len(containers)==1,"fabric BNTX count")
        c=containers[0];b=c["bntx_bytes"];require(sha(b)==binding["bntx_sha256"],"fabric source digest")
        t=next(x for x in c["native_textures"] if x["name"]=="mReFabric_Alb")
        raw,three=alpha_bc1(b,t)
        digest=binding["png_sha256"];p=batch/index[digest]["file"]
        require(sha(p.read_bytes())==digest,"PNG digest")
        with Image.open(p) as im:
            require(im.size==(t["width"],t["height"]),"PNG dimensions")
            pngalpha=im.convert("RGBA").getchannel("A").tobytes()
        row={"fabric":fabric,"width":t["width"],"height":t["height"],"three_color_blocks":three,
             "bc1_alpha_zero":raw.count(0),"bc1_alpha_opaque":raw.count(255),
             "png_alpha_zero":pngalpha.count(0),"png_alpha_opaque":pngalpha.count(255),
             "alpha_mismatch_pixels":sum(a!=c for a,c in zip(raw,pngalpha)),"native_bc1_alpha_sha256":sha(raw)}
        rows.append(row);print("BABYBED_ALBEDO_ALPHA "+json.dumps(row,separators=(",",":")))
    rel="Model/FtrBabybed.Nin_NX_NVN.zs"
    _,containers=extract(root/NCA/"1"/rel,rel);require(len(containers)==1,"base BNTX")
    c=containers[0];b=c["bntx_bytes"];t=next(x for x in c["native_textures"] if x["name"]=="mReFabric_Mix2")
    ref=next(x for x in plan["outputs"][0]["bindings"] if x["texture"]=="mReFabric_Mix2")
    require(sha(b)==ref["bntx_sha256"],"Mix2 source digest")
    info=layout(b,t);require(info["format"]==0x1e01 and info["channel_mapping"]==[2,3,3,3],"Mix2 format")
    values,_,_=decode_mip(b,info,0);rr=values[::2];gg=values[1::2]
    stats={"pixels":len(rr),"r_min":min(rr),"r_max":max(rr),"r_mean":sum(rr)/len(rr),"g_min":min(gg),"g_max":max(gg),"g_mean":sum(gg)/len(gg)}
    print("BABYBED_MIX2_FLOAT_STATS "+json.dumps(stats,separators=(",",":")))
    # Numerical regression: independent corner constraints, plus expanded
    # formula on a deterministic input grid. No texture co-registration assumed.
    tests=0;maxerr=0.0
    for a in (0,.25,.5,1):
        for r in (0,.25,.5,.75,1):
            for g in (0,.25,.5,.75,1):
                for d in (0,.25,.5,.75,1):
                    for s in (0,.5,1):
                        rgb=(.1,.5,.9);v=evaluate(rgb,a,r,g,d,s,params)
                        x=[sat((1-a)*params[224+4*i]+a*rgb[i]) for i in range(3)]
                        y=[sat(params[208+4*i]*x[i]+sat(r*(x[i]+params[220]))) for i in range(3)]
                        z=[(1-s)*y[i]+s*y[i]**2 for i in range(3)]
                        err=max(abs(v["edge"]-sat(2*g-d)),*(abs(u-vv) for u,vv in zip(v["polynomial"],z)))
                        maxerr=max(maxerr,err);require(err<1e-12,"formula regression")
                        require(all(0<=q<=1 for q in (*v["base"],*v["color"],*v["polynomial"],v["edge"])),"range")
                        tests+=1
    report={"schema":"acnh303-babybed-mix2-material-core-v1","parameters":params,"albedo_alpha":rows,
            "mix2_float_stats":stats,"synthetic_cases":tests,"max_math_error":maxerr,
            "native_hardware_uniform_mapping_verified":False,"native_runtime_verified":False,"production_render_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print("BABYBED_MIX2_CORE "+json.dumps({"cases":tests,"max_math_error":maxerr,"fabric_textures":len(rows),
        "total_alpha_mismatches":sum(x["alpha_mismatch_pixels"] for x in rows)},separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","evidence","batch","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.evidence,a.batch,a.out)
