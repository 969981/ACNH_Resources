#!/usr/bin/env python3
"""Offline verification of result binding and completion in a fixed native artifact."""
import hashlib, json, sys, zipfile
from pathlib import Path

DIGEST = '6e7810b7d5bc965d53dc2519a9d4afbf35ea855092f29b014239e03659502e09'

def check(rows, expected):
    index = {int(r['rva'], 16): r for r in rows}
    result = []
    for a, h in expected.items():
        if index[a]['bytes'] != h:
            raise ValueError(f'opcode mismatch {a:#x}')
        result.append(index[a])
    return result

def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('artifact digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError('ZIP integrity failure')
        read = lambda n: json.loads(z.read(n + '.json'))
        def focus(n, a):
            return next(x['window'] for x in read(n)['focus'] if int(x['rva'],16)==a)
        action = next(x for x in read('arrival_join_selection_methods')['methods'] if x['name']=='EventFlowActionNetDemoLock')
        method = lambda a: next(x['window'] for x in action['methods'] if int(x['rva'],16)==a)
        groups = {}
        groups['bind'] = check(method(0xc6f698), {0xc6f740:'098143b9',0xc6f744:'3f310071',0xc6f748:'24194a7a',0xc6f74c:'61090054',0xc6f750:'ea018052',0xc6f754:'69a20391',0xc6f758:'0ae103b9',0xc6f75c:'0ac10f91',0xc6f760:'09f901f9',0xc6f764:'2a0100f9',0xc6f768:'08f941f9',0xc6f76c:'1ffd00a9'})
        groups['poll'] = check(method(0xc6f894), {0xc6f894:'08f040b9',0xc6f898:'08050034',0xc6f8b0:'1f050071',0xc6f8b8:'68b200b9',0xc6f8c0:'68a65e29',0xc6f914:'68f240b9'})
        groups['init'] = check(focus('arrival_post_completion',0x1c41970), {0x1c419a0:'7ffa01f9',0x1c419a4:'7ff601f9',0x1c419a8:'7ff201f9'})
        for name, file, entry, base, stores in (
            ('join','arrival_join_completion',0x1c453f4,0x1c45564,0x1c455a0),
            ('leave','arrival_leave_transition_dispatch',0x1c4752c,0x1c4763c,0x1c47678),
            ('rollback','arrival_rollback_visitor_tables',0x1c49350,0x1c49560,0x1c495e0),
            ('visitor','arrival_join_completion',0x1c455ec,0x1c45688,0x1c45774)):
            groups[name] = check(focus(file,entry), {base:'69e243b9',base+4:'1f01096b',base+12:'69ea43b9',base+16:'68fa41f9',base+24:'e80100b4' if name in ('join','leave') else ('080400b4' if name=='rollback' else '680700b4'),base+28:'69ea43b9',base+32:'0b008012',base+36:'6aee43b9',stores:'0b250129',stores+4:'0a7d0229',stores+8:'68fa41f9',stores+16:'1f0100f9',stores+20:'7ffa01f9'})
        groups['error30'] = check(focus('arrival_join_completion',0x1c54e2c), {0x1c54e58:'c8038052',0x1c54e5c:'40008052',0x1c54e60:'68f601f9'})
        imports = read('arrival_cache_registration_sync')['import_symbols']
        if [x['symbol_name'] for x in imports] != ['_ZN2nn2os9LockMutexEPNS0_9MutexTypeE','_ZN2nn2os11UnlockMutexEPNS0_9MutexTypeE']:
            raise ValueError('mutex import drift')
        return {'schema':'acnh303-arrival-result-offline-v1','artifact_sha256':DIGEST,'zip_entries':len(z.namelist()),'opcode_checks':sum(map(len,groups.values())),'controls':groups,'imports':imports,'binding':{'action':'EventFlowActionNetDemoLock','start':'0xc6f698','poll':'0xc6f894','admitted_states':[10,12],'expected_state':15,'manager_result_pointer':0x3f0,'action_result_offset':0xe8,'result_backlink_offset':0,'result_status_offset':8,'result_detail_offsets':[12,16,20]},'completion':{'expected_state_offset':0x3e0,'detail_offsets':[0x3e8,0x3ec],'success_status':1,'failure_status':-1,'clears_both_links':True},'native_generation_field_proven':False,'runtime_verified':False,'production_eligible':False,'limits':'Fixed artifact replay; target state equality is not unique request identity, admission is local to one binding branch, and state completion is not map arrival.'}

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
