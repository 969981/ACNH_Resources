#!/usr/bin/env python3
"""Read-only lower streaming state evidence. No game execution."""
import argparse
import json
import struct
from pathlib import Path

ANCHORS = dict(item.split(':') for item in '''1b8356c:c87a40b9 1b83570:092d0051 1b83574:3f090071 1b83578:62020054 1b835c4:1f0d0071 1b835c8:a10c0054 1b83670:e1031f2a 1b83710:21008052 1b83748:880c8052 1b83754:88aa01b9 1b83758:c87a40b9 1b8375c:1f290071 1b8376c:c9e68052 1b83770:1f01096a 1b83778:c84a4339 1b8377c:88aa01b9 1b83d64:087840b9 1b83d6c:092d0051 1b83d70:3f090071 1b83d74:62020054 1b83dc0:1f190071 1b83dc4:810c0054 1b83e6c:e1031f2a 1b83f08:21008052 1b83f40:880c8052 1b83f48:88aa01b9 1b83f50:a87a40b9 1b83f54:1f290071 1b83f64:c9e68052 1b83f68:1f01096a 1b83f70:a84a4339 1b83f74:88aa01b9'''.split())
BUSY = [1, 2, 4, 5, 8, 9, 10]
WATCH = {'state': (0x78, 4), 'length': (0x90, 4), 'count_candidate': (0xbc, 4), 'member_d0': (0xd0, 2), 'progress': (0xd2, 1)}
REGION = (0x1a0000, 0x1c0000)
HELPERS = {'receive_init': 0x1b6e98, 'receive_preflight': 0x1b7008, 'send_init': 0x1b7440, 'send_preflight': 0x1b7558, 'peer_id': 0x1b73bc}
# Integer unsigned-immediate STR, STRB, STRH only. Overlaps included.
def store(word):
    tag = word & 0xffc00000
    widths = {0x39000000:1, 0x79000000:2, 0xb9000000:4, 0xf9000000:8}
    width = widths.get(tag)
    if not width:
        return None
    off = ((word >> 10) & 0xfff) * width
    return off, width, (word >> 5) & 31, word & 31

def movz(word, reg):
    if word & 0x7f800000 != 0x52800000 or word & 31 != reg:
        return None
    return ((word >> 5) & 0xffff) << (16 * ((word >> 21) & 3))

def selftest():
    assert [i for i in range(11) if 0x736 & (1 << i)] == BUSY
    assert store(0xb9007828) == (0x78,4,1,8)
    assert store(0x39034828) == (0xd2,1,1,8)
    assert store(0xb9407828) is None
    assert movz(0x528000c8,8) == 6
    assert movz(0x528000c8,9) is None
    assert len(ANCHORS) == 32
    print('lower transport selftest: 7/7')

def run(root, out):
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf, get_bytes_va
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    elf, nso, mapped, _, raw, _, rel = dec.decode(root)
    sections = parse_elf(elf)
    base = min(s['vaddr'] for s in sections) & ~0xfff
    cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    def checked(a,n):
        b = raw(a,n)
        if get_bytes_va(elf,sections,base+a,n) != b:
            raise ValueError('NSO/ELF mismatch '+hex(a))
        return b
    def window(a,n):
        return [{'rva':hex(i.address),'va':hex(i.address+0x100000),'bytes':bytes(i.bytes).hex(),'instruction':i.mnemonic+' '+i.op_str} for i in cs.disasm(checked(a,n),a)]
    for a,h in ANCHORS.items():
        if checked(int(a,16),4).hex()!=h:
            raise ValueError('consumer anchor drift '+a)
    start,end=REGION
    code=checked(start,end-start)
    words=[x[0] for x in struct.iter_unpack('<I',code)]
    candidates=[]
    calls=[]
    for i,w in enumerate(words):
        a=start+4*i
        if w & 0xfc000000 == 0x94000000:
            imm=w & 0x3ffffff
            if imm & 0x2000000: imm-=0x4000000
            target=a+imm*4
            if target in HELPERS.values():
                calls.append({'rva':hex(a),'target':hex(target),'window':window(a-0x20,0x44)})
        s=store(w)
        if not s: continue
        off,width,rn,rt=s
        fields=[k for k,(p,n) in WATCH.items() if off<p+n and off+width>p]
        if not fields or rn==31: continue
        # Adjacent MOVZ only: a candidate, never a reaching-definition proof.
        hint=0 if rt==31 else movz(words[i-1],rt) if i else None
        candidates.append({'rva':hex(a),'fields':fields,'offset':hex(off),'width':width,'base_register':rn,'value_register':rt,
            'adjacent_constant_hint':hint,'receiver_verified':False,'window':window(a-0x28,0x54)})
    focus=[{'name':k,'rva':hex(a),'window':window(a,0x100)} for k,a in HELPERS.items()]
    refs=[{'slot':hex(a),'target':hex(r['addend'])} for a,r in rel.items() if r.get('addend') in HELPERS.values()]
    report={'schema':'acnh303-lower-streaming-state-v1','anchors':len(ANCHORS),'active_mask':'0x736','active_states':BUSY,
            'state_consumers':{'send_success':3,'receive_success':6,'failure_class':[11,12]},
            'region':[hex(start),hex(end)],'candidates':candidates,'helper_calls':calls,'helper_relocations':refs,'focus':focus,
            'runtime_verified':False,'production_eligible':False,
            'limits':'Immediate scalar unsigned STR only, bounded region, SP excluded. Receiver, constant reachability, chunk coverage, success producer and global completeness are not inferred from offsets.'}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('ARRIVAL_LOWER_STREAMING_STATE',json.dumps({'anchors':len(ANCHORS),'candidates':len(candidates),'calls':len(calls),'relocations':len(refs),'active_states':BUSY,'runtime_verified':False}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selftest',action='store_true')
    p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.selftest:selftest()
    elif a.out is None:p.error('--out required')
    else:run(a.root,a.out)
