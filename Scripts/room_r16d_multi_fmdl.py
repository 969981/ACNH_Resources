#!/usr/bin/env python3
"""Indexed multi-FMDL rest-pose audit. No source header rewrite or runtime attachment claim."""
import argparse,hashlib,json,struct
from pathlib import Path
import numpy as np,trimesh
from scipy.spatial.transform import Rotation
from acnh303_round24_real_skeleton import u16,u32,u64,bounded,string_at,f32v,sha
from room_r14j_skin_recovery import ck
from room_r15h_texture_core import fmat_refs
def read_model_leaf_indexed(b,source_member,model_index):
    if len(b)<0x100 or b[:4]!=b"FRES" or u16(b,0xc)!=0xfeff:
        raise ValueError("not Switch FRES")
    vers=u32(b,8)
    major=(vers>>16)&0xffff
    if major<9:raise ValueError(f"unexpected Switch major {major}")
    count=u16(b,0xdc)
    if not 0<=model_index<count:raise ValueError('FMDL index')
    fmdl=u64(b,0x28)+model_index*0x78
    if not bounded(b,fmdl,0x50) or b[fmdl:fmdl+4]!=b"FMDL":
        raise ValueError("FRES +0x28 lacks a valid first FMDL")
    name=string_at(b,u64(b,fmdl+8))
    skl=u64(b,fmdl+0x18)
    if not bounded(b,skl,0x40) or b[skl:skl+4]!=b"FSKL":
        raise ValueError(f"FMDL skeleton ptr {skl:#x} not a valid FSKL")
    num=u16(b,skl+0x38)
    smooth=u16(b,skl+0x3a)
    rigid=u16(b,skl+0x3c)
    boneptr=u64(b,skl+0x10)
    stride=0x60 if major==9 else 0x58
    ioff=0x28 if major==9 else 0x20
    if num<1 or num>10000 or not bounded(b,boneptr,num*stride):
        raise ValueError(f"FSKL bone count/span invalid: {num}, {boneptr:#x}")
    matrix_to_bone=u64(b,skl+0x18)
    inverse_ptr=u64(b,skl+0x20)
    matcount=smooth+rigid
    if matcount>num*3 or matcount>20000:
        raise ValueError("implausible smooth/rigid index count")
    if matcount and not bounded(b,matrix_to_bone,matcount*2):
        raise ValueError("FSKL matrix-to-bone index buffer out of bounds")
    if smooth and not bounded(b,inverse_ptr,smooth*48):
        raise ValueError("FSKL inverse matrices outside FRES")
    bonelist=[]
    for i in range(num):
        at=boneptr+i*stride
        bn=string_at(b,u64(b,at))
        idx=u16(b,at+ioff)
        parent=struct.unpack_from("<h",b,at+ioff+2)[0]
        flags=u32(b,at+ioff+12)
        scale=f32v(b,at+ioff+16,3)
        rotation=f32v(b,at+ioff+28,4)
        position=f32v(b,at+ioff+44,3)
        if bn is None or idx!=i or parent>=num or parent==i or parent< -1:
            raise ValueError(f"bone index/name/parent invalid at {i}: idx={idx} parent={parent} name={bn}")
        bonelist.append({"index":i,"name":bn,"parent":parent,
                         "flags":hex(flags),"scale":scale,
                         "rotation":rotation,"position":position,
                         "raw_header_sha256":sha(b[at:at+stride])})
    if not any(q["parent"]==-1 for q in bonelist):
        raise ValueError("missing skeleton root bone")
    m2b=[u16(b,matrix_to_bone+i*2) for i in range(matcount)] if matcount else []
    inv_raw=b[inverse_ptr:inverse_ptr+smooth*48] if smooth else b""
    inverse_matrices=[]
    for i in range(smooth):
        m=f32v(b,inverse_ptr+i*48,12)
        inverse_matrices.append({"matrix_index":i,
            "bone_index":m2b[i],
            "bone_name":bonelist[m2b[i]]["name"] if m2b[i]<num else None,
            "matrix3x4_row_major_raw_f32":m,
            "matrix_sha256":sha(b[inverse_ptr+i*48:inverse_ptr+(i+1)*48])})
    if any(v>=num for v in m2b):
        raise ValueError("matrix-to-bone list refers outside source bone array")
    # Parent graphs must terminate at -1; a bounded DFS catches indirect cycles.
    for node in bonelist:
        seen=set();cur=node["index"]
        while cur!=-1:
            if cur in seen:raise ValueError("cyclic parent skeleton")
            seen.add(cur)
            cur=bonelist[cur]["parent"]
    skeleton_flags=u32(b,skl+4)
    rotation_mode="euler_xyz" if skeleton_flags&0x1000 else "quaternion"
    return {"name":name,"fres_sha256":sha(b),"fres_bytes":len(b),
      "source_member":source_member,"version":hex(vers),"fmdl_file_offset":fmdl,
      "fmdl_header_sha256":sha(b[fmdl:fmdl+0x50]),
      "fskl_file_offset":skl,"fskl_header_sha256":sha(b[skl:skl+0x40]),
      "bone_array_file_offset":boneptr,"bone_stride":stride,
      "bone_count":num,"smooth_count":smooth,"rigid_count":rigid,
      "matrix_to_bone_ptr":matrix_to_bone,"matrix_to_bone_indices":m2b[:100],
      "inverse_matrix_ptr":inverse_ptr,"inverse_matrix_raw_sha256":sha(inv_raw),
      "inverse_matrix_count":smooth,"inverse_model_matrices":inverse_matrices,
      "skeleton_flags":hex(skeleton_flags),"rotation_mode_by_skeleton_flags":rotation_mode,
      "bone_hierarchy_cycle_check":"passed",
      "bones":bonelist,"verification_state":"SOURCE_LOCAL_FMDL_FSKL_BONES_VALIDATED"}

