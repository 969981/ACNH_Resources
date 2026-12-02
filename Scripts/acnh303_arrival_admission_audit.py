#!/usr/bin/env python3
"""Offline admission audit of the authenticated native XREF artifact."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

DIGEST = 'c20d3a3694465118781adefb55c5ad901c5291bc54831b213946e4a4e4ef9602'
SPECS = (
    ('join', 'arrival_join_completion', 'join_update', 0x1c453f4,
     ((0,12),(1,14)), 0x1c58ff4, 0x1c597c4,
     (0x1c45444,0x1c45448,0x1c45464,0x1c4547c,0x1c454b4,0x1c454bc,0x1c454c0),
     ('00013fd6','e0000035','1f040071','68da03b9','20001fd6','7fe601f9','7fda03b9')),
    ('rollback', 'arrival_rollback_visitor_tables', None, 0x1c49350,
     ((0,13),(1,11)), 0x1c5d6a0, 0x1c5d7e8,
     (0x1c493bc,0x1c493c0,0x1c49474,0x1c4948c,0x1c494bc,0x1c494c8,0x1c494cc),
     ('00013fd6','a0050035','1f040071','68da03b9','00013fd6','7fe601f9','7fda03b9')),
    ('leave', 'arrival_visitor_leave_tables', None, 0x1c4752c,
     ((0,12),), 0x1c61c38, 0x1c61dd8,
     (0x1c4757c,0x1c47580,0x1c4759c,0x1c475b4,0x1c475ec,0x1c475f4,0x1c475f8),
     ('00013fd6','e0000035','1f040071','68da03b9','20001fd6','7fe601f9','7fda03b9')),
)

def require(ok, label):
    if not ok:
        raise ValueError(label)

def audit(path):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST, 'artifact digest mismatch')
    results = []
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, 'ZIP integrity failure')
        for flow, filename, name, entry, expected, start, poll, sites, opcodes in SPECS:
            data = json.loads(z.read(filename + '.json'))
            rows = next(x['window'] for x in data['focus'] if int(x['rva'],16) == entry)
            indexed = {int(x['rva'],16):x for x in rows}
            for site, opcode in zip(sites, opcodes):
                require(indexed[site]['bytes'] == opcode, f'{flow} opcode {site:#x}')
            matches = []
            for ti, table in enumerate(data['tables']):
                for rec in table['records']:
                    if 'first' in rec:
                        a,b,step = rec['first']['target_rva'],rec['second']['target_rva'],rec['index']
                    else:
                        a,b,step = rec['start_rva'],rec['poll_rva'],rec['step']
                    if (a,b) == (hex(start),hex(poll)):
                        matches.append((ti,step))
            require(tuple(matches) == expected, flow + ' table membership drift')
            results.append({'flow':flow,'update':hex(entry),'step_pairs':matches,
                'start':hex(start),'poll':hex(poll),'controls':[indexed[a] for a in sites]})
    return {'schema':'acnh303-cache-admission-offline-v1','artifact_sha256':DIGEST,
        'flows':results,'opcode_checks':sum(len(x['controls']) for x in results),
        'step_pairs':sum(len(x['step_pairs']) for x in results),
        'local_step_progression_proven':True,'global_serialization_proven':False,
        'runtime_verified':False,'production_eligible':False,
        'limits':'Fixed artifact replay only. Poll 0 stalls and 1 advances within observed update path; this does not prove cross-state admission, thread exclusivity or unique request generation.'}

if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
