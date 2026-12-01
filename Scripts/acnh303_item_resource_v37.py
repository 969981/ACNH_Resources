#!/usr/bin/env python3
"""V3.7 native outfit domain and customization result counter reset."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
from acnh303_item_record_codec import ItemRecord
from acnh303_tool_counter_codec import clear_count
from acnh303_remake_codec import encode
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v36.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.6" and prev["dispatch_table_verified"]
    assert sha(src.read_bytes())==prev["database_sha256"]=="29a258beb467018e390488386b1911529db7531828c8482c6d3425c20be9e2a4"
    sources={}
    for p,h in (("0a/03590ac0.c","35e9ac4e181a9f602df7a50c948a21949b9419bc"),("06/035906b4.c","369b714b76dc11a2df573b653deec5f6c102a368"),("50/01ae5024.c","d24c7a0cab8a21552db535b6542201cdc62d3005"),("de/01afde50.c","801c7a140dac7cc579b7a433476446a542d8831a"),("78/01ad78cc.c","29a4fbb402a24c43ecc1dafcdad5ba6cd4da41af")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    def scan(lo,hi,target):
        return [a for a in range(lo,hi,4) if bl_target(struct.unpack_from("<I",code,a-BASE-start)[0],a-BASE)==target-BASE]
    def pointer(p):
        r=rel.get(p)
        if r and r.get("symbol")==0 and r.get("type") in (1027,"RELR"):return r["addend"]
        return int.from_bytes(raw(p,8),"little")
    tablebase=pointer(0x04BB4678-BASE);assert tablebase==0x04913098-BASE
    domain=[]
    for i in range(117):
        slot=tablebase+0x370+8*i;p=pointer(slot);s=raw(p,96).split(b"\0",1)[0].decode("ascii")
        assert s and all(32<=ord(c)<127 for c in s)
        domain.append((i,s,va(slot),va(p)))
    names={i:s for i,s,_,_ in domain};assert len(set(names.values()))==117
    mask=0x6010000000100001
    special=[i for i in range(38,101) if (mask>>(i-38))&1]
    assert special==[38,58,90,99,100]
    assert {i:names[i] for i in (8,9,10,11,14,20)}=={8:"Scoop",9:"Axe",10:"FishingRod",11:"Net",14:"Watering",20:"Slingshot"}
    edges=[]
    for lo,hi,t,role in ((0x035906B4,0x03590AC0,0x01AFD600,"conditional body parameter pointer"),(0x035906B4,0x03590AC0,0x01AFDCC4,"mode 0 setter"),(0x035906B4,0x03590AC0,0x01AFDD70,"mode 1 setter"),(0x035906B4,0x03590AC0,0x01AFDE50,"mode 2 setter"),(0x03590AC0,0x03591000,0x035906B4,"generate result record"),(0x03590AC0,0x03591000,0x01AE5024,"counter eligibility"),(0x03590AC0,0x03591000,0x01AE4E50,"clear counter"),(0x03590AC0,0x03591000,0x01AFDE50,"conditional pattern normalization")):
        sites=scan(lo,hi,t);assert sites,(hex(lo),hex(t))
        edges.extend((va(lo-BASE),va(t-BASE),va(a-BASE),role) for a in sites)
    assert ("0x03590AC0","0x01AE4E50","0x03590CCC","clear counter") in edges
    # Exhaust all high halfwords, plus representative independent low remake modes.
    reset_vectors=0
    for half in range(65536):
        for low in (0,0xffff,0xa5a5):
            r=ItemRecord(2100,0x91,0x83,(half<<16)|low)
            z=clear_count(r,eligible=True)
            assert z.free_param==r.free_param&0xfc00ffff
            assert z.encode()[:4]==r.encode()[:4]
            for mode,v,cap in ((0,3,0),(1,200,2),(2,50,1)):
                m=encode(low,mode,v,8,cap,eligible=True)
                x=ItemRecord(2100,0x91,0x83,(half<<16)|m)
                y=clear_count(x,eligible=True)
                assert y.free_param==(((half&0xfc00)<<16)|m)
                assert y.encode()[:4]==r.encode()[:4]
                reset_vectors+=1
    dest=out/"item_instance_v37.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE native_outfit_category(native_index INTEGER PRIMARY KEY,label TEXT UNIQUE,slot_va TEXT,target_va TEXT,special_counter_gate INTEGER NOT NULL); CREATE TABLE tool_remake_native_edge(function_va TEXT,target_va TEXT,call_va TEXT PRIMARY KEY,role TEXT); CREATE TABLE tool_remake_context_field(offset INTEGER PRIMARY KEY,width INTEGER,role TEXT);")
        db.executemany("INSERT INTO native_outfit_category VALUES(?,?,?,?,?)",[(i,s,a,b,int(i in special)) for i,s,a,b in domain])
        db.executemany("INSERT INTO tool_remake_native_edge VALUES(?,?,?,?)",edges)
        db.executemany("INSERT INTO tool_remake_context_field VALUES(?,?,?)",[(0x194c,8,"original record"),(0x1954,8,"alternate record under preview mode"),(0x195c,1,"bit0 body, bit1 pattern, bits4..6 result mode gates"),(0x1960,4,"body index"),(0x1964,4,"pattern mode"),(0x1968,4,"mode0/1 value"),(0x196c,2,"mode2 descriptor input")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    targets={a-BASE for a in (0x03590AC0,0x035906B4,0x01AE4E50)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    contexts={k:[{"site":a,"window":win(int(a,16)-32,int(a,16)+64)} for a in v[:128]] for k,v in calls.items()}
    print("REMAKE_EDGES",json.dumps(edges));print("REMAKE_CALLERS",json.dumps(contexts))
    dump(out/"tool_v37_native_evidence.json",{"code_sha256":sha(code),"decompile_sha256":sources,"native_outfit_domain":domain,"counter_special_gate_mask":hex(mask),"special_categories":[(i,names[i]) for i in special],"edges":edges,"callers":contexts,"reset_result_static":True,"inventory_commit_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.7","native_outfit_categories":len(domain),"special_counter_categories":len(special),"remake_call_edges":len(edges),"remake_reset_composition_vectors":reset_vectors,"reset_result_static_verified":True,"inventory_commit_verified":False,"database_sha256":sha(dest.read_bytes()),"runtime_verified":False,"studio_integrated":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
