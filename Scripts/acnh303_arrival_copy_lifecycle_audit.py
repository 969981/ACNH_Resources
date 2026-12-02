#!/usr/bin/env python3
"""Replay copy lifecycle evidence from an authenticated static artifact."""
import hashlib, json, sys, zipfile
from pathlib import Path
from collections import Counter
DIGEST = '5e9dcda69e56e61286574711554387391b9ce58efb1e0f5f6f6e98d3fc3fe587'
CLEAR = (0x1c56760,0x1c5686c,0x1c61d18,0x1c951dc)
COPY = {0x25f5064:'a0020054',0x25f5084:'fb3c6494',0x25f5090:'081940f9',0x25f5094:'00013fd6',0x25f50a0:'081940f9',0x25f50a4:'00013fd6',0x25f50b4:'41020054',0x25f50bc:'08010032',0x25f50c0:'684e1139',0x25f50d4:'1f7d00a9',0x25f50e4:'4a050051',0x25f50e8:'0a1000b9',0x25f50ec:'0b0d1ff8',0x25f50f0:'080c00f9'}
JOIN = {0x1c5907c:'68a24ab9',0x1c59088:'1f0d0071',0x1c5908c:'a0000054',0x1c59094:'e76f2694',0x1c59098:'28008052',0x1c5909c:'68de2a39'}
def check(rows, expected):
    ix={int(r['rva'],16):r for r in rows}
    for a,h in expected.items():
        if ix[a]['bytes']!=h: raise ValueError(f'opcode drift {a:#x}')
    return [ix[a] for a in expected]
def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST: raise ValueError('artifact digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None: raise ValueError('ZIP integrity')
        read=lambda n:json.loads(z.read(n+'.json'))
        gate=read('arrival_backend_gate_provenance')
        counts=Counter(x['kind'] for x in gate['access_candidates'])
        if counts!={'load':1671,'store':67}: raise ValueError('access inventory drift')
        restoration=read('arrival_backend_restoration')
        clears={int(x['rva'],16):x['window'] for x in restoration['clear_sites']}
        stores={int(x['site'],16):x['window'] for x in gate['access_candidates'] if x['kind']=='store'}
        groups={}
        for a in CLEAR:
            expected={a-8:'094d5139',a-4:'29191f12',a:'094d1139'}
            if check(clears[a],expected)!=check(stores[a],expected): raise ValueError('clear cross-report mismatch')
            groups[hex(a)]=check(clears[a],expected)
        vt=read('arrival_save_backend_vtables')['replacement_copy_descriptor']
        slots={int(s['offset'],16):s for s in vt['slots']}
        if vt['vtable_rva']!='0x498a790' or slots[0x30]['target_rva']!='0x2625fdc': raise ValueError('descriptor slot drift')
        groups['getter']=check(slots[0x30]['window'],{0x2625fdc:'00800091',0x2625fe0:'c0035fd6'})
        copy=next(x['window'] for x in read('arrival_mainfield_receive_provenance')['focus'] if x['name']=='copy_activate')
        groups['copy']=check(copy,COPY)
        join=next(x['window'] for x in read('arrival_join_backend_lifecycle')['focus'] if x['name']=='normal12_alternate14_start')
        groups['join']=check(join,JOIN)
        return {'schema':'acnh303-arrival-copy-lifecycle-offline-v1','artifact_sha256':DIGEST,'zip_entries':len(z.namelist()),'opcode_checks':sum(map(len,groups.values())),'access_candidates':dict(counts),'controls':groups,'descriptor_getter':{'slot':0x30,'returns_self_plus':0x20},'join_activation':{'mode_offset':0xaa0,'skip_mode':3,'ownership_flag_offset':0xab7},'copy_success_proven_by_selector':False,'generation_proven':False,'runtime_verified':False,'production_eligible':False,'limits':'Fixed artifact replay, not native execution. Four known clears are not an exhaustive interprocedural writer inventory. List bookkeeping and backend selection do not establish loaded map identity or publication epoch.'}
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
