#!/usr/bin/env python3
"""R14J independent four-model native bone-space bounds and static rest replay."""
import json,struct,hashlib,subprocess
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import trimesh
from acnh303_media_l3 import find_leaf
from acnh303_round24_real_skeleton import read_model_leaf
from room_r14d_native_support import inventory
NAMES=["FtrFishHirame","FtrFishMaguro","FtrFishSuzuki","FtrWashingmachineDrum"]
def sha(b):return hashlib.sha256(b).hexdigest()
def ck(x,m):
    if not x:raise ValueError(m)
def decode(b,s):
    def sp(p,n):ck(0<=p<=len(b) and 0<=n<=len(b)-p,"span");return b[p:p+n]
    def g(f,p):return struct.unpack("<"+f,sp(p,struct.calcsize("<"+f)))[0]
    h=lambda p:g("H",p);w=lambda p:g("I",p);u=lambda p:g("Q",p)
    def name(p):n=h(p);ck(0<n<=255 and sp(p+2+n,1)==b"\0","name");return sp(p+2,n).decode()
    ck(sp(0,4)==b"FRES" and w(8)==0x90000 and h(12)==0xfeff and w(0x1c)==len(b),"v9")
    r=w(0x18);ck(sp(r,4)==b"_RLT" and w(r+4)==r,"RLT")
    secs=[struct.unpack("<Q4I",sp(r+16+24*i,24)) for i in range(w(r+8))];base=secs[1][1];ie=base+secs[1][2];vs=secs[2][1];ve=vs+secs[2][2];ck(base<ie==vs<ve<=r,"GPU")
    ck(h(0xdc)==1,"FMDL count");m=u(0x28);ck(sp(m,4)==b"FMDL","FMDL");arrays=[]
    for i in range(h(m+0x68)):
        p=u(m+0x20)+i*0x58;ck(sp(p,4)==b"FVTX" and h(p+0x4e)==i,"FVTX")
        na,nb=sp(p+0x4c,2);cnt=w(p+0x50);off=base+w(p+0x48);buf=[]
        for k in range(nb):
            size=w(u(p+0x30)+16*k);st=w(u(p+0x38)+16*k);ck(size==cnt*st and vs<=off<=off+size<=ve,"vertex span");buf.append((off,st));off=(off+size+7)&~7
        ar={}
        for k in range(na):
            a=u(p+8)+16*k;nm=name(u(a))
            if nm not in ("_p0","_i0","_w0"):continue
            fmt=w(a+8);at=h(a+12);bi=sp(a+14,1)[0];dt,n={0x1805:("<f4",3),0xb03:("u1",4),0x903:("u1",2),0x203:("u1",1),0xb01:("u1",4),0x901:("u1",2)}[fmt];o,st=buf[bi];ds=np.dtype(dt).itemsize;ck(at+ds*n<=st,"stride");ar[nm]=np.ndarray((cnt,n),dtype=dt,buffer=b,offset=o+at,strides=(st,ds)).copy()
        arrays.append(ar)
    ck(s["rotation_mode_by_skeleton_flags"]=="euler_xyz","rotation mode")
    W=[]
    for x in s["bones"]:
        M=np.eye(4);M[:3,:3]=Rotation.from_euler("xyz",x["rotation"][:3]).as_matrix()@np.diag(x["scale"]);M[:3,3]=x["position"];W.append(M if x["parent"]==-1 else W[x["parent"]]@M)
    # FtrLavalamp source-scoped compensation, verified against original inverse bind.
    # Translation continues to inherit parent scale; only the linear part is compensated.
    if hashlib.sha256(b).hexdigest()=="790a2692bd7e571dad7778eebb196a460b182883379ec7ac58a62e5fc0fce8e6":
        x=s["bones"][2];ck(x["parent"]==1 and len(W)==7 and not any(y["parent"]==2 for y in s["bones"]),"lava lamp source skeleton")
        local=Rotation.from_euler("xyz",x["rotation"][:3]).as_matrix()@np.diag(x["scale"])
        W[2][:3,:3]=W[1][:3,:3]@np.diag(1/np.array(s["bones"][1]["scale"]))@local
    W=np.asarray(W);mapping=np.array(s["matrix_to_bone_indices"],dtype=int);smooth=s["smooth_count"];inv=np.array([np.vstack([np.array(x["matrix3x4_row_major_raw_f32"]).reshape(3,4),[0,0,0,1]]) for x in s["inverse_model_matrices"]]).reshape(-1,4,4);ck(len(inv)==smooth and len(mapping)==smooth+s["rigid_count"] and (not len(mapping) or (mapping.min()>=0 and mapping.max()<len(W))),"mapping")
    resid=float(np.max(abs(W[mapping[:smooth]]@inv-np.eye(4)))) if smooth else None;ck(resid is None or resid<1e-5,"inverse rest")
    def err(v,bb):return float(max(np.max(abs(v.min(0)-bb[:3]+bb[3:])),np.max(abs(v.max(0)-bb[:3]-bb[3:]))))
    rows=[];sc=trimesh.Scene()
    for i in range(h(m+0x6a)):
        p=u(m+0x28)+i*0x60;ck(sp(p,4)==b"FSHP" and h(p+0x50)==i,"FSHP");ar=arrays[h(p+0x56)];q=u(p+0x18);io,top,fmt,c,first=[w(q+x) for x in (0x20,0x24,0x28,0x2c,0x30)];ck(top==3 and fmt in (1,2) and c>0 and c%3==0 and first==0,"index layout");sz=c*(2 if fmt==1 else 4);ck(base<=base+io<=base+io+sz<=ie,"index span");f=np.frombuffer(sp(base+io,sz),dtype="<u2" if fmt==1 else "<u4").reshape(-1,3).copy()
        bb=np.array(struct.unpack("<6f",sp(u(p+0x38),24)));skin=sp(p+0x5a,1)[0];bone=h(p+0x54);v=ar["_p0"].astype("float64");ck(f.max()<len(v) and np.isfinite(v).all(),"vertex validity");vh=np.column_stack([v,np.ones(len(v))]);rawerr=err(v,bb);resterr=None
        if skin>1:
            idx=ar["_i0"][:,:skin];wt=ar["_w0"][:,:skin];ck(idx.shape==wt.shape and (wt.sum(1)==255).all(),"active weights");active=wt>0;ck(idx[active].max()<smooth,"smooth index");safe=np.where(active,idx,0);loc=np.einsum("nkij,nj->nki",inv[safe],vh);delta=err(loc[:,:,:3][active],bb);res=np.einsum("nkij,nkj->nki",W[mapping[safe]],loc);out=(res[:,:,:3]*(wt/255.)[:,:,None]).sum(1);resterr=float(np.max(abs(out-v)));ck(resterr<1e-5,"rest pose");basis="inverse_bind_influence_union"
        elif skin==1:
            idx=ar["_i0"][:,0];ck(idx.min()>=smooth and idx.max()<len(mapping),"rigid index");delta=rawerr;out=np.einsum("nij,nj->ni",W[mapping[idx]],vh)[:,:3];basis="rigid_local_vertex_bounds"
        else:
            ck(bone<len(W),"shape bone");delta=rawerr;out=(vh@W[bone].T)[:,:3];basis="shape_bone_local_vertex_bounds"
        # Some native AABBs include all declared bone slots, including zero weights.
        # The skinning result itself still uses the original weights.
        if skin>1 and delta>=.002 and idx.max()<smooth:
            declared=np.einsum("nkij,nj->nki",inv[idx],vh)[:,:,:3]
            delta=err(declared.reshape(-1,3),bb);basis="inverse_bind_declared_slot_union"
        ck(delta<.002 and np.isfinite(out).all(),"native bbox mismatch");n=name(u(p+8));sc.add_geometry(trimesh.Trimesh(vertices=out,faces=f,process=False),geom_name=n,node_name=n)
        rows.append({"shape":n,"triangles":len(f),"vertices":len(v),"skin_weight_count":skin,"raw_bbox_error":rawerr,"native_bbox_max_abs_error":delta,"bbox_validation_basis":basis,"rest_position_error":resterr,"native_height_verified":False})
    return sc,rows,resid
