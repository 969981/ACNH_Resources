#!/usr/bin/env python3
"""Pinned static evidence replay, not native execution."""
import hashlib, json, sys, zipfile
from pathlib import Path
DIGEST = '7a11213f3df55fb479c524d874d952d782168d1d12584f968ef970c2c351e065'

def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None: raise ValueError('ZIP integrity')
        read = lambda name: json.loads(z.read(name + '.json'))
        d = read('arrival_layer_selector_provenance')
        assert (d['got'], d['got_target'], d['address_point']) == ('0x4acb468','0x4a5e8e8','0x4a5e8f8')
        controls = []
        def check(rows, addr, words):
            ix = {int(r['rva'],16):r for r in rows}
            for i,h in enumerate(words.split()):
                q = ix[addr+4*i]
                if q['bytes'] != h: raise ValueError(f'opcode drift {q}')
                controls.append(q)
        for slot, addr, words in [(0,0x3756f54,'09a04129 3f01086b 0a0840b9 2bc1881a 1f01096b 08b1891a 7f010a6b 00d58a1a c0035fd6'),(8,0x3756f78,'0aa04129 1f010a6b 090840b9 0bb18a1a 5f01086b 48c1881a 2a050051 3f010b6b 40c1881a c0035fd6')]:
            s = next(x for x in d['slots'] if int(x['offset'],16)==slot)
            assert int(s['target'],16)==addr and s['relocation']['addend']==addr
            check(s['window'],addr,words)
        f = read('arrival_native_field_grid')['focus']
        for name,a in [('small',0x11ca3b4),('medium',0x11c732c),('large',0x11cf644)]:
            check(next(x['window'] for x in f if x['name']=='item_layer_'+name+'_ctor'),a,'08700691 2900c0d2 090100f9 28008052 08900639 089801b9')
        f = next(x['window'] for x in d['focus'] if x['name']=='cached_selector')
        check(f,0x1159364,'88924639 80420691 89ca40f9 287968f8 00013fd6 809a01b9')
        f = next(x['window'] for x in d['focus'] if x['name']=='snapshot_index')
        check(f,0x1159078,'080540f9 00013fd6 08068052 1f080071 0854a89b')
        f = next(x['window'] for x in read('arrival_field_cache_terrain_provenance')['focus'] if x['name']=='cache_rebuild_dispatch')
        check(f,0x1284c48,'f750fb97 e00314aa bf51fb97')
        cases=[]
        for current in (0,1):
            for success in (False,True):
                previous = current-1 if current>0 else 1
                cases.append({'before':current,'snapshot_succeeds':success,'after':previous})
        return {'schema':'acnh303-selector-cycle-offline-v1','artifact_sha256':DIGEST,'instruction_checks':len(controls),'controls':controls,'cases':cases,'native_generation_proven':False,'selector_change_implies_copy_success':False,'runtime_verified':False,'production_eligible':False,'limits':'Abstract cases assume stable valid selector, default bounds and method index, and ordinary return to the observed dispatcher; not proof of runtime reachability or map identity.'}
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
