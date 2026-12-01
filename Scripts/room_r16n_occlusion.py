#!/usr/bin/env python3
"""R16N: same fixed-camera projection plus isolated target/depth attribution; no transform changes."""
import argparse,json,hashlib,io,math
from pathlib import Path
import numpy as np
from PIL import Image
from numba import njit
from scipy.spatial.transform import Rotation
from room_r15j_builder import parse
@njit(cache=True)
def raster(v,f,uv,texture,rgb,depth,ids,obj,light,factor):
    H,W=depth.shape;th,tw=texture.shape[:2]
    for i in range(len(f)):
        a,b,c=f[i];p=v[a];q=v[b];r=v[c];dx=q[0]-p[0];dy=q[1]-p[1];ex=r[0]-p[0];ey=r[1]-p[1];det=dx*ey-dy*ex
        if abs(det)<1e-10:continue
        xmin=max(0,int(math.floor(min(p[0],q[0],r[0]))));xmax=min(W-1,int(math.ceil(max(p[0],q[0],r[0]))));ymin=max(0,int(math.floor(min(p[1],q[1],r[1]))));ymax=min(H-1,int(math.ceil(max(p[1],q[1],r[1]))))
        dz=q[2]-p[2];ez=r[2]-p[2];nx=dy*ez-dz*ey;ny=dz*ex-dx*ez;nz=det;norm=math.sqrt(nx*nx+ny*ny+nz*nz);shade=.67+.33*abs((nx*light[0]+ny*light[1]+nz*light[2])/norm)
        for y in range(ymin,ymax+1):
            for x in range(xmin,xmax+1):
                X=x+.5-p[0];Y=y+.5-p[1];u=(X*ey-Y*ex)/det;w=(dx*Y-dy*X)/det;t=1-u-w
                if min(u,w,t)<-1e-7:continue
                z=p[2]*t+q[2]*u+r[2]*w
                if z>=depth[y,x]:continue
                U=uv[a,0]*t+uv[b,0]*u+uv[c,0]*w;V=uv[a,1]*t+uv[b,1]*u+uv[c,1]*w
                ix=int((U-math.floor(U))*tw)%tw;iy=int((V-math.floor(V))*th)%th
                for k in range(3):rgb[y,x,k]=min(255,max(0,int(texture[iy,ix,k]*factor[k]*shade+.5)))
                depth[y,x]=z;ids[y,x]=obj

