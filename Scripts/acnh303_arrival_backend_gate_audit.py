#!/usr/bin/env python3
"""Replay authenticated map copy and village identity selector evidence."""
import hashlib, json, sys, zipfile
from pathlib import Path
DIGEST = 'ee188aa989bbe7cedb981fb34e4cf790ef18370da8b13518f1ce589d5a320c26'
SPECS = (
    ('copy','arrival_mainfield_receive_provenance','copy_activate', {0x25f5048:'009940f9',0x25f5050:'082140f9',0x25f5058:'15d840a9',0x25f505c:'bf0200f1',0x25f5060:'c41a40fa',0x25f5064:'a0020054',0x25f5070:'081540f9',0x25f5084:'fb3c6494',0x25f50b8:'684e5139',0x25f50bc:'08010032',0x25f50c0:'684e1139'}),
    ('compare','arrival_identity_domain_separation','backend_compare',{0x2569308:'094d5139',0x2569314:'09010037',0x2569320:'081d40f9',0x256932c:'00c00191',0x2569338:'009940f9',0x2569344:'081d40f9',0x2569354:'14c10991',0x2569394:'892a40a9',0x2569398:'4901098b',0x25693a0:'2a020034',0x25693a8:'ea010034'}),
    ('external_compare','arrival_identity_domain_separation','raw_data_check',{0x1c966d0:'094d5139',0x1c966dc:'49010037',0x1c966f4:'00c00191',0x1c96708:'009940f9',0x1c96714:'081d40f9',0x1c96724:'17a12091',0x1c9672c:'16c10991',0x1c96758:'2801088b',0x1c96760:'69040034',0x1c96768:'29040034'}),
    ('player_copy','arrival_island_identity_lifecycle','identity_copy_to_player',{0x275f39c:'094d5139',0x275f3a8:'09010037',0x275f3c0:'00c00191',0x275f3cc:'009940f9',0x275f3d8:'081d40f9',0x275f3e8:'15212f91',0x275f3f0:'14c10991',0x275f47c:'882640a9',0x275f484:'aa2e40a9',0x275f498:'481900b9',0x275f49c:'490100f9',0x275f4a0:'4cb500a9'}),
    ('binding','arrival_mainfield_receive_provenance','replacement_constructor_binding',{0x25fda94:'882641a9',0x25fda98:'801e00f9',0x25fda9c:'08a400a9',0x25fdb08:'820a40f9',0x25fdb0c:'5909fd97',0x25fdb20:'149900f9'}),
)
def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST: raise ValueError('digest mismatch')
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None: raise ValueError('ZIP integrity')
        groups={}
        for label,file,focus,expected in SPECS:
            data=json.loads(z.read(file+'.json'))
            rows=next(x['window'] for x in data['focus'] if x['name']==focus)
            idx={int(r['rva'],16):r for r in rows}
            for a,h in expected.items():
                if idx[a]['bytes']!=h: raise ValueError(f'opcode drift {a:#x}')
            groups[label]=[idx[a] for a in expected]
        cases=[]
        for src,dst in ((False,False),(False,True),(True,False),(True,True)):
            cases.append({'source_nonnull':src,'destination_nonnull':dst,'copy_called':src and dst,'bit0_set_on_normal_return':True})
        return {'schema':'acnh303-arrival-backend-gate-offline-v1','artifact_sha256':DIGEST,'zip_entries':len(z.namelist()),'opcode_checks':sum(map(len,groups.values())),'controls':groups,'backend_selector':{'manager_offset':0x453,'mask':1,'clear_path_verified':False,'replacement_backend_offset':0x130,'identity_descriptor_offset':0xe7270,'raw_identity_offset':0x1e3828,'player_descriptor_offset':0x17bc8},'copy_model_cases':cases,'copy_success_implied_by_bit0':False,'runtime_verified':False,'production_eligible':False,'limits':'Fixed artifact replay; copy model assumes normal return and valid descriptor, not native execution. Copy is bypassed if either pointer is null. Bit0 selects the backend, not a unique publication epoch or loaded Field identity.'}
if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
