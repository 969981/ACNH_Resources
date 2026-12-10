#!/usr/bin/env python3
"""Bound original BFSHA embedded binary candidates and FMAT pointer references.
No shader-variation or GPU execution semantics inferred from names alone."""
import argparse,collections,hashlib,json,struct,re
from pathlib import Path
from room_r16u_ice_shader_archive import ROOT,SOURCES,walk,gitsha,sha,nw
from acnh303_round47_cedar_fmat import parse_fres
from room_r15h_texture_core import fmat_refs
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def words(b,p,n):return [dict(offset=hex(i),word=hex(struct.unpack_from('<Q',b,i)[0])) for i in range(p,min(p+n,len(b))-7,8)]
def hits(b,needle):
 pos=0
 while True:
  pos=b.find(needle,pos)
  if pos<0:return
  yield pos;pos+=len(needle)
def refs(b,addresses,lo=0,hi=None):
 hi=len(b) if hi is None else min(hi,len(b));out=[]
 for n,addr in addresses:
  for ptr in {addr,addr+2}:
   for p in hits(b,struct.pack('<Q',ptr)):
    if lo<=p<hi and p%8==0:out.append(dict(name=n,target=hex(ptr),reference=hex(p),target_kind='string_prefix' if ptr==addr else 'string_payload'))
 return sorted(out,key=lambda x:int(x['reference'],16))
def strings(b,names):
 out=[]
 for n in names:
  for pos in hits(b,n.encode()+b'\0'):
   if pos>=2 and nw(b,pos-2)==n:out.append((n,pos-2))
 return out
def main(a):
 a.out.mkdir(parents=True,exist_ok=True);prior=read(a.prior/'IceShaderArchiveBindingCore.v1.json');ev=read(a.raw/'batch01_evidence.json');assert len(ev)==6
 names=['Park_UBER','park_uber','park_base0','_grd0','mReBody_Grd','mReBody_Nrm','mReBody_Mix','const_float0','const_float1']
 materials=[]
 for e in ev:
  leaf,=[l for l in e['leaves'] if l['format']=='bfres'];b=(a.raw/'raw'/leaf['file']).read_bytes();assert sha(b)==leaf['sha256']
  m,=parse_fres(b)['materials'];old,=[r for r in prior['materials'] if r['model']==e['stem']];assert sha(b)==old['source_sha256']
  p=m['header_offset'];s=strings(b,names);r=refs(b,s,0,min(len(b),0x100000))
  fm,=list(fmat_refs(b));assert 'mReBody_Grd' in fm['texture_refs'];tt=fm['texture_refs'].index('mReBody_Grd');tp=struct.unpack_from('<Q',b,p+0x30)[0];rawtex=struct.unpack_from('<Q',b,tp+tt*8)[0];assert nw(b,rawtex)=='mReBody_Grd'
  materials.append(dict(model=e['stem'],source_sha256=sha(b),fmat_offset=hex(p),texture_ref_index=tt,texture_ref_pointer=hex(tp+tt*8),texture_name_pointer=hex(rawtex),texture_names=fm['texture_refs'],string_offsets=[dict(name=n,offset=hex(at)) for n,at in s],pointer_refs=r,fmat_words=words(b,p,0xa8),uniforms=[q for q in m['shader_params'] if q['name'] in ('const_float0','const_float1')]))
 assert len(materials)==6
 archives=[];embedded=[]
 for n,(size,digest) in SOURCES.items():
  src=(ROOT/n).read_bytes();assert len(src)==size and gitsha(src)==digest
  for member,b in walk(src,n):
   if b[:4]!=b'FSHA':continue
   old,=[x for x in prior['archives'] if x['member']==member];assert old['sha256']==sha(b)
   ss=strings(b,names);rr=refs(b,ss)
   chunks=[];raw_hits=list(hits(b,b'BNSH'))
   for pos in raw_hits:
    if pos+0x40>len(b) or b[pos+12:pos+14]!=b'\xff\xfe':continue
    length=struct.unpack_from('<I',b,pos+0x1c)[0]
    if length<0x70 or pos+length>len(b):continue
    x=b[pos:pos+length]
    # Require a real BNSH file header, internal block pointer and section tag.
    block=struct.unpack_from('<H',x,0x16)[0]
    rec=dict(offset=hex(pos),bytes=length,sha256=sha(x),first_block_offset=hex(block),first_block_magic=x[block:block+4].hex(),status='bounded_header_candidate')
    if 0x20<=block<=length-16 and x[block:block+4]==b'grsc':
     rec['status']='bounded_grsc_candidate'
    chunks.append(rec);embedded.append(dict(rec,member=member))
   # Raw dictionary and BNSH xrefs are evidence offsets, not assigned schema.
   archives.append(dict(member=member,bytes=len(b),sha256=sha(b),header_hex=b[:0xc0].hex(),string_offsets=[dict(name=n,offset=hex(at)) for n,at in ss],pointer_refs=rr,raw_bnsh_magic_count=len(raw_hits),bounded_bnsh=chunks,dict_magic_offsets=[hex(p) for p in list(hits(b,b'_DIC'))[:100]]))
 assert len(archives)==2
 report=dict(ice_models=6,exact_gradient_texture_refs=len(materials),material_pointer_refs=sum(len(m['pointer_refs']) for m in materials),archives=len(archives),archive_pointer_refs=sum(len(x['pointer_refs']) for x in archives),raw_bnsh_magic=sum(x['raw_bnsh_magic_count'] for x in archives),bounded_bnsh_candidates=len(embedded),unique_bnsh_candidates=len({x['sha256'] for x in embedded}),exact_gpu_program_verified=False,gradient_row_verified=False,runtime_verified=False)
 save(a.out/'IceShaderProgramPointerCore.v1.json',dict(report=report,materials=materials,archives=archives));save(a.out/'report.json',report)
 print(json.dumps(report));print('GRADIENT_REFS',json.dumps([dict(model=m['model'],index=m['texture_ref_index'],ref=m['texture_ref_pointer'],refs=m['pointer_refs'],uniforms=m['uniforms']) for m in materials]));print('BFSHA_PROGRAMS',json.dumps([dict(member=x['member'],header=x['header_hex'],string_offsets=x['string_offsets'],refs=x['pointer_refs'],raw_bnsh_magic=x['raw_bnsh_magic_count'],bounded_bnsh=x['bounded_bnsh']) for x in archives]))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('raw','prior','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