def main(inp,out,size):
    out.mkdir(parents=True,exist_ok=True);records=[];diagnostics=[]
    for path in sorted(inp.glob('*-room-candidate.glb')):
        d,b=parse(path.read_bytes());npc=path.name.split('-')[0];assert npc=='mus19'
        def acc(i):
            a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];dt={5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']];n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']];s=np.dtype(dt).itemsize
            return np.ndarray((a['count'],n),dtype=dt,buffer=b,offset=v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',n*s),s)).copy()
        textures=[]
        for im in d['images']:
            v=d['bufferViews'][im['bufferView']];p=v.get('byteOffset',0);textures.append(np.array(Image.open(io.BytesIO(b[p:p+v['byteLength']])).convert('RGB')))
        parts=[];objects=[]
        def visit(i,T,oid):
            n=d['nodes'][i];M=np.eye(4)
            if 'matrix' in n:M=np.array(n['matrix']).reshape(4,4).T
            else:
                M[:3,:3]=Rotation.from_quat(n.get('rotation',[0,0,0,1])).as_matrix()@np.diag(n.get('scale',[1,1,1]));M[:3,3]=n.get('translation',[0,0,0])
            T=T@M
            for c in n.get('children',[]):visit(c,T,oid)
            if 'mesh' not in n:return
            for p in d['meshes'][n['mesh']]['primitives']:
                v=acc(p['attributes']['POSITION']);v=v@T[:3,:3].T+T[:3,3];f=acc(p['indices']).reshape(-1,3);uv=acc(p['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in p['attributes'] else np.zeros((len(v),2));m=d['materials'][p['material']].get('pbrMetallicRoughness',{});t=np.full((1,1,3),255,np.uint8)
                if 'baseColorTexture' in m:t=textures[d['textures'][m['baseColorTexture']['index']]['source']]
                parts.append((v,f,uv,t,np.array(m.get('baseColorFactor',[1,1,1,1])[:3]),oid))
        for i in d['scenes'][0]['nodes']:
            objects.append(d['nodes'][i]['name']);visit(i,np.eye(4),len(objects)-1)
        for view,camera in [('front',(0,75,135)),('oblique',(65,100,145)),('reverse_oblique',(-65,100,145)),('top',(0,200,20))]:
            direction=np.asarray(camera,dtype=float);direction/=np.linalg.norm(direction);right=np.cross([0,1,0],direction);right/=np.linalg.norm(right);up=np.cross(direction,right);mat=np.stack([right,-up,-direction],axis=1)
            skip=set()
            if view=='oblique':
                for j,i in enumerate(d['scenes'][0]['nodes']):
                    n=d['nodes'][i]
                    if n['name']=='native_wall' and n.get('translation',[0,0,0])[0]==30:skip.add(j)
            chosen=[p for p in parts if p[-1] not in skip];vp=[p[0]@mat for p in chosen];allv=np.concatenate(vp);lo,hi=allv.min(0),allv.max(0);scale=.9*size/max(hi[0]-lo[0],hi[1]-lo[1]);center=(lo+hi)/2
            rgb=np.full((size,size,3),[242,243,245],np.uint8);depth=np.full((size,size),np.inf);ids=np.full((size,size),-1,np.int32);light=np.array([.35,-.6,.72]);light/=np.linalg.norm(light)
            for vv,(_,f,uv,t,factor,oid) in zip(vp,chosen):
                vv=(vv-center)*scale;vv[:,:2]+=size/2;raster(vv,f,uv,t,rgb,depth,ids,oid,light,factor)
            dest=out/(npc+'-'+view+'.png');Image.fromarray(rgb).save(dest);cnt=np.bincount(ids[ids>=0],minlength=len(objects));furniture=[j for j,n in enumerate(objects) if n[:2].isdigit()];assert furniture
            rec=dict(npc=npc,view=view,file=dest.name,sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),triangles=sum(len(p[1]) for p in chosen),visible_pixels=int((ids>=0).sum()),object_pixels={str(j)+':'+n:int(cnt[j]) for j,n in enumerate(objects)},omitted_wall_roots=sorted(skip),native_shader_verified=False)
            records.append(rec)
            targets=[j for j,n in enumerate(objects) if n=='06-FtrManekineko'];assert len(targets)==1
            target=targets[0];target_parts=[p for p in chosen if p[-1]==target];assert target_parts
            solo_rgb=np.full_like(rgb,245);solo_depth=np.full_like(depth,np.inf);solo_ids=np.full_like(ids,-1)
            for p,vv in zip(chosen,vp):
                v,f,uv,t,factor,oid=p
                if oid!=target:continue
                vv=(vv-center)*scale;vv[:,:2]+=size/2
                raster(vv,f,uv,t,solo_rgb,solo_depth,solo_ids,oid,light,factor)
            mask=solo_ids==target;visible=mask&(ids==target);occluded=mask&(ids!=target)&(ids>=0)
            assert not np.any(mask&(ids<0))
            histogram={objects[j]:int(np.count_nonzero(occluded&(ids==j))) for j in np.unique(ids[occluded])}
            assert sum(histogram.values())+int(visible.sum())==int(mask.sum())
            target_v=np.concatenate([p[0] for p in target_parts]);assert np.isfinite(target_v).all()
            solo=out/(npc+'-'+view+'-isolated.png');Image.fromarray(solo_rgb).save(solo)
            diag=dict(view=view,target=objects[target],world_bounds=[target_v.min(0).tolist(),target_v.max(0).tolist()],triangles=sum(len(p[1]) for p in target_parts),projected_pixels=int(mask.sum()),visible_pixels=int(visible.sum()),occluded_pixels=int(occluded.sum()),occluders=histogram,source_glb_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),isolated_png_sha256=hashlib.sha256(solo.read_bytes()).hexdigest(),runtime_verified=False)
            diagnostics.append(diag);print('OCCLUSION',json.dumps(diag),flush=True)
    assert len(records)==len(diagnostics)==4
    assert {r['view'] for r in records}=={'front','oblique','reverse_oblique','top'}
    prior=json.loads((inp/'report.json').read_text())['rooms'];assert len(prior)==1 and prior[0]['npc']=='mus19' and prior[0]['placed']==11
    (out/'render_report.json').write_text(json.dumps(records,indent=2)+'\n')
    (out/'OcclusionDiagnosticCore.v1.json').write_text(json.dumps(diagnostics,indent=2)+'\n')
    print(json.dumps(dict(views=len(records),isolated_views=len(diagnostics),fixed_views_replayed=2,geometry_modified=False,runtime_verified=False)))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--size',type=int,default=480);a=p.parse_args();main(a.inputs,a.out,a.size)
