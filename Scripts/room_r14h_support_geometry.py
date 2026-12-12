#!/usr/bin/env python3
"""R14H independent first-LOD raw geometry replay, no skin or placement claim."""
import collections,hashlib,json,struct,subprocess
from pathlib import Path
import numpy as np
from room_r14d_native_support import inventory,SUPPORT,sha,gitsha
from acnh303_media_l3 import find_leaf
def ck(x,msg):
    if not x:raise ValueError(msg)
def decode(b, diagnostics=None):
    def sp(p,n):ck(0<=p<=len(b) and 0<=n<=len(b)-p,"bounds");return b[p:p+n]
    def g(f,p):return struct.unpack("<"+f,sp(p,struct.calcsize("<"+f)))[0]
    h=lambda p:g("H",p);w=lambda p:g("I",p);u=lambda p:g("Q",p)
    def name(p):
        n=h(p);ck(0<n<=255 and sp(p+2+n,1)==b"\0","name");return sp(p+2,n).decode()
    ck(sp(0,4)==b"FRES" and w(8)==0x90000 and h(12)==0xfeff and w(0x1c)==len(b),"v9 FRES")
    r=w(0x18);ck(sp(r,4)==b"_RLT" and w(r+4)==r,"RLT")
    n=w(r+8);ck(3<=n<=16,"RLT count")
    secs=[struct.unpack("<Q4I",sp(r+16+i*24,24)) for i in range(n)]
    base=secs[1][1];ie=base+secs[1][2];vs=secs[2][1];ve=vs+secs[2][2]
    ck(0<base<ie==vs<ve<=r,"GPU layout")
    ck(h(0xdc)==1,"multiple/no FMDL")
    m=u(0x28);ck(sp(m,4)==b"FMDL","FMDL")
    nv,ns,nmat=[h(m+x) for x in (0x68,0x6a,0x6c)]
    ck(0<nv<=256 and 0<ns<=256,"count");verts=[]
    for i in range(nv):
        p=u(m+0x20)+i*0x58;ck(sp(p,4)==b"FVTX" and h(p+0x4e)==i,"FVTX")
        cnt=w(p+0x50);na,nb=sp(p+0x4c,2);ck(0<cnt<=1000000 and 0<na<=64 and 0<nb<=32,"FVTX count")
        attrs=[]
        for j in range(na):
            a=u(p+8)+j*16;attrs.append((name(u(a)),w(a+8),h(a+12),sp(a+14,1)[0]))
        pos=[x for x in attrs if x[0]=="_p0"];ck(len(pos)==1 and pos[0][1]==0x1805,"position format")
        _,_,aoff,bi=pos[0];ck(bi<nb,"buffer index")
        off=base+w(p+0x48)
        for k in range(nb):
            size=w(u(p+0x30)+16*k);stride=w(u(p+0x38)+16*k)
            ck(size==cnt*stride and vs<=off<=off+size<=ve,"vertex buffer")
            if k==bi:break
            off=(off+size+7)&~7
        ck(aoff+12<=stride,"position stride")
        v=np.ndarray((cnt,3),dtype="<f4",buffer=b,offset=off+aoff,strides=(stride,4)).copy();ck(np.isfinite(v).all(),"finite")
        verts.append((p,v,off,aoff,stride,attrs))
    rows=[];parts=[]
    for i in range(ns):
        p=u(m+0x28)+i*0x60;ck(sp(p,4)==b"FSHP" and h(p+0x50)==i,"FSHP")
        vi=h(p+0x56);mat=h(p+0x52);ck(vi<nv and mat<nmat,"shape references")
        vp,v,off,aoff,stride,attrs=verts[vi];ck(u(p+0x10)==vp,"FVTX ref")
        lod=sp(p+0x5b,1)[0];ck(lod>=1,"LOD missing")
        q=u(p+0x18);io,top,fmt,c,first=[w(q+x) for x in (0x20,0x24,0x28,0x2c,0x30)]
        ck(top==3 and fmt==1 and first==0 and c>0 and c%3==0,"unsupported index layout")
        ip=base+io;ck(base<=ip<=ip+c*2<=ie,"indices");f=np.frombuffer(sp(ip,c*2),dtype="<u2").reshape(-1,3).copy();ck(f.max()<len(v),"index range")
        bb=np.array(struct.unpack("<6f",sp(u(p+0x38),24)));lo,hi=v.min(0),v.max(0)
        def residual(l,h):
            return float(max(np.max(np.abs(l-(bb[:3]-bb[3:]))),np.max(np.abs(h-(bb[:3]+bb[3:])))))
        delta=residual(lo,hi)
        used=np.unique(f);ilo,ihi=v[used].min(0),v[used].max(0);idelta=residual(ilo,ihi)
        diag={"shape":name(u(p+8)),"all_vertices":len(v),"referenced_vertices":len(used),"skin_weight_count":sp(p+0x5a,1)[0],"base_bone_index":h(p+0x54),"lod_count":lod,"native_center":bb[:3].tolist(),"native_extent":bb[3:].tolist(),"all_min":lo.tolist(),"all_max":hi.tolist(),"referenced_min":ilo.tolist(),"referenced_max":ihi.tolist(),"all_error":delta,"referenced_error":idelta}
        if diagnostics is not None:diagnostics.append(diag)
        # Only accept actual matching bounds. Indexed-only comparison is valid for
        # LOD0 rendering; preserve original vertices but label the validation basis.
        basis="all_vertices" if delta<0.002 else "lod0_referenced_vertices" if idelta<0.002 else "unresolved"
        ck(basis!="unresolved","native bbox mismatch")
        t=v[f].astype("float64");cross=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);area=np.linalg.norm(cross,axis=1)/2
        flat=(np.ptp(t[:,:,1],axis=1)<=1e-4)&(area>1e-8);planes={}
        for y,a,dy in zip(t[flat,:,1].mean(1),area[flat],cross[flat,1]):
            k=round(float(y),4);rec=planes.setdefault(k,[0.,0.,0]);rec[0 if dy>0 else 1]+=float(a);rec[2]+=1
        rec={"shape":name(u(p+8)),"vertices":len(v),"triangles":len(f),"skin_weight_count":sp(p+0x5a,1)[0],"base_bone_index":h(p+0x54),"lod_count":lod,"exported_lod":0,"bounds_min":lo.tolist(),"bounds_max":hi.tolist(),"native_bbox_max_abs_error":min(delta,idelta),"bbox_validation_basis":basis,"all_vertex_bbox_error":delta,"referenced_vertex_bbox_error":idelta,"position_sha256":sha(v.tobytes()),"index_sha256":sha(sp(ip,c*2)),"horizontal_planes":[{"y":y,"positive_winding_area":a,"negative_winding_area":b,"triangles":n} for y,(a,b,n) in sorted(planes.items(),key=lambda kv:-sum(kv[1][:2]))[:20]],"native_support_height_verified":False}
        rows.append(rec);parts.append((rec["shape"],v,f))
    return rows,parts
