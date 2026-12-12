#!/usr/bin/env python3
"""Aligned AArch64 immediate store candidates overlapping FtrModelLook flags.
Offset matches alone do not establish object identity or dataflow."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
BASE=0x100000
FIELD=0x1298
def store(w):
 # Integer STR unsigned immediate; excludes loads, pre/post-index and SIMD.
 if w&0x3fc00000!=0x39000000:return None
 width=1<<(w>>30);off=((w>>10)&0xfff)*width
 return (off,width,(w>>5)&31,w&31) if off<FIELD+4 and off+width>FIELD else None
def selftest():
 for width in (2,4,8):
  sz=width.bit_length()-1;w=0x39000000|(sz<<30)|((FIELD//width)<<10)|(19<<5)|8
  assert store(w)==(FIELD,width,19,8)
  assert store(w|0x00400000) is None
 assert store(0xb9000000) is None
def main(root,out):
 out.mkdir(parents=True,exist_ok=True);selftest()
 elf,nso,mapped,segments,raw,tags,rel=decode(root);es=parse_elf(elf);eb=min(s['vaddr'] for s in es)&~0xfff;start,code=mapped[0]
 for i in range(0,len(code),4096):
  chunk=code[i:i+4096];assert get_bytes_va(elf,[s for s in es if s['flags']&1],eb+start+i,len(chunk))==chunk
 cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);rows=[]
 for i,(w,) in enumerate(struct.iter_unpack('<I',code)):
  hit=store(w)
  if hit is None:continue
  off,width,rn,rt=hit;va=start+i*4+BASE;lo=max(0,i*4-48);hi=min(len(code),i*4+20)
  window=[dict(va=hex(x.address),bytes=x.bytes.hex(),instruction=x.mnemonic+' '+x.op_str) for x in cs.disasm(code[lo:hi],start+lo+BASE)]
  rows.append(dict(va=hex(va),offset=off,width=width,base_register=rn,source_register=rt,word=hex(w),context=window,owner_verified=False))
 # Known constructor and setup region: independent byte-matched evidence for direct-offset hits only.
 spans=[(0x0152744c,0x01527740,'constructor'),(0x01527740,0x015281a0,'setup'),(0x015281a0,0x01529f40,'dispatch_neighborhood'),(0x01529f40,0x0152a7e0,'display_3_7'),(0x0152a7e0,0x0152b000,'display_4_neighborhood')]
 known=[dict(x,region=label) for x in rows for a,b,label in spans if a<=int(x['va'],16)<b]
 report=dict(elf_sha256=hashlib.sha256(elf).hexdigest(),nso_sha256=hashlib.sha256(nso).hexdigest(),words_scanned=len(code)//4,immediate_store_candidates=len(rows),known_region_candidates=len(known),width_histogram=dict(collections.Counter(x['width'] for x in rows)),owner_verified=0,actor_flags_per_placement_verified=0,runtime_verified=False,coverage='integer unsigned immediate STR only; excludes adjusted bases, paired stores, SIMD, register offsets, indirect writes')
 def save(n,v):(out/n).write_text(json.dumps(v,indent=2)+'\n')
 save('ActorFlagsStoreCandidates.v1.json',rows);save('known_region_candidates.json',known);save('report.json',report)
 print(json.dumps(report));print('KNOWN_STORES',json.dumps([{k:v for k,v in x.items() if k!='context'} for x in known]))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.out.resolve())
