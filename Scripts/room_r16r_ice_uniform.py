#!/usr/bin/env python3
"""R16R: resolve original named float table and conditional remake value; no GPU row claim."""
import argparse,hashlib,json,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
BASE=0x100000
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def main(a):
 a.out.mkdir(parents=True,exist_ok=True)
 elf,nso,mapped,segments,raw,tags,rel=decode(Path('.'));es=parse_elf(elf);eb=min(s['vaddr'] for s in es)&~0xfff
 start,code=mapped[0]
 for i in range(0,len(code),4096):
  b=code[i:i+4096];assert get_bytes_va(elf,[s for s in es if s['flags']&1],eb+start+i,len(b))==b
 table=0x049a7820-BASE;strings=[]
 for i in range(12):
  slot=table+8*i;orig=struct.unpack('<Q',raw(slot,8))[0];r=rel.get(slot);target=r['addend'] if r and r.get('symbol')==0 and r.get('addend') is not None else orig
  try:
   s=bytearray()
   for j in range(128):
    c=raw(target+j,1)
    if c==b'\0':break
    s.extend(c)
   else:raise ValueError('unterminated')
   name=s.decode('ascii');assert get_bytes_va(elf,es,eb+target,len(s)+1)==bytes(s)+b'\0'
  except (AssertionError,ValueError,UnicodeError,KeyError,TypeError):name=None
  strings.append(dict(index=i,slot_va=hex(slot+BASE),raw_pointer=hex(orig),relocation=r,target_va=hex(target+BASE),name=name))
 assert [s['name'] for s in strings[:2]]==['const_float0','const_float1'],strings
 p=Path('derived/3.0.3/ghidra12.2/c/df/0152df00.c');src=p.read_bytes();s=src.decode()
 anchors=['DAT_0520f3b8 = 0','DAT_0520f3c8 = 1','uVar8 = *puVar19 & 7','uVar9 <= uVar8','fVar32 = (float)uVar8 * 0.125','PTR_s_const_float0_049a7820','(fVar32,plVar25,iVar11,iVar12)','((float)iVar7 * 0.125','FUN_01ad7260','FUN_01afd600']
 assert all(x in s for x in anchors),[x for x in anchors if x not in s]
 cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);ins=[]
 for x in cs.disasm(raw(0x0152df00-BASE,0x1bc0),0x0152df00):
  if x.mnemonic.startswith('fmul') or (x.mnemonic.startswith('fmov') and ('0.125' in x.op_str or '0x' in x.op_str)):ins.append(dict(va=hex(x.address),bytes=x.bytes.hex(),instruction=x.mnemonic+' '+x.op_str))
 meta=read(a.meta/'ResidualNativeModelRemakeCore.v1.json');ids={3497,3498,3499,3500,3501,3503};rows=[]
 params=read(a.params/'IceShaderParameterCore.v1.json')
 assert len(params['parameters_by_name']['const_float0'])==len(params['parameters_by_name']['const_float1'])==6
 for q in meta:
  if q['item_id'] not in ids:continue
  assert q['definition']['body_count']==7 and q['definition']['fabric_count']==0
  for k in q['keys']:
   assert k['conditional_body_in_range']
   rows.append(dict(model=q['requested_model'],item_id=q['item_id'],free_param=k['free_param'],additional_param=k['additional_param'],body_index=k['body_raw'],conditional_const_float0=k['body_raw']/8,possible_actor_flag_gate='bit9 clear',gpu_sampler_row=None,runtime_verified=False))
 assert len(rows)==8
 report=dict(table_entries=len(strings),first_two_names=[s['name'] for s in strings[:2]],ice_keys=len(rows),ice_models=6,original_params=396,source_sha256=sha(src),elf_sha256=sha(elf),nso_sha256=sha(nso),native_conditionally_computed_uniform=True,gpu_gradient_row_verified=False,room_preview_keys=0,runtime_verified=False)
 save(a.out/'IceRemakeUniformCore.v1.json',dict(report=report,table=strings,rows=rows,arithmetic_instruction_candidates=ins,source_anchors=anchors));save(a.out/'report.json',report)
 print(json.dumps(report));print('FLOAT_TABLE',json.dumps(strings));print('ICE_UNIFORMS',json.dumps(rows));print('FLOAT_INSTRUCTIONS',json.dumps(ins))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for n in ('meta','params','out'):p.add_argument('--'+n,type=Path,required=True)
 main(p.parse_args())
