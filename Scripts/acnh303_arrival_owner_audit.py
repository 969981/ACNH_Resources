#!/usr/bin/env python3
"""Read-only replay of NetDemoLock ownership guards from a pinned artifact."""
import hashlib, json, sys, zipfile
from pathlib import Path

DIGEST = '6e7810b7d5bc965d53dc2519a9d4afbf35ea855092f29b014239e03659502e09'
CONTROLS = {
    'destructor': {0xc6f5dc:'088c4ef8',0xc6f5e0:'e80000b4',0xc6f5e4:'090140f9',0xc6f5e8:'3f0100f1',0xc6f5ec:'201140fa',0xc6f5f0:'61000054',0xc6f5f4:'1f0000f9',0xc6f5f8:'1f0100f9',0xc6f5fc:'c0035fd6'},
    'deleting_destructor': {0xc6f61c:'288d4ef8',0xc6f624:'e80000b4',0xc6f628:'0a0140f9',0xc6f62c:'5f0100f1',0xc6f630:'401149fa',0xc6f634:'61000054',0xc6f638:'3f0100f9',0xc6f63c:'1f0100f9',0xc6f654:'ef6fad94',0xc6f670:'40001fd6',0xc6f680:'a460d717'},
    'constructor': {0x103cc0c:'08218052',0x103cc1c:'00218052',0x103cc88:'1fd800b9',0x103cc90:'007c0ea9',0x103cc98:'1f7c0fa9',0x103cca4:'090000f9'},
    'start': {0xc6f848:'098140b9',0xc6f84c:'3f050071',0xc6f850:'68000054',0xc6f854:'28008052',0xc6f858:'0a000014',0xc6f85c:'000940f9',0xc6f860:'c00000b4',0xc6f864:'61a20391',0xc6f874:'11773f14',0xc6f880:'687e0fa9'},
    'poll': {0xc6f894:'08f040b9',0xc6f898:'08050034',0xc6f8b0:'1f050071',0xc6f8b8:'68b200b9',0xc6f8c8:'3f490071',0xc6f8e4:'29008652',0xc6f8fc:'68b200b9',0xc6f91c:'48250029',0xc6f928:'49210129'},
    'noop': {0xc6f9f4:'c0035fd6'},
}

def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None: raise ValueError('ZIP integrity')
        f=next(x for x in json.loads(z.read('arrival_join_selection_factories.json'))['factories'] if x['name']=='EventFlowActionNetDemoLock')
        v=next(x for x in f['vtable_store_candidates'] if x['rva']=='0x103cca4' and x['address_point_candidate_va']=='0x4951e58')
        s={x['offset']:x for x in v['slots']}
        for off,t in ((0x10,0xc6f5d0),(0x18,0xc6f600),(0x40,0xc6f698),(0x48,0xc6f894),(0x50,0xc6f9f4)):
            if s[off]['relocation']['addend']!=t: raise ValueError('slot drift')
        m=next(x for x in json.loads(z.read('arrival_join_selection_methods.json'))['methods'] if x['name']==f['name'])
        rows={'constructor':f['constructor_window'],'destructor':s[0x10]['entry_window'],'deleting_destructor':s[0x18]['entry_window'],'noop':s[0x50]['entry_window'],'start':m['methods'][0]['window'],'poll':m['methods'][1]['window']}
        result={}
        for k,expected in CONTROLS.items():
            ix={int(r['rva'],16):r for r in rows[k]}
            for a,h in expected.items():
                if ix[a]['bytes']!=h: raise ValueError(f'opcode drift {a:#x}')
            result[k]=[ix[a] for a in expected]
        # Abstract truth table of the observed destructor comparison, not execution.
        cases=[]
        for backlink,owner,want in ((False,None,False),(True,None,False),(True,'self',True),(True,'other',False)):
            clear=backlink and owner=='self'
            if clear!=want: raise ValueError('ownership model')
            cases.append({'backlink_present':backlink,'slot_owner':owner,'clears_both':clear})
        return {'schema':'acnh303-arrival-owner-offline-v1','artifact_sha256':DIGEST,'opcode_checks':sum(map(len,result.values())),'slot_checks':5,'controls':result,'object_size':0x108,'result_offset':0xe8,'owner_guard_cases':cases,'third_request_target':'0x1c4d4b8','third_request_body_verified':False,'runtime_verified':False,'production_eligible':False,'limits':'Destructor clears only a nonnull backlink whose current slot value equals self. Stale backlink lifetime and concurrency not proven. Truth table is a model, not native execution. No complete mailbox admission proof.'}

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
