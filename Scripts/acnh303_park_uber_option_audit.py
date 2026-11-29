#!/usr/bin/env python3
"""Pinned original BFSHA option dictionary audit and shared texture report reconciliation."""
import argparse,collections,hashlib,json,struct,zipfile
from pathlib import Path
from acnh_formats import decompress,parse_sarc
SOURCE='e10617820db06889e1638499478da0de_NCA/1/Shader/Park_UBER_All.Nin_NX_NVN.szs'
BLOB='b290dd85bf7ca23bc5b969a79e520048f5bde1af'
TARGETS={'mWindowGlass_Mix','mCurtain_Alb','mCurtain_Nrm','mCurtain_Mix','mHouseInner_Alb','mWinterSnow_Alb','mWinterSnow_Nrm','mWinterSnow_Mix'}
OPTIONS=['material_select_'+role+suffix for role in ('metalness','occlusion','roughness') for suffix in ('','_channel')]
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def num(b,p,n):
 assert p>=0 and p+n<=len(b),(p,n,len(b))
 return int.from_bytes(b[p:p+n],'little')
def string(b,p):
 assert p
 n=num(b,p,2);assert p+2+n<len(b) and b[p+2+n]==0
 return b[p+2:p+2+n].decode('utf8')
def dictionary(b,p):
 if not p:return []
 assert num(b,p,4) in (0,int.from_bytes(b'_DIC','little'))
 n=num(b,p+4,4);assert n<100000 and p+8+16*(n+1)<=len(b)
 keys=[string(b,num(b,p+8+16*(i+1)+8,8)) for i in range(n)]
 assert len(set(keys))==n
 return keys
def options(b,values,d):
 names=dictionary(b,d);rows=[]
 for i,name in enumerate(names):
  p=values+i*40
  assert string(b,num(b,p,8))==name,(name,p)
  choices=dictionary(b,num(b,p+8,8));cv=num(b,p+16,8)
  n,default,branch,flag,key,index,shift,mask,padding=struct.unpack_from('<BBHBBBBII',b,p+24)
  assert len(choices)==n and default<n,(name,n,len(choices),default)
  vals=[num(b,cv+4*j,4) for j in range(n)] if cv else None
  rows.append({'name':name,'offset':p,'choices':choices,'choice_values':vals,'choice_values_pointer':cv,'default_index':default,'default_choice':choices[default],'branch_offset':branch,'flag':flag,'key_offset':key,'bit_index':index,'bit_shift':shift,'bit_mask':mask})
 return rows
def shader(root):
 raw=(root/SOURCE).read_bytes();assert blob(raw)==BLOB
 data,codec=decompress(raw,limit=512*1024*1024)
 if data[:4]==b'SARC':
  _,members=parse_sarc(data);matches=[(k,v) for k,v in members if k.endswith('Park_UBER_All.Nin_NX_NVN.bfsha')];assert len(matches)==1
  member,b=matches[0]
 else:member=SOURCE;b=data
 assert b[:4]==b'FSHA' and b[12:14]==b'\xff\xfe'
 assert num(b,28,4)<=len(b)
 version=num(b,8,4)
 names=dictionary(b,num(b,0x50,8));p=num(b,0x48,8)
 assert names and string(b,num(b,p,8))==names[0]
 result={'source':SOURCE,'git_blob':BLOB,'source_sha256':sha(raw),'codec':codec,'member':member,'member_sha256':sha(b),'bytes':len(b),'version_hex':f'{version:08x}','shader_models':names,'first_model_offset':p,'runtime_channel_verified':False}
 # First record only; avoid guessing subsequent record strides. Exact name guard.
 assert names[0]=='park_uber',names
 stat=options(b,num(b,p+8,8),num(b,p+16,8))
 dyn=options(b,num(b,p+24,8),num(b,p+32,8))
 allopts={x['name']:x for x in stat+dyn};assert len(allopts)==len(stat)+len(dyn)
 result.update({'static_options':stat,'dynamic_options':dyn,'target_options':{k:allopts.get(k) for k in OPTIONS},'sampler_names':dictionary(b,num(b,p+64,8))})
 return result
def readzip(path,member):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  return json.loads(z.read(member))
def build(root,inputs,out):
 out.mkdir(parents=True,exist_ok=True)
 rows=[];windows=[]
 for k in (0,512,1024,1536):
  r=readzip(inputs/f'shared-{k}.zip','shared_texture_report.json')
  assert r['candidate_count']==1582 and r['scanned']==len(r['rows'])==min(512,1582-k)
  windows.append({'offset':k,'count':r['scanned']});rows.extend(r['rows'])
 assert len(rows)==len({r['path'] for r in rows})==1582
 hits={k:[{'path':r['path'],'git_blob':r['blob'],'source_sha256':r['source_sha256'],'texture':t} for r in rows for t in r['matches'] if t['name']==k] for k in sorted(TARGETS)}
 assert all(hits.values())
 shared={'scanned':len(rows),'windows':windows,'targets':hits,'errors':sum(len(r['errors']) for r in rows),'runtime_binding_verified':False}
 (out/'shared_texture_index.json').write_text(json.dumps(shared,indent=2)+'\n')
 print('shared hits',json.dumps({k:[x['path'] for x in v] for k,v in hits.items()}),flush=True)
 report=shader(root)
 fm=readzip(inputs/'shader-report.zip','house_shader_report.json')
 seen=collections.defaultdict(collections.Counter)
 for r in fm['rows']:
  for m in r['materials']:
   for k,v in m['shader_assign']['options'].items():
    if k in OPTIONS:seen[k][v]+=1
 report['fmat_option_values']={k:dict(v) for k,v in seen.items()}
 report['option_choice_crosscheck']={k:sorted(set(seen[k])-set((report['target_options'][k] or {}).get('choices',[]))) for k in OPTIONS}
 (out/'park_uber_option_audit.json').write_text(json.dumps(report,indent=2)+'\n')
 print('shader',json.dumps({k:v for k,v in report.items() if k not in ('static_options','dynamic_options')}),flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--inputs',type=Path,required=True);a.add_argument('--out',type=Path,required=True);x=a.parse_args();build(x.root,x.inputs,x.out)
