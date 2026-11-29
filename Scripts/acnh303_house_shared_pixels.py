#!/usr/bin/env python3
"""Decode shared house BNTX pixels and compare scoped duplicate names."""
import argparse,hashlib,json,re,subprocess,tempfile,zipfile,collections
from pathlib import Path
from PIL import Image
from acnh303_media_l3 import find_leaf,validate_png,command
from probe_acnh_babybed_textures import parse_bntx,valid_bntx_slices
from acnh303_villager_house_media import blob,sha
ROLES=('Wall','Roof','Door')
def run(root,audit,out,wimgt):
 out.mkdir(parents=True,exist_ok=True)
 assert sha(audit.read_bytes())=='ef1bec88c3864fce7e48bb3ca7aa957d126988366d9d1b06b3adc81216678652'
 with zipfile.ZipFile(audit) as z:
  assert z.testzip() is None
  targets=json.loads(z.read('shared_texture_index.json'))['targets']
 sources={}
 for name,hits in targets.items():
  for h in hits:
   if any(Path(h['path']).name==f'House{r}ShareTexture.Nin_NX_NVN.zs' for r in ROLES):
    r=sources.setdefault(h['path'],{'blob':h['git_blob'],'sha256':h['source_sha256'],'targets':{}})
    assert r['blob']==h['git_blob']
    r['targets'][name]=h['texture']
 assert len(sources)==3
 records=[]
 for path,src in sorted(sources.items()):
  raw=(root/path).read_bytes();assert blob(raw)==src['blob'] and sha(raw)==src['sha256']
  name=Path(path).name.split('.')[0];seen=set()
  for i,leaf in enumerate(find_leaf(raw,path)):
   b=leaf['data']
   candidates=[(0,b)] if b[:4]==b'BNTX' else list(valid_bntx_slices(b)) if b[:4]==b'FRES' else []
   for j,(off,bn) in enumerate(candidates):
    textures=parse_bntx(bn)
    with tempfile.TemporaryDirectory() as tmp:
     tmp=Path(tmp);p=tmp/'source.bntx';p.write_bytes(bn)
     subprocess.run(command('bntx',wimgt,p,tmp/'texture.png'),check=True,capture_output=True,timeout=180)
     files=list(tmp.glob('*.png'));byindex={}
     for f in files:
      match=re.fullmatch(r'texture\.img(\d+)\.png',f.name)
      if match:index=int(match.group(1))
      elif f.name=='texture.png' and len(textures)==1:index=0
      else:raise ValueError(f.name)
      assert index not in byindex
      byindex[index]=f
     assert set(byindex)==set(range(len(textures)))
     for t in textures:
      f=byindex[t['index']];v=validate_png(f)
      assert (v['width'],v['height'])==(t['width'],t['height'])
      target=out/name/f'{i}_{j}_{t["index"]:03d}.png';target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(f.read_bytes())
      with Image.open(f) as im:pixelsha=sha(im.convert('RGBA').tobytes())
      records.append({'source':path,'source_sha256':src['sha256'],'source_blob':src['blob'],'bntx_sha256':sha(bn),'texture':t,'png':target.relative_to(out).as_posix(),'png_sha256':sha(f.read_bytes()),'rgba_sha256':pixelsha})
      if t['name'] in src['targets']:seen.add(t['name'])
  assert set(src['targets'])<=seen,(name,seen)
 groups=collections.defaultdict(list)
 for r in records:groups[r['texture']['name']].append(r)
 duplicates={k:{'count':len(v),'distinct_pixels':len({(r['texture']['width'],r['texture']['height'],r['rgba_sha256']) for r in v}),'sources':[r['source'] for r in v]} for k,v in groups.items() if len(v)>1}
 report={'sources':3,'textures':len(records),'targets_found':sorted(set(groups)&set(targets)),'duplicate_names':duplicates,'rows':records,'runtime_binding_verified':False}
 assert set(report['targets_found'])==set(targets)
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='rows'}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--audit',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--wimgt',required=True);a=p.parse_args();run(a.root,a.audit,a.out,a.wimgt)
