#!/usr/bin/env python3
"""R15I: bind original UV0 and selected Albedo to accepted rest geometry.
Opaque preview only; no native shader or world coordinate claims.
"""
import argparse,collections,copy,hashlib,io,json,struct
from pathlib import Path
import numpy as np
from PIL import Image
import trimesh
def sha(b):return hashlib.sha256(b).hexdigest()
def uv_records(b):
    h=lambda p:struct.unpack_from("<H",b,p)[0];w=lambda p:struct.unpack_from("<I",b,p)[0];q=lambda p:struct.unpack_from("<Q",b,p)[0]
    def name(p):return b[p+2:p+2+h(p)].decode("utf8")
    assert b[:4]==b"FRES" and w(8)==0x90000 and h(0xdc)==1
    r=w(0x18);assert b[r:r+4]==b"_RLT";sec=[struct.unpack_from("<Q4I",b,r+16+24*i) for i in range(w(r+8))];base=sec[1][1];vs=sec[2][1];ve=vs+sec[2][2];m=q(0x28);arr=[]
    fmts={0x1201:("<u2",65535),0x1202:("<i2",32767),0x1205:("<f2",None),0x901:("u1",255),0x902:("i1",127),0x1705:("<f4",None)}
    for i in range(h(m+0x68)):
        p=q(m+0x20)+i*0x58;assert b[p:p+4]==b"FVTX" and h(p+0x4e)==i
        cnt=w(p+0x50);na,nb=b[p+0x4c:p+0x4e];o=base+w(p+0x48);buf=[]
        for k in range(nb):
            size=w(q(p+0x30)+16*k);st=w(q(p+0x38)+16*k);assert size==cnt*st and vs<=o<=o+size<=ve;buf.append((o,st));o=(o+size+7)&~7
        found=[]
        for j in range(na):
            a=q(p+8)+16*j
            if name(q(a))!="_u0":continue
            fmt=w(a+8);dt,div=fmts[fmt];o,st=buf[b[a+14]];at=h(a+12);ds=np.dtype(dt).itemsize;assert at+2*ds<=st
            raw=np.ndarray((cnt,2),dtype=dt,buffer=b,offset=o+at,strides=(st,ds)).copy();uv=raw.astype("<f4")
            if div is not None:uv/=div
            if dt.startswith("i") or dt.startswith("<i"):uv=np.maximum(uv,-1.)
            assert np.isfinite(uv).all();found.append((uv,fmt,sha(raw.tobytes())))
        assert len(found)==1;arr.append(found[0])
    rows={}
    for i in range(h(m+0x6a)):
        p=q(m+0x28)+i*0x60;assert b[p:p+4]==b"FSHP" and h(p+0x50)==i
        nm=name(q(p+8));assert nm not in rows;matidx=h(p+0x52);assert matidx<h(m+0x6c);mat=q(m+0x38)+matidx*0xa8;assert b[mat:mat+4]==b"FMAT";uv,fmt,rh=arr[h(p+0x56)];rows[nm]=(uv,fmt,rh,name(q(mat+8)))
    return rows
def parse_glb(b):
    assert b[:4]==b"glTF" and struct.unpack_from("<I",b,4)[0]==2 and struct.unpack_from("<I",b,8)[0]==len(b)
    n,tag=struct.unpack_from("<I4s",b,12);assert tag==b"JSON";d=json.loads(b[20:20+n]);s=20+n;bl,tag=struct.unpack_from("<I4s",b,s);assert tag==b"BIN\0" and s+8+bl==len(b);return d,b[s+8:]
def glb(d,bin):
    b=json.dumps(d,separators=(",",":"),ensure_ascii=False).encode();b+=b" "*(-len(b)%4);bin=bytes(bin)+b"\0"*(-len(bin)%4)
    return struct.pack("<4sII",b"glTF",2,12+8+len(b)+8+len(bin))+struct.pack("<I4s",len(b),b"JSON")+b+struct.pack("<I4s",len(bin),b"BIN\0")+bin
