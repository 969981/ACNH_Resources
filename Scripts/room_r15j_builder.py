#!/usr/bin/env python3
"""Native shell geometry + pilot scene preview; all scene placement assumptions explicit."""
import argparse,copy,hashlib,json,math,struct
from pathlib import Path
import numpy as np,trimesh

def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def parse(b):
 assert b[:4]==b'glTF' and struct.unpack_from('<I',b,8)[0]==len(b);n,t=struct.unpack_from('<I4s',b,12);assert t==b'JSON';d=json.loads(b[20:20+n]);l,t=struct.unpack_from('<I4s',b,20+n);assert t==b'BIN\0' and 28+n+l==len(b);return d,b[28+n:]
def encode(d,b):
 j=json.dumps(d,separators=(',',':'),ensure_ascii=False).encode();j+=b' '*(-len(j)%4);b=bytes(b)+b'\0'*(-len(b)%4);return struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b

def shell(b):
 h=lambda p:struct.unpack_from('<H',b,p)[0];w=lambda p:struct.unpack_from('<I',b,p)[0];q=lambda p:struct.unpack_from('<Q',b,p)[0];name=lambda p:b[p+2:p+2+h(p)].decode()
 assert b[:4]==b'FRES' and w(8)==0x90000 and w(0x1c)==len(b);r=w(0x18);assert b[r:r+4]==b'_RLT';sec=[struct.unpack_from('<Q4I',b,r+16+24*i) for i in range(w(r+8))];base=sec[1][1];ie=base+sec[1][2];vs=sec[2][1];ve=vs+sec[2][2];assert ie==vs
 models={};audit=[]
 for i in range(h(0xdc)):
  m=q(0x28)+i*0x78;assert b[m:m+4]==b'FMDL';mn=name(q(m+8));parts=[]
  for j in range(h(m+0x6a)):
   s=q(m+0x28)+j*0x60;assert b[s:s+4]==b'FSHP' and b[s+0x5a]==0;sn=name(q(s+8));mat=name(q(q(m+0x38)+h(s+0x52)*0xa8+8));v=q(m+0x20)+h(s+0x56)*0x58;cnt=w(v+0x50);na,nb=b[v+0x4c:v+0x4e];o=base+w(v+0x48);buf=[]
   for k in range(nb):
    size=w(q(v+0x30)+16*k);st=w(q(v+0x38)+16*k);assert size==cnt*st and vs<=o<=o+size<=ve;buf.append((o,st));o=(o+size+7)&~7
   ar={}
   for k in range(na):
    a=q(v+8)+16*k;nm=name(q(a));fmt=w(a+8)
    if nm not in ('_p0','_u0'):continue
    dt,n,div={0x1805:('<f4',3,None),0x1505:('<f2',4,None),0x901:('u1',2,255),0x902:('i1',2,127),0x1201:('<u2',2,65535),0x1202:('<i2',2,32767),0x1205:('<f2',2,None),0x1705:('<f4',2,None)}[fmt];off,st=buf[b[a+14]];at=h(a+12);ds=np.dtype(dt).itemsize;assert at+n*ds<=st;raw=np.ndarray((cnt,n),dtype=dt,buffer=b,offset=off+at,strides=(st,ds)).copy();val=raw.astype('<f4');val=val[:,:3] if nm=='_p0' else val
    if div:val/=div
    if 'i' in dt:val=np.maximum(val,-1)
    assert np.isfinite(val).all();ar[nm]=val.copy()
   p=q(s+0x18);off,top,fmt,c,first=[w(p+x) for x in (0x20,0x24,0x28,0x2c,0x30)];assert top==3 and fmt in (1,2) and first==0 and c%3==0;sz=2 if fmt==1 else 4;assert base+off+c*sz<=ie;f=np.frombuffer(b,dtype='<u2' if fmt==1 else '<u4',count=c,offset=base+off).reshape(-1,3).copy();vv=ar['_p0'];assert f.max()<len(vv)
   bb=np.array(struct.unpack_from('<6f',b,q(s+0x38)));err=lambda a:float(max(np.abs(a.min(0)-(bb[:3]-bb[3:])).max(),np.abs(a.max(0)-(bb[:3]+bb[3:])).max()));e=min(err(vv),err(vv[np.unique(f)]));assert e<.002,(mn,sn,e)
   audit.append(dict(model=mn,shape=sn,material=mat,triangles=len(f),bbox_error=e,uv='_u0' in ar));parts.append((sn,mat,vv,f,ar.get('_u0')))
  models[mn]=parts
 return models,audit