def main():
    import trimesh
    inv=inventory();out=Path("room-r14h-output");out.mkdir(exist_ok=True);dest=out/"glb";dest.mkdir(exist_ok=True);results=[]
    for name in sorted(SUPPORT):
        path=inv[name]["base"]
        row={"name":name,"path":path,"native_height_verified":False,"runtime_verified":False}
        try:
            raw=Path(path).read_bytes();ref=subprocess.check_output(["git","rev-parse","HEAD:"+path],text=True).strip();ck(gitsha(raw)==ref,"git blob")
            row.update(source_sha256=sha(raw),git_blob=ref);leaves=[x["data"] for x in find_leaf(raw,path) if x["format"]=="bfres"];ck(len(leaves)==1,"one FRES expected")
            b=leaves[0];row["fres_sha256"]=sha(b);row["bbox_diagnostics"]=[];rows,parts=decode(b,row["bbox_diagnostics"]);scene=trimesh.Scene()
            for n,v,f in parts:scene.add_geometry(trimesh.Trimesh(vertices=v,faces=f,process=False),geom_name=n,node_name=n)
            p=dest/(name+".glb");p.write_bytes(scene.export(file_type="glb"));re=trimesh.load(p,force="scene",process=False);ck(sum(len(x.faces) for x in re.geometry.values())==sum(len(f) for _,v,f in parts),"reload triangles")
            row.update(status="geometry_validated",shapes=rows,glb_sha256=sha(p.read_bytes()))
        except Exception as e:
            row.update(status="unsupported_or_failed",error=str(e));(dest/(name+".glb")).unlink(missing_ok=True)
        results.append(row)
    summary={"selected":len(results),"status":dict(collections.Counter(r["status"] for r in results)),"shapes":sum(len(r.get("shapes",[])) for r in results),"triangles":sum(s["triangles"] for r in results for s in r.get("shapes",[])),"native_height_verified":0,"runtime_verified":False,"failure_reasons":dict(collections.Counter(r.get("error","") for r in results if r["status"]!="geometry_validated"))}
    (out/"geometry.json").write_text(json.dumps(results,indent=2));(out/"summary.json").write_text(json.dumps(summary,indent=2));print("R14H_GEOMETRY",json.dumps(summary))
    ck(len(results)==110 and summary["status"].get("geometry_validated",0)>0,"no real geometry")
if __name__=="__main__":main()
