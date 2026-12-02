#!/usr/bin/env python3
"""Offline replay of archived native evidence and synthetic index-lifetime cases."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

DIGEST = 'ba55f8c64905f10e63d69262505a7abfd7bf9f72e2835b48ea70315cb32a686b'
RANGES = {'join_slot1': (0x1b9f1c0, 0x1b9f4cc),
          'join_slot2': (0x1b9f4cc, 0x1b9f6a0),
          'connect_update': (0x1c4493c, 0x1c44abc)}
ANCHORS = {
    0x1cbe618: 'ldr w9, [x8, #0x20]',
    0x1cbe638: 'mov w9, #0x1040',
    0x1cbe644: 'ldrb w9, [x8, x9]',
    0x1cbe9c0: 'ldr w9, [x8, #0x20]',
    0x1cbe9e0: 'mov w9, #0x1040',
    0x1cbe9ec: 'ldrb w9, [x8, x9]',
    0x1b894d0: 'str wzr, [x11, #0x20]',
    0x1b894f4: 'strb wzr, [x15, x14]',
    0x1b99ce0: 'str w27, [x8, #0x1038]',
    0x1b99ce8: 'strb w8, [x28]',
    0x1b99cf4: 'str w8, [x9, #0x20]',
}

def eligible_index(index, count, capacity, flag):
    # Model only the observed reader bounds and bit test, not the full decoder.
    return 0 <= index < count and index < capacity and bool(flag & 1)

def compare_candidate(index, count, capacity, flag, selected, observed, generation, current, ordinary=True):
    # Proposed conservative comparison eligibility, NOT a game or arrival oracle.
    return (eligible_index(index, count, capacity, flag) and ordinary
            and generation is not None and generation == current
            and selected is not None and selected == observed)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if hashlib.sha256(a.artifact.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('archived artifact digest mismatch')
    instructions = {}
    with zipfile.ZipFile(a.artifact) as z:
        if z.testzip() is not None:
            raise ValueError('invalid ZIP')
        def walk(obj):
            if isinstance(obj, dict):
                if all(k in obj for k in ('rva', 'bytes', 'instruction')):
                    r = int(obj['rva'], 16)
                    if r in ANCHORS or any(lo <= r < hi for lo, hi in RANGES.values()):
                        val = (obj['bytes'], obj['instruction'].strip())
                        if r in instructions and instructions[r] != val:
                            raise ValueError('conflicting instruction at ' + hex(r))
                        instructions[r] = val
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v)
        for name in z.namelist():
            if name.endswith('.json'):
                walk(json.loads(z.read(name)))
        states = json.loads(z.read('arrival_search_manager_state_registry.json'))['states']
        join = states[10]
        assert join['index'] == 10 and join['name'] == 'State::cJoinSession'
        assert join['callbacks'] == ['0x1b9f1c0', '0x1b9f4cc', None]
    for r, expected in ANCHORS.items():
        assert instructions[r][1] == expected, hex(r)
    coverage = {name: {'present_words': sum(r in instructions for r in range(lo, hi, 4)),
                       'range_words': (hi-lo)//4,
                       'missing_rvas': [hex(r) for r in range(lo, hi, 4) if r not in instructions]}
                for name, (lo, hi) in RANGES.items()}
    # A/B are opaque synthetic labels, not actual game identifiers.
    cases = [
        ('stable', (0,1,1,1,'A','A',1,1,True), True, True),
        ('reused_index_other_record', (0,1,1,1,'A','B',1,2,True), True, False),
        ('same_identity_new_generation', (0,1,1,1,'A','A',1,2,True), True, False),
        ('invalid_after_reset', (0,0,1,0,'A',None,1,1,True), False, False),
        ('negative_index', (-1,1,1,1,'A','A',1,1,True), False, False),
        ('capacity_exceeded', (1,2,1,1,'A','A',1,1,True), False, False),
        ('friend_only', (0,1,1,2,'A','A',1,1,True), False, False),
        ('generation_unknown', (0,1,1,1,'A','A',None,None,True), True, False),
        ('identity_unknown', (0,1,1,1,None,None,1,1,True), True, False),
        ('alternate_format', (0,1,1,1,'A','A',1,1,False), True, False),
    ]
    results = []
    for name, args, expected_index, expected_strict in cases:
        index_ok = eligible_index(*args[:4])
        comparison_ok = compare_candidate(*args)
        assert (index_ok, comparison_ok) == (expected_index, expected_strict), name
        results.append({'name': name, 'index_gate': index_ok, 'comparison_eligible': comparison_ok})
    data = {'schema': 'acnh303-join-generation-replay-v1', 'artifact_sha256': DIGEST,
            'anchors': len(ANCHORS), 'state_registry_check': join, 'coverage': coverage,
            'synthetic_cases': results, 'runtime_verified': False, 'production_eligible': False,
            'limits': 'Archived windows only. Model assumes replacement between selection and consumption is possible; native reachability, generation source and actual consumer remain unproved. No arrival success inference.'}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, indent=2)+'\n')
    print(json.dumps({'anchors': len(ANCHORS), 'cases': len(results), 'coverage': {k: [v['present_words'], v['range_words']] for k,v in coverage.items()}}))

if __name__ == '__main__':
    main()