def single(parts,texs):
 d=dict(asset={'version':'2.0'},buffers=[{'byteLength':0}],bufferViews=[],accessors=[],meshes=[],nodes=[],materials=[],images=[],textures=[],samplers=[dict(wrapS=10497,wrapT=10497,magFilter=9729,minFilter=9729)],scenes=[{'nodes':[]}],scene=0);buf=bytearray();cache={}
 def view(b):
  buf.extend(b'\0'*(-len(buf)%4));o=len(buf);buf.extend(b);i=len(d['bufferViews']);d['bufferViews'].append(dict(buffer=0,byteOffset=o,byteLength=len(b)));return i
 def acc(a,t,typ):
  i=len(d['accessors']);r=dict(bufferView=view(a.tobytes()),componentType=t,type=typ,count=len(a));r.update(min=a.min(0).tolist(),max=a.max(0).tolist()) if typ=='VEC3' else None;d['accessors'].append(r);return i
 for sn,mat,v,f,uv in parts:
  if mat in ('mShadow','mSoftMesh'):continue
  p=dict(attributes={'POSITION':acc(v,5126,'VEC3')},indices=acc(f.astype('<u4').ravel(),5125,'SCALAR'),material=len(d['materials']))
  m=dict(name=mat,doubleSided=True,pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=1,baseColorFactor=[.65,.65,.65,1]))
  if uv is not None:p['attributes']['TEXCOORD_0']=acc(uv,5126,'VEC2')
  if mat in texs and uv is not None:
   b=texs[mat];key=sha(b)
   if key not in cache:
    ii=len(d['images']);d['images'].append(dict(bufferView=view(b),mimeType='image/png'));cache[key]=len(d['textures']);d['textures'].append(dict(source=ii,sampler=0))
   m['pbrMetallicRoughness'].update(baseColorFactor=[1,1,1,1],baseColorTexture={'index':cache[key]})
  d['materials'].append(m);n=len(d['nodes']);d['nodes'].append(dict(name=sn,mesh=len(d['meshes'])));d['meshes'].append(dict(name=sn,primitives=[p]));d['scenes'][0]['nodes'].append(n)
 d['buffers'][0]['byteLength']=len(buf);return encode(d,buf)

class Merge:
 def __init__(self):
  self.d=dict(asset=dict(version='2.0',generator='R15J conditional native room builder'),buffers=[{'byteLength':0}],scenes=[],scene=0);self.buf=bytearray()
  for k in ('bufferViews','accessors','meshes','nodes','materials','images','textures','samplers'):self.d[k]=[]
 def add(self,b,name,xyz,yaw,extra):
  d,buf=parse(b);g=self.d;offs={k:len(g[k]) for k in ('bufferViews','accessors','meshes','nodes','materials','images','textures','samplers')};self.buf.extend(b'\0'*(-len(self.buf)%4));bo=len(self.buf);self.buf.extend(buf)
  for k in offs:
   for x in copy.deepcopy(d.get(k,[])):
    if k=='bufferViews':assert x['buffer']==0;x['byteOffset']=x.get('byteOffset',0)+bo
    if k=='accessors':assert 'sparse' not in x;x['bufferView']+=offs['bufferViews']
    if k=='meshes':
     for p in x['primitives']:
      p['attributes']={a:v+offs['accessors'] for a,v in p['attributes'].items()};p['indices']+=offs['accessors']
      if 'material' in p:p['material']+=offs['materials']
    if k=='nodes':
     if 'mesh' in x:x['mesh']+=offs['meshes']
     if 'children' in x:x['children']=[a+offs['nodes'] for a in x['children']]
    if k=='images':x['bufferView']+=offs['bufferViews']
    if k=='textures':
     x['source']+=offs['images']
     if 'sampler' in x:x['sampler']+=offs['samplers']
    if k=='materials':
     for p in (x,x.get('pbrMetallicRoughness',{})):
      for a,v in p.items():
       if a.endswith('Texture') and isinstance(v,dict):v['index']+=offs['textures']
    g[k].append(x)
  root=len(g['nodes']);g['nodes'].append(dict(name=name,translation=xyz,rotation=[0,math.sin(yaw/2),0,math.cos(yaw/2)],children=[x+offs['nodes'] for x in d['scenes'][d.get('scene',0)]['nodes']],extras=extra));return root
 def finish(self,scenes):
  self.d['scenes']=scenes;self.d['buffers'][0]['byteLength']=len(self.buf);return encode(self.d,self.buf)