RIGID_NAMES=["FtrBeddesk","FtrBlockChest","FtrIronwoodChest","FtrIronwoodTableM","FtrOfficeCabinet","FtrOrientalChest","FtrRefrigeratorMini","FtrRobotarm","FtrSafebox","FtrServingcart","FtrVintageChest","FtrWoodenChest"]
def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--rigid",action="store_true");a=p.parse_args()
    names=RIGID_NAMES if a.rigid else NAMES
    out=Path("room-r14k-output" if a.rigid else "room-r14j-output");out.mkdir(exist_ok=True);inv=inventory();rows=[]
    for n in names:
        path=inv[n]["base"];raw=Path(path).read_bytes();blob=hashlib.sha1(("blob %d\0"%len(raw)).encode()+raw).hexdigest();ck(blob==subprocess.check_output(["git","rev-parse","HEAD:"+path],text=True).strip(),"Git blob")
        b,= [x["data"] for x in find_leaf(raw,path) if x["format"]=="bfres"];s=read_model_leaf(b,path);sc,rs,resid=decode(b,s);glb=out/(n+".glb");glb.write_bytes(sc.export(file_type="glb"));re=trimesh.load(glb,force="scene",process=False);ck(sum(len(x.faces) for x in re.geometry.values())==sum(x["triangles"] for x in rs) and np.max(abs(sc.bounds-re.bounds))<1e-5,"reload")
        rows.append({"model":n,"source_sha256":sha(raw),"source_git_blob":blob,"fres_sha256":sha(b),"glb_sha256":sha(glb.read_bytes()),"inverse_rest_max_error":resid,"shapes":rs,"runtime_verified":False,"native_height":None})
    (out/"skin_report.json").write_text(json.dumps(rows,indent=2));summary={"models":len(rows),"shapes":sum(len(x["shapes"]) for x in rows),"triangles":sum(s["triangles"] for x in rows for s in x["shapes"]),"max_bbox_error":max(s["native_bbox_max_abs_error"] for x in rows for s in x["shapes"]),"native_height_verified":0};print("R14J",json.dumps(summary));ck(summary["models"]==len(names),"model count");ck(a.rigid or (summary["shapes"]==18 and summary["triangles"]==4078),"known replay")
if __name__=="__main__":main()