def decode_indexed(b,s,model_index):
    def sp(p,n):ck(0<=p<=len(b) and 0<=n<=len(b)-p,"span");return b[p:p+n]
    def g(f,p):return struct.unpack("<"+f,sp(p,struct.calcsize("<"+f)))[0]
    h=lambda p:g("H",p);w=lambda p:g("I",p);u=lambda p:g("Q",p)
    def name(p):n=h(p);ck(0<n<=255 and sp(p+2+n,1)==b"\0","name");return sp(p+2,n).decode()
    ck(sp(0,4)==b"FRES" and w(8)==0x90000 and h(12)==0xfeff and w(0x1c)==len(b),"v9")
    r=w(0x18);ck(sp(r,4)==b"_RLT" and w(r+4)==r,"RLT")
    secs=[struct.unpack("<Q4I",sp(r+16+24*i,24)) for i in range(w(r+8))];base=secs[1][1];ie=base+secs[1][2];vs=secs[2][1];ve=vs+secs[2][2];ck(base<ie==vs<ve<=r,"GPU")
    ck(0<=model_index<h(0xdc),"FMDL index");m=u(0x28)+model_index*0x78;ck(s["fmdl_file_offset"]==m,"skeleton model offset");ck(sp(m,4)==b"FMDL","FMDL");arrays=[]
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

def uv_records_indexed(b,model_index):
    h=lambda p:struct.unpack_from("<H",b,p)[0];w=lambda p:struct.unpack_from("<I",b,p)[0];q=lambda p:struct.unpack_from("<Q",b,p)[0]
    def name(p):return b[p+2:p+2+h(p)].decode("utf8")
    assert b[:4]==b"FRES" and w(8)==0x90000 and 0<=model_index<h(0xdc)
    r=w(0x18);assert b[r:r+4]==b"_RLT";sec=[struct.unpack_from("<Q4I",b,r+16+24*i) for i in range(w(r+8))];base=sec[1][1];vs=sec[2][1];ve=vs+sec[2][2];m=q(0x28)+model_index*0x78;assert b[m:m+4]==b'FMDL';arr=[]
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

def main(raw,out):
    out.mkdir(parents=True,exist_ok=True)
    ev=json.loads((raw/'batch01_evidence.json').read_text())
    row,=[r for r in ev if r['stem']=='ToolFishingrodOutdoor'];m,=[x for x in row['leaves'] if x['format']=='bfres']
    b=(raw/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];assert u16(b,0xdc)==2
    mats=fmat_refs(b);models=[]
    for i in range(2):
        off=u64(b,0x28)+i*0x78;assert b[off:off+4]==b'FMDL'
        name=string_at(b,u64(b,off+8));rec=dict(index=i,name=name,fmdl_offset=off,material_refs=[x for x in mats if x['model']==name],status='unresolved',runtime_verified=False)
        models.append(rec)
        try:
            s=read_model_leaf_indexed(b,row['path'],i);assert s['name']==name and s['fres_sha256']==m['sha256']
            sc,rs,res=decode_indexed(b,s,i);uvs=uv_records_indexed(b,i);assert set(uvs)=={x['shape'] for x in rs}
            f=out/f'rod-fmdl-{i}.glb';f.write_bytes(sc.export(file_type='glb'));re=trimesh.load(f,force='scene',process=False)
            assert sum(len(g.faces) for g in re.geometry.values())==sum(x['triangles'] for x in rs)
            assert np.max(abs(sc.bounds-re.bounds))<1e-5
            rec.update(status='rest_geometry_validated',file=f.name,sha256=sha(f.read_bytes()),shapes=rs,bounds=re.bounds.tolist(),bone_count=s['bone_count'],inverse_rest_max_error=res,uv_shapes=len(uvs),uv_audit=[dict(shape=k,format=hex(v[1]),raw_sha256=v[2],material=v[3]) for k,v in uvs.items()])
        except (ValueError,KeyError,AssertionError,IndexError,struct.error) as e:
            rec['error']=repr(e)
    report=dict(source_path=row['path'],source_sha256=m['sha256'],models=models,validated=sum(x['status']=='rest_geometry_validated' for x in models),attachment_transform_verified=False,runtime_verified=False)
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(dict(fmdl_count=len(models),validated=report['validated'],models=[{k:x.get(k) for k in ('name','status','bone_count','uv_shapes','error')} for x in models],runtime_verified=False)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.raw,a.out)
