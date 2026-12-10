#!/usr/bin/env python3
"""Original Shader archive and ice FMAT structural string cross-reference.
Bounded NW strings and pointer candidates only, not GPU disassembly."""
import argparse,collections,hashlib,json,re,struct
from pathlib import Path
from acnh_formats import detect,decompress,parse_sarc
from acnh303_round47_cedar_fmat import parse_fres
ROOT=Path('e10617820db06889e1638499478da0de_NCA/1/Shader')
SOURCES={'Park_Proc.Nin_NX_NVN.release.szs':(46864,'a9eeeed66ea60fa24cc551bfe2c8b3edce328dab'),'Park_UBER_All.Nin_NX_NVN.szs':(14512785,'b290dd85bf7ca23bc5b969a79e520048f5bde1af'),'apkg.Nin_NX_NVN.release.szs':(155921,'2bac26fb0e8e33e2d127c8b7b8cf57023e445a74')}
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(('blob %d\0'%len(b)).encode()+b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def walk(b,name,depth=0):
 assert depth<=5
 kind=detect(b)
 if kind in ('yaz0','zstd'):
  raw,_=decompress(b,limit=256*1024*1024);yield from walk(raw,name,depth+1)
 elif kind=='sarc':
  _,members=parse_sarc(b)
  for n,x in members:yield from walk(x,name+'/'+n,depth+1)
 else:yield name,b
def nw(b,p):
 if not 0<p<=len(b)-3:return None
 n=struct.unpack_from('<H',b,p)[0]
 if not 0<n<=128 or p+2+n>=len(b) or b[p+2+n]!=0:return None
 s=b[p+2:p+2+n]
 if not all(0x20<=c<0x7f for c in s):return None
 return s.decode()
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 ev=read(a.raw/'batch01_evidence.json');assert len(ev)==6
 prior=read(a.params/'IceShaderParameterCore.v1.json');assert len(prior['materials'])==6
 mats=[]
 for e in ev:
  leaf,=[l for l in e['leaves'] if l['format']=='bfres'];b=(a.raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256']
  m,=parse_fres(b)['materials'];old,=[p for p in prior['materials'] if p['source']==e['stem']];assert m['source_param_buffer_sha256']==old['source_param_buffer_sha256']
  p=m['header_offset'];refs=[]
  for off in range(8,0x98,8):
   t=struct.unpack_from('<Q',b,p+off)[0]
   if not 0<t<len(b):continue
   row=dict(field=hex(off),target=hex(t),first32=b[t:t+32].hex(),direct_nw_string=nw(b,t),indirect_nw_strings=[])
   for j in range(0,min(0x80,len(b)-t)-7,8):
    addr=struct.unpack_from('<Q',b,t+j)[0];s=nw(b,addr)
    if s:row['indirect_nw_strings'].append(dict(field=hex(j),target=hex(addr),name=s))
   refs.append(row)
  # Gather exact length-prefixed strings, but do not infer shader selection from occurrence.
  strings=[]
  for match in re.finditer(rb'[ -~]{3,100}\x00',b):
   p0=match.start()-2
   if p0>=0 and nw(b,p0)==match.group()[:-1].decode():strings.append(dict(offset=hex(p0),name=match.group()[:-1].decode()))
  names={r['name'] for r in strings}
  mats.append(dict(model=e['stem'],source_sha256=sha(b),material=m['name'],pointer_candidates=refs,shader_related_strings=[r for r in strings if re.search(r'Park|UBER|shader|grad|_Grd|const_float|sampler',r['name'],re.I)],all_string_count=len(names)))
 assert len(mats)==6
 terms={'const_float0','const_float1','mReBody_Grd','mReBody_Mix'}
 for m in mats:
  terms.update(x['name'] for x in m['shader_related_strings'] if re.search(r'Park|UBER',x['name'],re.I))
 archives=[];hits=[]
 for name,(size,digest) in SOURCES.items():
  b=(ROOT/name).read_bytes();assert len(b)==size and gitsha(b)==digest
  for member,data in walk(b,name):
   row=dict(archive=name,member=member,magic=data[:8].hex(),bytes=len(data),sha256=sha(data),matches={})
   for t in sorted(terms):
    needle=t.encode()+b'\0';offsets=[];pos=0;count=0
    while True:
     pos=data.find(needle,pos)
     if pos<0:break
     if pos==0 or data[pos-1]<32 or data[pos-1]>126:
      count+=1
      if len(offsets)<24:offsets.append(pos)
     pos+=len(needle)
    if count:row['matches'][t]=dict(count=count,offsets=offsets)
   archives.append(row)
   if row['matches']:hits.append(row)
 report=dict(archives=len(SOURCES),members=len(archives),member_magic_histogram=dict(collections.Counter(r['magic'][:8] for r in archives)),ice_models=6,search_terms=sorted(terms),matching_members=len(hits),exact_gpu_program_verified=False,gradient_row_verified=False,room_preview_keys=0,runtime_verified=False)
 save(a.out/'IceShaderArchiveBindingCore.v1.json',dict(report=report,materials=mats,archives=archives));save(a.out/'report.json',report)
 print(json.dumps(report));print('ICE_SHADER_STRINGS',json.dumps([{k:v for k,v in m.items() if k!='pointer_candidates'} for m in mats]));print('ARCHIVE_MATCHES',json.dumps([dict(member=r['member'],magic=r['magic'],bytes=r['bytes'],matches={k:v['count'] for k,v in r['matches'].items()}) for r in hits]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('raw','params','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