def build(src,uvs,albedos,texdir):
    d,orig=parse_glb(src);base=copy.deepcopy(d);buf=bytearray(orig);audit=[];d["materials"]=[];d["textures"]=[];d["images"]=[];d["samplers"]=[dict(wrapS=10497,wrapT=10497,magFilter=9729,minFilter=9729)];imcache={};mc={}
    def add(data):
        buf.extend(b"\0"*(-len(buf)%4));o=len(buf);buf.extend(data);i=len(d["bufferViews"]);d["bufferViews"].append(dict(buffer=0,byteOffset=o,byteLength=len(data)));return i
    for mesh in d["meshes"]:
        nm=mesh["name"];uv,fmt,rh,mat=uvs[nm];assert len(mesh["primitives"])==1;p=mesh["primitives"][0];assert d["accessors"][p["attributes"]["POSITION"]]["count"]==len(uv)
        vi=add(uv.tobytes());ai=len(d["accessors"]);d["accessors"].append(dict(bufferView=vi,componentType=5126,count=len(uv),type="VEC2",min=uv.min(0).tolist(),max=uv.max(0).tolist()));p["attributes"]["TEXCOORD_0"]=ai
        hits=[x for x in albedos if x["material"]==mat];assert len(hits)<=1
        selected=hits[0]["selected"] if hits else None
        if mat not in mc:
            material=dict(name=mat,pbrMetallicRoughness=dict(metallicFactor=0.,roughnessFactor=1.),alphaMode="OPAQUE",extras=dict(preview_only=True,native_shader_verified=False))
            if selected:
                f=selected["file"];b=(texdir/f).read_bytes()
                with Image.open(io.BytesIO(b)) as im:assert sha(im.tobytes())==selected["pixel_sha256"]
                if f not in imcache:
                    ii=len(d["images"]);d["images"].append(dict(bufferView=add(b),mimeType="image/png",name=f));ti=len(d["textures"]);d["textures"].append(dict(source=ii,sampler=0));imcache[f]=ti
                material["pbrMetallicRoughness"]["baseColorTexture"]=dict(index=imcache[f],texCoord=0)
            else:
                material["pbrMetallicRoughness"]["baseColorFactor"]=[.65,.65,.65,1.];material["extras"]["missing_albedo_neutral_preview"]=True
            mc[mat]=len(d["materials"]);d["materials"].append(material)
        p["material"]=mc[mat]
        audit.append(dict(shape=nm,material=mat,uv_format=hex(fmt),vertices=len(uv),raw_uv_sha256=rh,decoded_uv_sha256=sha(uv.tobytes()),albedo=selected,uv_min=uv.min(0).tolist(),uv_max=uv.max(0).tolist()))
    assert set(uvs)=={r["shape"] for r in audit};d["buffers"][0]["byteLength"]=len(buf);out=glb(d,buf);rd,rb=parse_glb(out)
    assert rb[:len(orig)]==orig and rd["accessors"][:len(base["accessors"])]==base["accessors"] and rd["bufferViews"][:len(base["bufferViews"])]==base["bufferViews"] and rd["nodes"]==base["nodes"]
    for mesh,a in zip(rd["meshes"],audit):
        p=mesh["primitives"][0];acc=rd["accessors"][p["attributes"]["TEXCOORD_0"]];v=rd["bufferViews"][acc["bufferView"]];assert sha(rb[v["byteOffset"]:v["byteOffset"]+v["byteLength"]])==a["decoded_uv_sha256"]
        if a["albedo"]:
            mat=rd["materials"][p["material"]];t=rd["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]];im=rd["images"][t["source"]];v=rd["bufferViews"][im["bufferView"]]
            with Image.open(io.BytesIO(rb[v["byteOffset"]:v["byteOffset"]+v["byteLength"]])) as x:assert sha(x.tobytes())==a["albedo"]["pixel_sha256"]
    return out,audit
def main(assets,geometry,textures,out):
    out.mkdir(parents=True,exist_ok=True);dest=out/"glb";dest.mkdir(exist_ok=True)
    evb=(assets/"asset_evidence.json").read_bytes();assert sha(evb)=="60cde00c31d16dd4dc34008b575dfa16dc4139aa6e3f067dee4fceebe0c72d5b";ev=json.loads(evb)
    pb=(textures/"pilot_albedo_candidates.json").read_bytes();assert sha(pb)=="8789011c8e7cfd6b8a8eec90488395a11a7293483ddd23f43f471edda561bee8";p=json.loads(pb)
    grows=json.loads((geometry/"geometry.json").read_text());gidx={r["model"]:r for r in grows};rows=[];cnt=collections.Counter();formats=collections.Counter();uvcache={}
    for r in p:
        n=r["model"];row=dict(npc=r["npc"],ordinal=r["ordinal"],model=n,status="missing_geometry",runtime_verified=False);rows.append(row)
        src=geometry/"glb"/(n+".glb")
        if not src.exists():continue
        sb=src.read_bytes();assert sha(sb)==gidx[n]["glb_sha256"]
        if n not in uvcache:
            m,=[m for a in ev if a["model"]==n and a["role"]=="base" for m in a["leaves"] if m["format"]=="bfres" and "skeleton" in m];b=(assets/"raw"/m["file"]).read_bytes();assert sha(b)==m["sha256"]==gidx[n]["source_sha256"];uvcache[n]=uv_records(b)
        data,audit=build(sb,uvcache[n],r["material_albedo_candidates"],textures/"png");fn=f"{r['npc']}-{r['ordinal']:02d}-{n}.glb";f=dest/fn;f.write_bytes(data)
        a=trimesh.load(src,force="scene",process=False);b=trimesh.load(f,force="scene",process=False);assert sum(len(g.faces) for g in a.geometry.values())==sum(len(g.faces) for g in b.geometry.values()) and np.allclose(a.bounds,b.bounds,rtol=0,atol=1e-6)
        row.update(status="albedo_preview_validated",file=fn,sha256=sha(data),shapes=audit);cnt["instances"]+=1;cnt["shapes"]+=len(audit);cnt["textured_shapes"]+=sum(x["albedo"] is not None for x in audit);cnt["neutral_shapes"]+=sum(x["albedo"] is None for x in audit);formats.update(x["uv_format"] for x in audit)
    assert len(rows)==43 and cnt==dict(instances=42,shapes=61,textured_shapes=55,neutral_shapes=6) and len(uvcache)==40 and sum(len(v) for v in uvcache.values())==58,cnt
    report=dict(cnt,unique_models=len(uvcache),unique_uv_shapes=sum(len(v) for v in uvcache.values()),uv_formats=dict(formats),missing=[r["model"] for r in rows if r["status"]=="missing_geometry"],native_shader_verified=False,uv_convention="raw U,V as glTF TEXCOORD_0; visual orientation not runtime validated",sampler="repeat linear candidate",runtime_verified=False)
    for name,o in [("report.json",report),("color_geometry.json",rows)]:(out/name).write_text(json.dumps(o,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--assets",type=Path,required=True);p.add_argument("--geometry",type=Path,required=True);p.add_argument("--textures",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.assets,a.geometry,a.textures,a.out)
