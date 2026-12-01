#!/usr/bin/env python3
"""Replay V3.7 opcode anchors against the V3.6 native evidence artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

CHECKS = dict(item.split(':') for item in '''1b83650:1f01096b 1b83654:21080054 1b83688:082540f9 1b8368c:00013fd6 1b83728:082540f9 1b8372c:00013fd6 1b8374c:9fc200b9 1b83a5c:79ce9897 1b83a74:082140f9 1b83b70:282d0039 1b83e4c:1f01096b 1b83e50:01080054 1b83e84:081940f9 1b83e88:00013fd6 1b83f20:081940f9 1b83f24:00013fd6 1b83f4c:9f060039 1b8406c:78430094 1b840d8:0825db1a 1b841a4:00013fd6 1b841c0:36cb9897 1b84384:1f01096b 1b84388:a0f4ff54 1b84394:1f01096a 1b84398:20f4ff54 1b843bc:080940f9 1b843c0:00013fd6 1b843e4:00013fd6 1b843e8:1f040071 1b843f8:20f1ff35 1b84434:99ca9897 1b84440:38250039 1b84444:28210039 1b84464:e8820639 1b84470:88020039 1b84478:880a0039 1b84480:88060039 1b844a0:28210039 1b844b8:00013fd6 1b844f8:00013fd6 1b83b5c:282d4039 1b83b60:08050011 1b83b64:0a1d0012 1b83b68:1f191f72 1b83b6c:48159f1a'''.split())


def verify(data):
    if data['schema'] != 'acnh303-map-reset-provenance-v1':
        raise ValueError('unexpected source schema')
    rows = {}
    for name, start, count in [('streaming_callback_a', 0x1b833f0, 532), ('streaming_callback_b', 0x1b83c40, 609)]:
        matches = [w for w in data['focus'] if w['name'] == name]
        if len(matches) != 1 or len(matches[0]['window']) != count:
            raise ValueError('window cardinality drift: ' + name)
        for offset, row in enumerate(matches[0]['window']):
            address = int(row['rva'], 16)
            if address != start + offset * 4 or address in rows:
                raise ValueError('window coverage drift: ' + hex(address))
            rows[address] = row
    evidence = []
    for key, expected in CHECKS.items():
        row = rows[int(key, 16)]
        if row['bytes'] != expected:
            raise ValueError('opcode drift: ' + key)
        evidence.append(row)
    return {'schema': 'acnh303-streaming-dispatch-replay-v1', 'checks': len(evidence),
            'instructions': len(rows), 'anchors': evidence, 'runtime_verified': False,
            'production_eligible': False, 'limits': 'Replays archived ELF windows; does not independently extract ELF or validate network runtime.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('--expected-sha256')
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    digest = hashlib.sha256(args.input.read_bytes()).hexdigest()
    if args.expected_sha256 and digest != args.expected_sha256.lower():
        raise ValueError('input SHA256 mismatch')
    if zipfile.is_zipfile(args.input):
        with zipfile.ZipFile(args.input) as z:
            names = [n for n in z.namelist() if Path(n).name == 'arrival_map_reset_provenance.json']
            if len(names) != 1:
                raise ValueError('expected exactly one provenance file')
            data = json.loads(z.read(names[0]))
    else:
        data = json.loads(args.input.read_text(encoding='utf-8'))
    report = verify(data)
    report['input_sha256'] = digest
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'anchors'}))


if __name__ == '__main__':
    main()
