#!/usr/bin/env python3
"""Read-only replay of two authenticated artifacts; not native execution."""
import hashlib, json, sys, zipfile
from pathlib import Path

DIGESTS = ('6e7810b7d5bc965d53dc2519a9d4afbf35ea855092f29b014239e03659502e09',
           '65d6f157f2c50f96a34e9439b3067e13d2d1fbb1be38bc3c329ddbec6ad73e4f')
ACTION = {0xc6f7a0:'29e543b9',0xc6f7a4:'3f050071',0xc6f7a8:'80060054',
          0xc6f7f4:'62a20391',0xc6f7f8:'e1031f2a',0xc6f7fc:'6b753f94',0xc6f800:'c0030036',
          0xc6f818:'62a20391',0xc6f830:'ac3d4194',0xc6f834:'20020036',
          0xc6f848:'098140b9',0xc6f84c:'3f050071',0xc6f850:'68000054',
          0xc6f864:'61a20391',0xc6f874:'11773f14'}
ENTRY = {0x1c44dd0:'69d643b9',0x1c44dd4:'1f01096b',0x1c44dd8:'68da03b9',0x1c44ddc:'2a050054',
         0x1c44e80:'e8018052',0x1c44e84:'7fe601f9',0x1c44e88:'60e20d91',0x1c44e8c:'7fda03b9',0x1c44e90:'1e000014',
         0x1c44f08:'a81f00b9',0x1c44f0c:'a11f40b9',0x1c44f10:'94d88594',0x1c44f14:'a81f40b9',
         0x1c44f18:'69e243b9',0x1c44f1c:'1f01096b',0x1c44f20:'a1050054',0x1c44f24:'69ea43b9',
         0x1c44f28:'68fa41f9',0x1c44f38:'0b008012',0x1c44f50:'2b008052',0x1c44f54:'0b250129',
         0x1c44f58:'0a7d0229',0x1c44f64:'1f0100f9',0x1c44f68:'7ffa01f9'}

def check(rows, expected):
    index = {int(r['rva'],16):r for r in rows}
    for a,h in expected.items():
        if index[a]['bytes'] != h: raise ValueError(f'opcode drift {a:#x}')
    return [index[a] for a in expected]

def audit(paths):
    for p,d in zip(paths,DIGESTS):
        if hashlib.sha256(p.read_bytes()).hexdigest()!=d: raise ValueError('digest mismatch')
    with zipfile.ZipFile(paths[0]) as a, zipfile.ZipFile(paths[1]) as b:
        if a.testzip() or b.testzip(): raise ValueError('ZIP integrity')
        names={x['index']:x['name'] for x in json.loads(a.read('arrival_online_state_names.json'))['online_names']}
        action=next(x for x in json.loads(a.read('arrival_join_selection_methods.json'))['methods'] if x['name']=='EventFlowActionNetDemoLock')
        ar=next(x['window'] for x in action['methods'] if x['rva']=='0xc6f698')
        conn=json.loads(b.read('arrival_search_connect_state_binding.json'))
        states={x['id']:x for x in conn['states']}
        if states[13]['callbacks'][1]!='0x1c44d4c' or states[15]['name']!='cJoinGame': raise ValueError('state binding drift')
        controls={'action':check(ar,ACTION),'entry':check(conn['windows']['session_entry'],ENTRY)}
        masks=[]
        for label,mask,expected in [('leave',0x210011089,[0,3,7,12,16,28,33]),('leave_direct_error',0x20000100000,[20,41]),('purge',0x180006071089,[0,3,7,12,16,17,18,25,26,43,44])]:
            ids=[i for i in range(64) if mask>>i&1]
            if ids!=expected: raise ValueError('mask drift')
            masks.append({'label':label,'mask':hex(mask),'states':[{'id':i,'name':names[i]} for i in ids]})
        return {'schema':'acnh303-arrival-request-gate-offline-v1','artifact_digests':DIGESTS,'opcode_checks':sum(map(len,controls.values())),'controls':controls,'masks_from_c_exports':masks,'target15_publication':{'source_state':13,'target_state':15,'step_completion_branch':'0x1c44ddc','transition':'0x1c44f10','result_store':'0x1c44f54','clear':'0x1c44f68'},'source_blobs':{'01d4cda8.c':'b62aa55ce0c45e41cc4c462a28334ac301a679ce','01dbeee0.c':'5fa464d5d776ac5737484ecd0c51626bb1ddcbb8'},'overwrite_protection_proven':False,'runtime_verified':False,'production_eligible':False,'limits':'Masks transcribed from reviewed C exports, not independently decoded from ELF in this script. Entry state 13 publishes target 15 before JoinGame completion. No proof of global mailbox exclusivity or actual arrival.'}

if __name__=='__main__':
    if len(sys.argv)!=3: raise SystemExit('usage: script ARRIVAL_ZIP CONNECT_ZIP')
    print(json.dumps(audit([Path(x) for x in sys.argv[1:]]),indent=2))
