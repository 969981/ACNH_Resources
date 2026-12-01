#!/usr/bin/env python3
"""Matched original NSO/ELF direct display-call audit; not a runtime trace."""
import argparse,bisect,collections,hashlib,json,struct,subprocess
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_delivery_direct_xrefs import scan,selftest
BASE=0x100000
TARGETS=(0x0152744c,0x01527740,0x015281a0,0x01529f40,0x0152a7e0,0x0152da00,0x0152df00,0x01473460)
def main(root,out):
 out.mkdir(parents=True,exist_ok=True);selftest()
 elf,nso,mapped,segments,raw,tags,rel=decode(root)
 es=parse_elf(elf);eb=min(s['vaddr'] for s in es)&~0xfff;start,code=mapped[0]
 # Ghidra uses a rebased image; ELF PT_LOAD base is independent.
 assert eb%4096==0
 for i in range(0,len(code),4096):
  chunk=code[i:i+4096];assert get_bytes_va(elf,[s for s in es if s['flags']&1],eb+start+i,len(chunk))==chunk
 targets={x-BASE for x in TARGETS};assert all(start<=x<start+len(code) for x in targets)
 hits=scan(code,start,targets)
 croot='derived/3.0.3/ghidra12.2/c'
 paths=subprocess.check_output(['git','ls-tree','-r','--name-only','HEAD','--',croot],cwd=root).decode().splitlines()
 entries=sorted(int(Path(p).stem,16) for p in paths if p.endswith('.c') and len(Path(p).stem)==8)
 assert len(entries)>10000
 cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
 def window(site,lo=96,hi=28):
  a=max(start,site-lo);end=min(start+len(code),site+hi)
  return [dict(va=hex(i.address+BASE),bytes=i.bytes.hex(),instruction=i.mnemonic+' '+i.op_str) for i in cs.disasm(code[a-start:end-start],a)]
 for h in hits:
  site=int(h['site_va'],16);i=bisect.bisect_right(entries,site)-1
  h['nearest_export_candidate']=hex(entries[i]) if i>=0 else None
  h['next_export_candidate']=hex(entries[i+1]) if i+1<len(entries) else None
  h['window']=window(site-BASE)
 refs=[]
 for dest,r in rel.items():
  if r.get('symbol')==0 and r.get('addend') in targets:
   refs.append(dict(destination_rva=hex(dest),destination_va=hex(dest+BASE),target_va=hex(r['addend']+BASE),relocation=r))
 report=dict(elf_sha256=hashlib.sha256(elf).hexdigest(),nso_sha256=hashlib.sha256(nso).hexdigest(),elf_image_base=hex(eb),ghidra_image_base=hex(BASE),text_bytes=len(code),words_scanned=len(code)//4,export_candidates=len(entries),targets=[hex(v) for v in TARGETS],direct_branch_candidates=len(hits),by_target=dict(collections.Counter(h['target_va'] for h in hits)),relative_relocation_candidates=len(refs),runtime_verified=False,constructor_input_verified=False)
 (out/'DisplayConstructorXrefCore.v1.json').write_text(json.dumps(dict(report=report,direct=hits,relative_relocations=refs),indent=2)+'\n')
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps(report));print('CONSTRUCTOR_XREFS',json.dumps([h for h in hits if int(h['target_va'],16)==0x0152744c]));print('RELOCATION_TARGETS',json.dumps(refs))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.out.resolve())
