#!/usr/bin/env python3
"""R14E: immutable native model metadata, variants, and actual pilot GLB geometry.
No runtime placement, variant selection, or support height claims."""
import argparse, collections, hashlib, json, math, re, struct, subprocess, tempfile
from pathlib import Path
from room_r14d_native_support import SUPPORT, PILOT, ANT, PREFIX, SUFFIX, inventory, gitsha, sha
from acnh_formats import detect, decompress, parse_sarc
from acnh303_round20_fres_arrays import u16,u32,u64,bounded,string_at,decode_dictionary
from acnh303_media_l3 import validate_glb
from acnh303_round24_real_skeleton import read_model_leaf
from acnh303_round47_cedar_fmat import parse_fres
# R14D independently retrieved base source hashes for pilot support samples.
BASE_PIN={"FtrDrawingTable":"c26851ef1294eef4d70c19848e2a8da104734792ede8ff27e31057eda6005908","FtrIronTableM":"dc39a0d1bd56707d276a398ed2cb1be9f41436b7ddb160e6d1254331a044c240","FtrIronwoodCupboard":"a4d2a2caeb4226b7663046d73d447a6dc6fc622962d4228eacffca7f4985f595","FtrIronwoodTableM":"e116d9a867ac214310849f4e893a88cf744079fa7bce25b25014fbbfc0b62084","FtrKitchenFlame":"dde78ad1f7dd67c1c74b36751e7fc6601962f8c3400bb9229a0062f37efe3be5","FtrOfficeTable":"d9653a1e68516ef61f3405ddbc8a6faec9ec78a29bfcc75a71bfb17e1b38384a","FtrRefrigeratorMini":"17648e91fa07d5dc345278611414467cab3e00a275f6e5de6e90594f33cf7932","FtrBambooBasket":"afd98c4bbbc01094fd58261d8d55f2430c1680fed0d68f20f7907a753a801d3c","FtrBambooCandle":"58f45782a4d18b4778318731752378c48a11653852ad1d5900433ce69e79cbba","FtrBambooCarstop":"8c089e0db0450b6c4eb28763f31641b2e4d96a855548338e791a908cabad21c3","FtrCushionJapan":"fe23aa6bb1e982a5cd7d378736596a330b34d82ac118b8996508d12c8aaa5009","FtrCushionJapanPile":"4900f5b024711a4d46d9eb0d0e05ba6f619c14cee820badf2adbabf03612354c","FtrFuton":"d3559389f7f7d6821c41fe3cae36e8ede6eca73a95bafa3c1c892f251db445a8","FtrIrori":"37baebb8f476c18db1490018106d58c7a48b7a707e71f6cf21e7c3dbe50fa602","FtrScreenByoubu":"221b568b744c0e8232692734daed23ffad2cc337c8202089bd0232c8b4c6e67a"}
TERMS=re.compile(r"locator|support|putheight|placeheight|tableheight|topheight|surfaceheight|putpos|placepos",re.I)
def save(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def leaves(b,name,depth=0):
    if depth>5:raise ValueError("container depth")
    k=detect(b)
    if k in ("zstd","yaz0"):
        x,_=decompress(b);yield from leaves(x,name,depth+1)
    elif k=="sarc":
        _,ms=parse_sarc(b)
        for n,x in ms:yield from leaves(x,name+"/"+n,depth+1)
    else:yield name,k,b
def dicts(b,base,start,end):
    hits=[]
    for f in range(start,end,8):
        p=u64(b,base+f)
        if not p or not bounded(b,p,24) or b[p:p+4] not in (b"_DIC",b"\0\0\0\0"):continue
        n=u32(b,p+4)
        if not 0<n<=4096:continue
        d=decode_dictionary(b,p,n)
        if d["status"]!="count_and_name_keys_confirmed":continue
        keys=[string_at(b,u64(b,p+8+i*16+8)) for i in range(1,n+1)]
        hits.append({"field_offset":hex(f),"target":p,"count":n,"keys":keys})
    return hits
def inspect(b):
    if not bounded(b,0,0xf0) or b[:4]!=b"FRES" or u16(b,0xc)!=0xfeff:raise ValueError("not Switch FRES")
    major=u32(b,8)>>16
    if major!=9:raise ValueError("only confirmed v9 layout supported")
    count=u16(b,0xdc);mp=u64(b,0x28)
    if count>128 or (count and not bounded(b,mp,count*0x78)):raise ValueError("model span")
    info={"version":hex(u32(b,8)),"model_count":count,"fres_sha256":sha(b),"header_size_candidate":u32(b,0x1c),"header_prefix_hex":b[:0xf0].hex(),"header_dictionaries":dicts(b,0,0x20,0xd8),"models":[],"embedded_bntx_magic_count":b.count(b"BNTX"),"geometry_magic_counts":{m.decode():b.count(m) for m in (b"FSHP",b"FVTX",b"FSKL",b"FMAT")}}
    for i in range(count):
        p=mp+i*0x78
        if b[p:p+4]!=b"FMDL":raise ValueError("FMDL stride")
        udptr=u64(b,p+0x48);udic=u64(b,p+0x50);udcount=u16(b,p+0x6e)
        info["models"].append({"name":string_at(b,u64(b,p+8)),"fmdl_offset":p,"header_sha256":sha(b[p:p+0x78]),"header_hex":b[p:p+0x78].hex(),"dictionaries":dicts(b,p,8,0x60),"userdata_layout_candidate":{"array_ptr":udptr,"dictionary_ptr":udic,"count_raw":udcount,"dictionary":decode_dictionary(b,udic,udcount) if udic and udcount<=4096 else None,"semantic_verified":False}})
    hits=[]
    for m in re.finditer(rb"[A-Za-z_][A-Za-z0-9_./:-]{3,127}\x00",b):
        p=m.start();n=m.end()-p-1
        if p>=2 and u16(b,p-2)==n:
            name=m.group()[:-1].decode("ascii")
            if TERMS.search(name):hits.append({"offset":p-2,"name":name})
    info["locator_string_candidates"]=hits[:500]
    # External-file labels remain candidates: preserve pointer fields and dictionary keys.
    info["external_file_dictionary_candidates"]=[d for d in info["header_dictionaries"] if int(d["field_offset"],16)>=0xa0]
    return info
def glb_metrics(path):
    import numpy as np, trimesh
    valid=validate_glb(path)
    scene=trimesh.load(path,force="scene",process=False)
    mesh=scene.to_geometry()
    v=np.asarray(mesh.vertices,dtype=float); f=np.asarray(mesh.faces)
    if v.ndim!=2 or v.shape[1]!=3 or not len(v) or not len(f) or not np.isfinite(v).all():raise ValueError("empty/nonfinite geometry")
    t=v[f];cross=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);a=np.linalg.norm(cross,axis=1)/2
    # Y-up GLB, both windings; broad flat geometry is NOT native support semantic evidence.
    yr=np.ptp(t[:,:,1],axis=1);eps=max(float(np.ptp(v[:,1]))*1e-5,1e-7)
    mask=(yr<=eps)&(a>0)
    groups={}
    for y,area in zip(t[mask,:,1].mean(axis=1),a[mask]):
        k=round(float(y)/eps)*eps
        g=groups.setdefault(k,[0,0.0]);g[0]+=1;g[1]+=float(area)
    planes=[{"y_glb":k,"triangles":n,"triangle_area_sum":area} for k,(n,area) in sorted(groups.items(),key=lambda kv:kv[1][1],reverse=True)[:20]]
    return {**valid,"vertices":len(v),"triangles":len(f),"bounds_min":v.min(axis=0).tolist(),"bounds_max":v.max(axis=0).tolist(),"horizontal_plane_candidates":planes,"native_height_verified":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["prepare","audit","geometry","raw"]);p.add_argument("--out",default="room-r14e-output");p.add_argument("--wmdlt");a=p.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    inv=inventory();sources=[]
    for name,i in inv.items():
        if i["base"]:sources.append((name,"base",i["base"]))
        for path in i["variants"]:sources.append((name,"variant",path))
    paths=sorted(set(s[2] for s in sources))
    if a.mode=="prepare":
        print("\n".join("/"+x for x in paths));return
    if a.mode=="audit":
        tree={}
        for line in subprocess.check_output(["git","ls-tree","-r","HEAD","--",PREFIX],text=True).splitlines():
            h,path=line.split("\t",1);tree[path]=h.split()[2]
        rows=[]
        for name,role,path in sources:
            row={"model":name,"role":role,"support_model":name in SUPPORT,"path":path,"runtime_verified":False}
            try:
                raw=Path(path).read_bytes();row.update(source_sha256=sha(raw),git_blob_sha1=gitsha(raw),source_bytes=len(raw))
                if row["git_blob_sha1"]!=tree[path]:raise ValueError("Git blob changed")
                if role=="base" and name in BASE_PIN and row["source_sha256"]!=BASE_PIN[name]:raise ValueError("R14D SHA changed")
                row["members"]=[]
                for member,k,b in leaves(raw,path):
                    m={"name":member,"kind":k,"bytes":len(b),"sha256":sha(b)}
                    if k=="bfres":
                        try:m["fres"]=inspect(b)
                        except Exception as e:m["parse_error"]=str(e)
                    row["members"].append(m)
                fs=[x["fres"] for x in row["members"] if "fres" in x]
                errors=[x for x in row["members"] if "parse_error" in x]
                row["status"]="fres_parse_error" if errors else ("geometry_fres" if any(x["model_count"] for x in fs) else ("meshless_bntx_fres" if any(x["embedded_bntx_magic_count"] for x in fs) else "other_container"))
            except Exception as e:row.update(status="source_error",error=str(e))
            rows.append(row)
        params=[]
        for path in subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD"],text=True).splitlines():
            if "/1/Model/" in path:continue
            stem=Path(path).name.split(".")[0]
            if stem in BASE_PIN and "/1/" in path:params.append(path)
        save(out/"metadata.json",rows);save(out/"pilot_exact_stem_nonmodel_paths.json",params)
        summary={"sources":len(rows),"base":sum(x["role"]=="base" for x in rows),"support_variants":sum(x["role"]=="variant" and x["support_model"] for x in rows),"all_variants":sum(x["role"]=="variant" for x in rows),"status":dict(collections.Counter(x["status"] for x in rows)),"variant_status":dict(collections.Counter(x["status"] for x in rows if x["role"]=="variant")),"locator_string_hits":sum(len(m["fres"]["locator_string_candidates"]) for r in rows for m in r.get("members",[]) if "fres" in m),"external_dictionary_nonempty":sum(bool(d["count"]) for r in rows for m in r.get("members",[]) if "fres" in m for d in m["fres"]["external_file_dictionary_candidates"]),"exact_stem_nonmodel_path_count":len(params),"runtime_verified":False,"native_height_verified":0}
        save(out/"metadata_summary.json",summary);print("R14E_METADATA",json.dumps(summary))
        assert len(rows)==len(paths) and summary["support_variants"]==496 and summary["all_variants"]==510
        assert not any(x["status"]=="source_error" for x in rows)
    elif a.mode=="raw":
        dest=out/"pilot-originals";dest.mkdir(exist_ok=True);rows=[]
        for name,expected in sorted(BASE_PIN.items()):
            path=inv[name]["base"];raw=Path(path).read_bytes()
            if sha(raw)!=expected:raise ValueError("R14D SHA changed: "+name)
            bs=[(member,b) for member,k,b in leaves(raw,path) if k=="bfres" and inspect(b)["model_count"]>0]
            if len(bs)!=1:raise ValueError("not one actual geometry leaf: "+name)
            member,b=bs[0]
            rawfile=dest/(name+".zs");fresfile=dest/(name+".bfres")
            rawfile.write_bytes(raw);fresfile.write_bytes(b)
            rows.append({"name":name,"path":path,"member":member,"compressed":rawfile.name,"source_sha256":sha(raw),"source_git_blob_sha1":gitsha(raw),"bfres":fresfile.name,"bfres_sha256":sha(b),"bfres_bytes":len(b)})
        save(out/"pilot_originals.json",rows)
        print("R14E_RAW",json.dumps({"source_models":len(rows),"source_bytes":sum((dest/x["compressed"]).stat().st_size for x in rows),"fres_bytes":sum(x["bfres_bytes"] for x in rows)}))
        assert len(rows)==15
    else:
        assert a.wmdlt and Path(a.wmdlt).is_file()
        dest=out/"glb";dest.mkdir(exist_ok=True);rows=[]
        for name,expected in sorted(BASE_PIN.items()):
            row={"name":name,"ant00":name in ANT,"pilot_support":name in PILOT,"native_height_verified":False}
            try:
                path=inv[name]["base"];raw=Path(path).read_bytes()
                assert sha(raw)==expected
                row.update(path=path,source_sha256=sha(raw))
                bs=[b for _,k,b in leaves(raw,path) if k=="bfres" and inspect(b)["model_count"]>0]
                assert len(bs)==1
                row["fres_sha256"]=sha(bs[0])
                with tempfile.TemporaryDirectory() as tmp:
                    inp=Path(tmp)/"input.bfres";inp.write_bytes(bs[0])
                    output=dest/(name+".glb")
                    proc=subprocess.run([a.wmdlt,"DECODE",str(inp),"--dest",str(output.resolve())],capture_output=True,timeout=120)
                    row.update(exit_code=proc.returncode,stdout_tail=proc.stdout.decode("utf8","replace")[-800:],stderr_tail=proc.stderr.decode("utf8","replace")[-800:])
                    if proc.returncode or not output.is_file():raise ValueError("no successful converter output")
                    row["geometry"]=glb_metrics(output)
                    row.update(output=output.name,output_sha256=sha(output.read_bytes()),status="geometry_verified")
            except Exception as e:
                row.update(status="failed",error=str(e));(dest/(name+".glb")).unlink(missing_ok=True)
            rows.append(row)
        summary={"selected":len(rows),"geometry_verified":sum(x["status"]=="geometry_verified" for x in rows),"ant00_geometry_verified":sum(x["status"]=="geometry_verified" and x["ant00"] for x in rows),"pilot_geometry_verified":sum(x["status"]=="geometry_verified" and x["pilot_support"] for x in rows),"native_height_verified":0,"runtime_verified":False}
        save(out/"geometry.json",rows);save(out/"geometry_summary.json",summary)
        print("R14E_GEOMETRY",json.dumps(summary));assert summary["geometry_verified"]>0
if __name__=="__main__":main()
