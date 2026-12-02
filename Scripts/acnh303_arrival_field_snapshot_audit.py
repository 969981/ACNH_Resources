#!/usr/bin/env python3
"""Replay Field selector and snapshot controls from a pinned static artifact."""
import hashlib, json, sys, zipfile
from pathlib import Path
DIGEST='5e9dcda69e56e61286574711554387391b9ce58efb1e0f5f6f6e98d3fc3fe587'
def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST: raise ValueError('digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None: raise ValueError('ZIP integrity')
        def rows(file,name):
            return {int(q['rva'],16):q for q in next(x['window'] for x in json.loads(z.read(file+'.json'))['focus'] if x['name']==name)}
        controls=[]
        def check(ix,a,op):
            q=ix[a]
            if q['instruction'].strip()!=op: raise ValueError(f'instruction drift {a:#x}: {q}')
            controls.append(q)
        f='arrival_terrain_field_lifecycle'
        for name,checks in [('field_publish_caller',[(0x12633a0,'add x0, x0, #0x28'),(0x12633a4,'bl #0x121daa0')]),('field_publish',[(0x121db1c,'cbz x9, #0x121db70'),(0x121dc04,'ldr x8, [x19, #0x10]'),(0x121dc08,'str x8, [x19, #0x1d0]'),(0x121dc2c,'ldr x8, [x8]'),(0x121dc30,'str x8, [x19, #0x1d0]'),(0x121ddfc,'bl #0x11aa334'),(0x121de04,'mov x0, xzr'),(0x121de08,'str x0, [x19, #0x1d0]')]),('field_clear',[(0x121de48,'tbnz w8, #0, #0x121e10c'),(0x121e0f4,'bl #0x1158c6c'),(0x121e10c,'str xzr, [x19, #0x1d0]')])]:
            ix=rows(f,name)
            for a,op in checks: check(ix,a,op)
        f='arrival_mainfield_receive_provenance'; ix=rows(f,'field_snapshot'); layers=[]
        for i in range(8):
            a=0x115903c+i*0x60; nxt=a+0x5c; reg='x19' if i==7 else 'x20'
            check(ix,a,f'cbz {reg}, #{nxt:#x}')
            check(ix,a+0x18,f'tbz w0, #0, #{nxt:#x}')
            check(ix,a+0x2c,f'cbz x0, #{nxt:#x}')
            check(ix,a+0x58,'bl #0x11e4b00')
            layers.append({'field_offset':0x60+8*i,'call':hex(a+0x58),'skip_target':hex(nxt),'next_instruction':ix[nxt]['instruction']})
        check(ix,0x115933c,'mov w0, #1');check(ix,0x1159348,'ret')
        ix=rows(f,'layer_snapshot')
        for a,op in [(0x11e4b00,'cbz x1, #0x11e4c80'),(0x11e4b20,'cbz x8, #0x11e4c68'),(0x11e4b50,'b.ne #0x11e4c68'),(0x11e4b78,'b.ne #0x11e4c68'),(0x11e4be4,'lsl x23, x8, #3'),(0x11e4c04,'bl #0x3f04470'),(0x11e4c28,'str w8, [x19, #0x28]'),(0x11e4c30,'str w8, [x19, #0x2c]'),(0x11e4c68,'mov w0, wzr'),(0x11e4c80,'mov w0, wzr'),(0x11e4d70,'mov w0, #1')]:check(ix,a,op)
        ix=rows('arrival_field_cache_terrain_provenance','cache_select_after_snapshot')
        for i in range(8):check(ix,0x1159378+i*0x20,f'str w0, [{"x19" if i==7 else "x20"}, #0x198]')
        # All 3^8 abstract combinations: skipped, failed, successful. The outer return is constant.
        from itertools import product
        counts={str(k):0 for k in range(9)}
        for case in product((0,1,2),repeat=8):counts[str(case.count(2))]+=1
        return {'schema':'acnh303-field-snapshot-offline-v1','artifact_sha256':DIGEST,'zip_entries':len(z.namelist()),'instruction_checks':len(controls),'controls':controls,'layers':layers,'model_cases':sum(counts.values()),'model_counts_by_successful_layers':counts,'outer_return':1,'outer_return_proves_all_layers':False,'runtime_verified':False,'production_eligible':False,'limits':'Pinned artifact replay, not native execution. Abstract combinations do not establish actual game reachability. Selector address, snapshot success and target map identity are separate.'}
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
