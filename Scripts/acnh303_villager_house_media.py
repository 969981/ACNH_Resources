#!/usr/bin/env python3
"""Real house asset replay, strict source bytes and distinct mesh/texture outcomes."""
import argparse,collections,csv,hashlib,json,math,sqlite3,struct,subprocess,tempfile
from pathlib import Path
from acnh303_media_l3 import find_leaf,command,validate_glb,validate_png
PREFIX='e10617820db06889e1638499478da0de_NCA/1/Model/'
INDEX_SHA='caad000d84781b917b51f07c0c9648c4e3ffe3aaa8920558ffaa50f6443e5a41'
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def select(dbfile,shard,total,out):
 assert sha(dbfile.read_bytes())==INDEX_SHA
 with sqlite3.connect(dbfile) as db:
  rows=[dict(zip(('name','path','blob'),r)) for r in db.execute('SELECT resource_candidate,path,git_blob_sha FROM house_model_asset_candidate ORDER BY resource_candidate,path')]
  assert len(rows)==len({r['name'] for r in rows})==352
  # Priority example: original exterior of cat23, ant00, squ17.
  priority={r[0] for r in db.execute("SELECT DISTINCT h.resource_candidate FROM house_model_reference h JOIN villager_exterior_part p USING(role,unique_id) JOIN villager_v2_profile v USING(villager_id) WHERE v.label IN ('cat23','ant00','squ17')")}
 rows.sort(key=lambda r:(r['name'] not in priority,r['name']))
 chosen=rows[shard::total]
 assert all(r['path'].startswith(PREFIX) and r['path'].endswith('.Nin_NX_NVN.zs') and len(r['blob'])==40 for r in chosen)
 out.mkdir(parents=True,exist_ok=True)
 (out/'plan.json').write_text(json.dumps(chosen,indent=2)+'\n')
 (out/'sources.sparse').write_text(''.join('/'+r['path']+'\n' for r in chosen))
def glb_details(p):
 stats=validate_glb(p);data=p.read_bytes();n=struct.unpack_from('<I',data,12)[0];d=json.loads(data[20:20+n]);a=d['accessors']
 chunks=[];at=12
 while at<len(data):
  length,kind=struct.unpack_from('<I4s',data,at);at+=8
  assert at+length<=len(data) and length%4==0
  chunks.append((kind,length));at+=length
 assert at==len(data)
 buffers=d.get('buffers',[]);views=d.get('bufferViews',[])
 for b in buffers:
  assert 'uri' not in b and 0<b['byteLength']<=sum(n for k,n in chunks if k==b'BIN\0')
 for v in views:
  assert 0<=v['buffer']<len(buffers) and v.get('byteOffset',0)+v['byteLength']<=buffers[v['buffer']]['byteLength']
 components={5120:1,5121:1,5122:2,5123:2,5125:4,5126:4};widths={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT2':4,'MAT3':9,'MAT4':16}
 for x in a:
  assert x['count']>0
  if 'bufferView' in x:
   v=views[x['bufferView']];stride=v.get('byteStride',components[x['componentType']]*widths[x['type']]);element=components[x['componentType']]*widths[x['type']]
   assert x.get('byteOffset',0)+(x['count']-1)*stride+element<=v['byteLength']
 positions=0
 for m in d['meshes']:
  for q in m['primitives']:
   if 'POSITION' in q['attributes']:
    x=a[q['attributes']['POSITION']];assert x['type']=='VEC3' and x['count']>0;positions+=x['count']
   if 'material' in q:assert 0<=q['material']<len(d.get('materials',[]))
 assert positions>0
 images=d.get('images',[])
 return {**stats,'position_accessor_count_sum':positions,'materials':len(d.get('materials',[])),'textures':len(d.get('textures',[])),'images':len(images),'external_image_uris':[i['uri'] for i in images if 'uri' in i and not i['uri'].startswith('data:')],'embedded_images':sum('bufferView' in i or i.get('uri','').startswith('data:') for i in images)}
def run(root,plan,out,wmdlt,wimgt):
 rows=json.loads(plan.read_text());out.mkdir(parents=True,exist_ok=True);results=[]
 for r in rows:
  source=root/r['path'];raw=source.read_bytes();assert blob(raw)==r['blob'],r['path']
  record={**r,'source_sha256':sha(raw),'source_bytes':len(raw),'leaves':[]};results.append(record)
  try:
   for idx,leaf in enumerate(find_leaf(raw,r['path'])):
    b=leaf.pop('data');kind=leaf['format'];info={**leaf,'input_sha256':sha(b),'input_bytes':len(b),'status':'not_converted','outputs':[]};record['leaves'].append(info)
    if kind not in ('bfres','bntx') or leaf.get('origin_type')=='non_geometry_fres_animation_candidate':continue
    dest=out/r['name']/str(idx);dest.mkdir(parents=True,exist_ok=True)
    try:
     with tempfile.TemporaryDirectory() as tmp:
      path=Path(tmp)/('source.'+kind);path.write_bytes(b)
      target=dest/('model.glb' if kind=='bfres' else 'texture.png')
      proc=subprocess.run(command(kind,wmdlt if kind=='bfres' else wimgt,path,target),capture_output=True,timeout=120)
      info['exit_code']=proc.returncode;info['stderr_tail']=proc.stderr.decode('utf8','replace')[-1500:]
      if proc.returncode:raise ValueError('converter exit '+str(proc.returncode))
      files=sorted(dest.glob('*.glb' if kind=='bfres' else '*.png'));assert files,'no output'
      for f in files:
       v=glb_details(f) if kind=='bfres' else validate_png(f)
       info['outputs'].append({'path':f.relative_to(out).as_posix(),'sha256':sha(f.read_bytes()),'size':f.stat().st_size,'validation':v})
      info['status']='converted'
    except Exception as e:
     info['status']='failed';info['error']=type(e).__name__+': '+str(e);info['outputs']=[]
     for f in dest.iterdir():
      if f.is_file():f.unlink()
  except Exception as e:record['source_error']=type(e).__name__+': '+str(e)
  record['glb_verified']=any(l['format']=='bfres' and l['status']=='converted' for l in record['leaves'])
  record['png_verified']=any(l['format']=='bntx' and l['status']=='converted' for l in record['leaves'])
  record['status']='geometry' if record['glb_verified'] else 'texture_only_or_texture_export' if record['png_verified'] else 'unresolved'
  print(r['name'],record['status'],flush=True)
  (out/'report.json').write_text(json.dumps({'rows':results,'counts':dict(collections.Counter(x['status'] for x in results)),'runtime_verified':False,'material_binding_verified':False},indent=2)+'\n')
 assert len(results)==len(rows)
if __name__=='__main__':
 a=argparse.ArgumentParser();sp=a.add_subparsers(dest='cmd',required=True)
 p=sp.add_parser('select');p.add_argument('--db',type=Path,required=True);p.add_argument('--shard',type=int,required=True);p.add_argument('--total',type=int,default=8);p.add_argument('--out',type=Path,required=True)
 p=sp.add_parser('run');p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--wmdlt',required=True);p.add_argument('--wimgt',required=True)
 x=a.parse_args()
 if x.cmd=='select':select(x.db,x.shard,x.total,x.out)
 else:run(x.root,x.plan,x.out,x.wmdlt,x.wimgt)