def main(base,out):
 out.mkdir(parents=True,exist_ok=True);assets=base/'r15g-assets';tex=base/'r15h-textures';colors=base/'r15i-color-ci-input';trans=read(base/'r15d-transform/pilot_transforms.json');pilots=read(assets/'pilot_rooms.json');catalog=read(base/'r15d-inputs/FurniturePlacementCore.v1.json');idx={r['item_id']:r for r in catalog};textures=read(tex/'texture_catalog.json');ci=read(colors/'color_geometry.json');cidx={(r['npc'],r['ordinal']):r for r in ci};ev=read(assets/'asset_evidence.json');shells={};audit=[]
 for r in ev:
  if r['kind']=='placement':continue
  for m in r['leaves']:
   if m['format']!='bfres':continue
   b=(assets/'raw'/m['file']).read_bytes();assert sha(b)==m['sha256'];ss,aa=shell(b);shells.update(ss);audit.extend(aa)
 assert len(shells)==22 and len(audit)==78 and sum(x['triangles'] for x in audit)==2552
 save(out/'shell_geometry.json',audit)
 def albedo(model):
  t,=[t for t in textures if t['target']==model and t['name']==model+'_Alb'];b=(tex/'png'/t['file']).read_bytes();assert sha(b)==t['png_sha256'];return b
 reports=[]
 for room in pilots:
  npc=room['npc'];merge=Merge();roots=[];front=[];rows=[];floor=albedo(room['surfaces']['floor']['model']);wall=albedo(room['surfaces']['wall']['model']);special=npc=='ant00';wallname='RoomSpWallShoji00Wall' if special else 'RoomMdlWall';entrance='RoomSpWallShoji00EntranceNml2m' if special else 'RoomMdlEntranceNml2m'
  floorb=single(shells['RoomMdlFloor6x6'],{'mDummyFloor':floor});wallb=single(shells[wallname],{'mDummyWall':wall});entb=single([x for x in shells[entrance] if x[1] in ('mDummyWall','mDummyLanding')],{'mDummyWall':wall,'mDummyLanding':floor})
  roots.append(merge.add(floorb,'native_floor',[0,0,0],0,{'candidate':True}));
  for k in (-20,0,20):
   for xyz,yaw in [([k,0,-30],0),([-30,0,k],math.pi/2),([30,0,k],-math.pi/2)]:roots.append(merge.add(wallb,'native_wall',xyz,yaw,{'candidate':True}))
   front.append(merge.add(entb if k==0 else wallb,'front_entrance_hypothesis' if k==0 else 'front_wall',[k,0,30],math.pi,{'candidate':True}))
  for r in trans[npc]:
   if r['marker']:rows.append(dict(ordinal=r['ordinal'],status='unresolved_marker',model=r['model']));continue
   c=cidx[npc,r['ordinal']]
   if c['status']=='missing_geometry':rows.append(dict(ordinal=r['ordinal'],status='missing_geometry',model=r['model']));continue
   b=(colors/'glb'/c['file']).read_bytes();assert sha(b)==c['sha256'];l=r['layer'];yaw=-r['rotation']*math.pi/2
   if l in (0,1):x,z=r['grid_center_xz'];xyz=[x-160,r['parent_support_offset'] if l==1 else 0,z-160];rule='B grid center; base height assumed zero'
   elif l==2:
    u,v=r['wall_local_uv'];xyz=[u-160,40-(v-110),-30];yaw=0;rule='wall type 2; assumed min wall vertical grid=22, origin z=-30'
   elif l==6:
    x,z=r['anchor'];w,h=idx[r['item_id']]['half_cells'];w,h=(h,w) if r['rotation']%2 else (w,h);xyz=[5*(x+w/2)-160,0,5*(z+h/2)-160];rule='rug footprint center hypothesis'
   else:raise ValueError(l)
   roots.append(merge.add(b,f"{r['ordinal']:02d}-{r['model']}",xyz,yaw,{'rule':rule,'native_xyz':None,'runtime_verified':False}));rows.append(dict(ordinal=r['ordinal'],model=r['model'],status='placed_candidate',xyz=xyz,yaw_rad=yaw,rule=rule))
  file=out/(npc+'-room-candidate.glb');file.write_bytes(merge.finish([dict(name='cutaway_candidate',nodes=roots),dict(name='four_wall_entrance_candidate',nodes=roots+front)]));d,b=parse(file.read_bytes());s=trimesh.load(file,force='scene',process=False);assert np.isfinite(s.bounds).all();placed=sum(r['status']=='placed_candidate' for r in rows);assert placed=={'ant00':8,'cat23':15,'squ17':19}[npc]
  triangles=sum(len(s.geometry[g].faces) for g in s.graph.nodes_geometry for _,g in [s.graph[g]]);assert triangles=={'ant00':10685,'cat23':15630,'squ17':26465}[npc]
  reports.append(dict(npc=npc,file=file.name,sha256=sha(file.read_bytes()),placed=placed,rows=rows,cutaway_triangles=triangles,bounds=s.bounds.tolist(),scene_count=len(d['scenes']),runtime_verified=False))
 save(out/'report.json',dict(shell_models=len(shells),shell_shapes=len(audit),shell_triangles=sum(x['triangles'] for x in audit),max_bbox_error=max(x['bbox_error'] for x in audit),rooms=reports,assumptions=['6x6 room, world origin recentered at (160,160)','base Y=0, rotation sign candidate','wall vertical grid min=22, no runtime origin','rug footprint center candidate','no markers resolved, no shader parity, no validated window placement','native floor and wall UV raw, repeat linear, entrance illustrative','omits shadow/soft mesh and ceiling; six neutral glass slots']))
 print([(r['npc'],r['placed'],r['cutaway_triangles'],r['bounds']) for r in reports]);print('shell',len(shells),len(audit),max(x['bbox_error'] for x in audit))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.base,a.out)
