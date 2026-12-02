#!/usr/bin/env python3
"""Offline replay of the verified join-request and search-reset evidence."""
import argparse, hashlib, json, zipfile
from pathlib import Path
DIGESTS = ('d6531cfabc70bfcafbb95684445f486c9c0e3548ab51844bfe54382f58f0ce3a',
           'ba55f8c64905f10e63d69262505a7abfd7bf9f72e2835b48ea70315cb32a686b')
ANCHORS = {
    0x1b89068:'adrp x8, #0x4ab2000',0x1b8906c:'ldr x8, [x8, #0x1d0]',
    0x1b89074:'ldr x0, [x8]',0x1b89078:'bl #0x1b9cc70',
    0x1b9e17c:'strb wzr, [x0, #0x1d0]',
    0x1b9ee24:'mov x20, x0',0x1b9ee4c:'ldr w8, [x20, #0x78]',
    0x1b9ee50:'cmp w8, #6',0x1b9ee54:'b.ne #0x1b9ee60',
    0x1b9ee5c:'b #0x1b9eed0',0x1b9ee68:'strb wzr, [x20, #0x1d0]',
    0x1b9ee74:'str wzr, [x9, #0x20]',0x1b9ee94:'strb wzr, [x13, x12]',
    0x1b9fa84:'mov x20, x0',0x1b9fbdc:'strb wzr, [x20, #0x1d0]',
    0x1b9fbe0:'str wzr, [x9, #0x20]',0x1b9fc04:'strb wzr, [x13, x12]',
    0x1cc504c:'ldr x22, [x8]',0x1cc50fc:'stp x10, x8, [x22, #0x1d8]',
}
STATES={0:('cIdle','0x1b9e150'),8:('cFindSession','0x1b9ee10'),13:('cFindFriendsSession','0x1b9fa60')}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('request',type=Path);p.add_argument('historical',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    ins={};data=None;registry=None
    for path,digest in zip((a.request,a.historical),DIGESTS):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('artifact digest mismatch')
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:raise ValueError('ZIP failure')
            def walk(o):
                if isinstance(o,dict):
                    if all(k in o for k in ('rva','bytes','instruction')):
                        r=int(o['rva'],16)
                        if r in ANCHORS:
                            v=(o['bytes'],o['instruction'].strip())
                            if r in ins and ins[r]!=v:raise ValueError('conflicting anchor '+hex(r))
                            ins[r]=v
                    for v in o.values():walk(v)
                elif isinstance(o,list):
                    for v in o:walk(v)
            for n in z.namelist():
                if not n.endswith('.json'):continue
                o=json.loads(z.read(n));walk(o)
                if n=='arrival_search_join_request_consumer.json':data=o
                if n=='arrival_search_manager_state_registry.json':registry=o
    if data['request_root']!='0x5258908' or data['root_aliases']!=['0x4ab21d0']:raise ValueError('root drift')
    for r,s in ANCHORS.items():
        if ins[r][1]!=s:raise ValueError('anchor drift '+hex(r))
    for i,(n,r) in STATES.items():
        state=registry['states'][i]
        if state['index']!=i or state['name']!='State::'+n or state['callbacks'][0]!=r:raise ValueError('state drift')
    refs=data['address_candidates']
    result={'schema':'acnh303-join-request-reset-replay-v1','artifact_digests':DIGESTS,'request_root':data['request_root'],'got_alias':data['root_aliases'][0],
      'range_hashes_from_ci':data['range_hashes'],'verified_slots_from_ci':data['verified_slots'],'anchor_checks':len(ANCHORS),
      'candidate_count':len(refs),'distinct_use_target_pairs':len({(r['use'],r['target']) for r in refs}),'nearby_offset_candidates':sum(bool(r['nearby_offsets']) for r in refs),
      'states':[{'id':i,'name':n,'slot1':r} for i,(n,r) in STATES.items()],
      'reset_paths':[{'state':0,'flag_store':'0x1b9e17c'},{'state':8,'flag_store':'0x1b9ee68','count_store':'0x1b9ee74','flag_loop_store':'0x1b9ee94','condition':'observed branch manager+0x78 != 6'},{'state':13,'flag_store':'0x1b9fbdc','count_store':'0x1b9fbe0','flag_loop_store':'0x1b9fc04'}],
      'runtime_verified':False,'production_eligible':False,'limits':'Static root binding and reset instructions only; no proof that a pending join is canceled or that a replacement race is reachable. Candidate counts are not confirmed consumers.'}
    a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
