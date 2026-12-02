#!/usr/bin/env python3
"""Cross-artifact static coverage and bounded request-owner access audit."""
import argparse, hashlib, json, re, zipfile
from pathlib import Path
from collections import defaultdict

RANGES={'join_slot1':(0x1b9f1c0,0x1b9f4cc),'join_slot2':(0x1b9f4cc,0x1b9f6a0),'connect_update':(0x1c4493c,0x1c44abc)}
FIELDS={0x1d0,0x1d8,0x1dc,*range(0x1e0,0x220,8),0x228,0x230}
MEM=re.compile(r'^(ldr|ldrb|ldrh|ldrsw|ldp|str|strb|strh|stp) (.+), \[(x\d+)(?:, #(0x[0-9a-f]+|\d+))?\]$')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archives',nargs='+',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    ins={};provenance=defaultdict(set);archives=[]
    for path in sorted(set(a.archives)):
        digest=hashlib.sha256(path.read_bytes()).hexdigest();before=len(ins)
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:raise ValueError('corrupt archive '+path.name)
            def walk(o,n):
                if isinstance(o,dict):
                    if all(k in o for k in ('rva','bytes','instruction')):
                        r=int(o['rva'],16);b=bytes.fromhex(o['bytes']);s=o['instruction'].strip()
                        if r in ins and ins[r][0]!=b:raise ValueError('conflicting bytes '+hex(r))
                        ins[r]=(b,s);provenance[r].add(path.name+':'+n)
                    for v in o.values():walk(v,n)
                elif isinstance(o,list):
                    for v in o:walk(v,n)
            for n in z.namelist():
                if n.endswith('.json'):walk(json.loads(z.read(n)),n)
            archives.append({'archive':path.name,'sha256':digest,'new_addresses':len(ins)-before})
    coverage={k:{'present_words':sum(r in ins for r in range(lo,hi,4)),'range_words':(hi-lo)//4} for k,(lo,hi) in RANGES.items()}
    # Bounded candidate formation; reject missing intervening instructions.
    # Not a CFG or exhaustive register-liveness proof.
    refs=[]
    for r,(_,s) in sorted(ins.items()):
        match=re.fullmatch(r'adrp (x\d+), #0x4ab2000',s)
        if not match:continue
        reg=match[1]
        for q in range(r+4,r+36,4):
            if q not in ins:break
            use=MEM.fullmatch(ins[q][1]);
            if use and use[1]=='ldr' and use[3]==reg and use[4]=='0x1d0':
                refs.append((r,q,use[2]));break
            # Conservative stop when the page register is explicitly overwritten.
            if ins[q][1].split(' ',1)[-1].split(',')[0]==reg:break
            if ins[q][1].split()[0] in ('b','bl','blr','br','ret') or ins[q][1].startswith(('b.','cb','tb')):break
    hits=[];root_refs=[]
    for r,q,gotreg in refs:
        # Root pointer is a load from the GOT-addressed global slot. Follow only
        # straight-line register copies / loads before any branch, call or gap.
        tags={gotreg:'global_slot'};access=[];stop='window_limit'
        for x in range(q+4,q+0x100,4):
            if x not in ins:stop='gap';break
            s=ins[x][1];op=s.split()[0];mm=MEM.fullmatch(s)
            if op in ('b','bl','blr','br','ret') or s.startswith(('b.','cb','tb')):stop='control_flow';break
            if mm:
                kind,operands,base,off=mm.groups();offset=int(off,0) if off else 0
                role=tags.get(base);regs=operands.split(', ')
                if role=='owner' and offset in FIELDS:
                    access.append({'rva':hex(x),'instruction':s,'offset':hex(offset),'kind':'load' if kind.startswith('ld') else 'store'})
                if kind.startswith('ld'):
                    for rr in regs:tags.pop(rr.replace('w','x',1),None)
                    if kind=='ldr' and len(regs)==1 and regs[0].startswith('x') and role=='global_slot' and offset==0:tags[regs[0]]='owner'
                continue
            mv=re.fullmatch(r'mov (x\d+), (x\d+)',s)
            if mv:
                val=tags.get(mv[2]);tags.pop(mv[1],None)
                if val:tags[mv[1]]=val
                continue
            # Unknown instruction: conservative invalidation of tagged operands.
            for rr in list(tags):
                if re.search(r'\b(?:'+rr+'|w'+rr[1:]+r')\b',s):tags.pop(rr,None)
            if not tags:stop='provenance_lost';break
        rec={'adrp':hex(r),'got_load':hex(q),'stop':stop,'accesses':access,'sources':sorted(provenance[q])}
        root_refs.append(rec)
        if access:hits.append(rec)
    result={'schema':'acnh303-join-archive-audit-v1','archives':archives,'unique_instruction_addresses':len(ins),'byte_conflicts':0,'coverage':coverage,'bounded_root_candidates':root_refs,'request_field_candidates':hits,'runtime_verified':False,'production_eligible':False,'limits':'Archived windows only, conservative straight-line tracking; no inference across control flow or unknown operations. No proof of absence of consumers in full ELF or actual generation binding.'}
    a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'archives':len(archives),'addresses':len(ins),'coverage':coverage,'root_candidates':len(root_refs),'field_candidates':hits},ensure_ascii=False))
if __name__=='__main__':main()
