#!/usr/bin/env python3
"""Read-only audit of request and registry publication boundaries."""
import hashlib, json, sys, zipfile
from pathlib import Path

DIGESTS = ('ee188aa989bbe7cedb981fb34e4cf790ef18370da8b13518f1ce589d5a320c26',
           '8a358229a83db3628c34dd15cb4862debaf7e598fb94f916e9f58e10c7f7f73a')
REQUEST = {0x1c4d4b8:'088043b9',0x1c4d4c0:'1fb10071',0x1c4d4c8:'291182d2',
    0x1c4d4cc:'2900a0f2',0x1c4d4d0:'0940c3f2',0x1c4d4dc:'80070054',
    0x1c4d4fc:'810200f9',0x1c4d500:'340000f9',0x1c4d508:'1ffd00a9',
    0x1c4d510:'68e22a39',0x1c4d514:'68e643b9',0x1c4d554:'68ae02b9',
    0x1c4d580:'48058052',0x1c4d588:'68e203b9',0x1c4d58c:'e8048052',
    0x1c4d598:'f2b68594',0x1c4d5a8:'01030054',0x1c4d5d8:'28fc00a9',
    0x1c4d5f0:'0b250129',0x1c4d600:'1f0100f9',0x1c4d604:'9f0200f9',
    0x1c4d614:'c0035fd6',0x1c4d620:'d8ffff17'}
REGISTRY = ((0x377e994,0x78,0x1d80,0x268,0x37727a0,0x38,'01b08352','81a20991','65cfff97','751e00f9'),
            (0x377ea24,0x80,0x428,0x270,0x3778390,0x40,'01858052','81c20991','3de6ff97','752200f9'),
            (0x377eab4,0x88,0x410,0x274,0x37812e0,0x48,'01828052','81d20991','ed090094','752600f9'))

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
        read=lambda z,n:json.loads(z.read(n+'.json'))
        owner=read(a,'arrival_result_owner_guard')
        rows=next(x['window'] for x in owner['focus'] if x['name']=='third_request')
        req=check(rows,REQUEST)
        names={x['index']:x['name'] for x in read(a,'arrival_online_state_names')['online_names']}
        mask=0x1089|(1<<16)|(0x1a00<<32)
        ids=[i for i in range(45) if mask>>i&1]
        if ids!=[0,3,7,12,16,41,43,44]: raise ValueError('mask drift')
        reg=read(b,'arrival_join_registry_publication')
        table=next(x for x in reg['tables'] if x['address_point']=='0x4a60680')
        slots={int(x['offset'],16):x['target'] for x in table['neighbors']}
        pubs=[]
        for entry,off,size,src,ctor,dst,h1,h2,h3,h4 in REGISTRY:
            if slots[off]!=hex(entry): raise ValueError('registry slot drift')
            controls=check(reg['publication_windows'][hex(entry)],{entry+0x50:h1,entry+0x70:h2,entry+0x78:h3,entry+0x7c:h4,entry+0x8c:'c0035fd6'})
            pubs.append({'entry':hex(entry),'slot':off,'allocation_size':size,'argument_offset':src,'constructor':hex(ctor),'owner_member':dst,'controls':controls})
        ident=read(a,'arrival_identity_domain_separation')
        field=read(a,'arrival_mainfield_receive_provenance')
        return {'schema':'acnh303-arrival-identity-boundary-v1','artifact_digests':DIGESTS,
            'zip_entries':[len(a.namelist()),len(b.namelist())],'opcode_checks':len(req)+sum(len(p['controls']) for p in pubs),
            'request_controls':req,'request_mask':hex(mask),'admitted_states':[{'id':i,'name':names[i]} for i in ids],
            'target_state':{'id':42,'name':names[42]},'transition_state':{'id':39,'name':names[39]},
            'registry_address_point':'0x4a60680','registry_publications':pubs,
            'identity_domains':ident['identity_domains'],'session_record':ident['session_record'],
            'map_buffer_binding':field['constructor_binding'],
            'runtime_verified':False,'production_eligible':False,'map_identity_binding_proven':False,
            'limits':'Fixed artifact replay; registry allocation and publication do not prove active map identity. No native generation counter or runtime arrival verification.'}

if __name__=='__main__':
    if len(sys.argv)!=3: raise SystemExit('usage: script ARRIVAL_ZIP REGISTRY_ZIP')
    print(json.dumps(audit([Path(x) for x in sys.argv[1:]]),indent=2))
