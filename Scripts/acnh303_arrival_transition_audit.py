#!/usr/bin/env python3
"""Read-only offline audit of state transition helper and two completion paths."""
import hashlib, json, sys, zipfile
from pathlib import Path

DIGEST = 'ec2a81fe948c4d9910b526c45ee6ac8263198b008e8375f14e61ff4bf310db4a'
HELPER = {
    0x3dbb16c:'080840b9', 0x3dbb178:'1f050031', 0x3dbb17c:'c0010054',
    0x3dbb1a0:'280940f9', 0x3dbb1a8:'00013fd6', 0x3dbb1bc:'89c200f8',
    0x3dbb1c4:'89860039', 0x3dbb1d4:'880a00b9', 0x3dbb200:'00013fd6',
    0x3dbb218:'937e0129', 0x3dbb21c:'88260229', 0x3dbb224:'88860039',
    0x3dbb258:'20001fd6',
}
LEAVE = {0x1c47600:'c8048052',0x1c47604:'60e20d91',0x1c47610:'d4ce8594',
    0x1c4761c:'68008052',0x1c47620:'7fe601f9',0x1c47624:'60e20d91',
    0x1c47628:'7fda03b9',0x1c47634:'cbce8594'}
ROLLBACK = {0x1c494d4:'c8048052',0x1c494d8:'60e20d91',0x1c494e0:'08028052',
    0x1c494e4:'7fe601f9',0x1c494e8:'60e20d91',0x1c494ec:'7fda03b9',
    0x1c4954c:'c8048052',0x1c49558:'02c78594'}

def require(ok, label):
    if not ok: raise ValueError(label)

def controls(data, entry, expected):
    rows = next(x['window'] for x in data['focus'] if int(x['rva'],16)==entry)
    indexed = {int(x['rva'],16):x for x in rows}
    for a,h in expected.items():
        require(indexed[a]['bytes']==h, f'opcode drift {a:#x}')
    return [indexed[a] for a in expected]

def audit(path):
    require(hashlib.sha256(path.read_bytes()).hexdigest()==DIGEST,'artifact digest mismatch')
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None,'ZIP integrity')
        read=lambda n:json.loads(z.read(n+'.json'))
        d=read('arrival_leave_transition_dispatch')
        r=read('arrival_rollback_visitor_tables')
        names={x['index']:x['name'] for x in read('arrival_online_state_names')['online_names']}
        require(len(names)==47,'state inventory drift')
        require({i:names[i] for i in (3,15,16,24,36,38)}=={3:'State::cReady',15:'State::cJoinGame',16:'State::cVisitor',24:'State::cVisitorLeave',36:'State::cRollbackVisitor',38:'State::cError'},'state names drift')
        require(d['normal_leave']=={'success_target':3,'error_target':38},'leave mapping')
        require(d['rollback_visitor']=={'success_target':16,'error_target':38},'rollback mapping')
        require(r['state_id']==36,'rollback state id')
        groups={'transition_helper':controls(d,0x3dbb160,HELPER),
            'leave':controls(d,0x1c4752c,LEAVE),'rollback':controls(r,0x1c49350,ROLLBACK)}
        generation=read('arrival_cache_request_generation_model')
        require(generation['model_case_count']==7 and len(generation['cases'])==7,'generation model drift')
        cancel=read('arrival_cache_cancel_noop')
        require(cancel['hook']['single_ret'] is True,'cancel hook drift')
        return {'schema':'acnh303-arrival-transition-offline-v1','artifact_sha256':DIGEST,
            'zip_entries':len(z.namelist()),'checks':sum(map(len,groups.values())),
            'controls':groups,'state_count':len(names),'state_names':names,
            'fsm_offset':0x378,'current_state_offset':0x380,
            'completion_targets':{'leave':d['normal_leave'],'rollback':d['rollback_visitor']},
            'generation_model_cases':generation['model_case_count'],
            'writer_candidate_counts':cancel['writer_scan']['candidate_counts'],
            'global_serialization_proven':False,'runtime_verified':False,'production_eligible':False,
            'limits':'Fixed artifact replay. Helper dispatches old and new state callbacks; no proof of external admission, lock ownership, callback lifetime, or reachable concurrency.'}

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
