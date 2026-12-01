#!/usr/bin/env python3
"""V3.4 tool break predicate and equipped/inventory mutation evidence."""
import argparse,hashlib,json,sqlite3,struct
from collections import defaultdict
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def should_break(limit,count,force=False,preconditions=True):
    if not 0<=limit<=0xffffffff or not 0<=count<=1023:raise ValueError("unsigned limit and ten-bit count required")
    return bool(preconditions and limit and (force or count>=limit))
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v33.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.3"
    assert sha(src.read_bytes())==prev["database_sha256"]=="13e046b6dd8229e9beb9698c5c53dead177da3b2882789d6fd51a190ed42487a"
    sources={}
    for p,h in (("66/023266fc.c","f2789f5099ddd0305e4b7a2933df67c81b8e43d1"),("67/025567f4.c","886d475ee0395dfdba7bc0b0d77ebd4bc620e8b4"),("61/02326130.c","5ed54240d3e905416401aa319910f5854b4ab9d7"),("5b/02675b70.c","fcc1259cdd918487a88de900af9e967f88c17d83"),("66/028166e0.c","702a87d1ccd73c054345e4a53a95a095f0bbf68f"),("47/02674700.c","e8b6795650443e39aca0ec60854ef3826ba38ca2"),("a2/027fa2dc.c","1a6105d70ef8756ae884f28b1665a49f23bf5601"),("3d/02673de0.c","268bd3193d326b241112ca681ee5a214c2f30859")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    def check(a,t):
        v=win(a,a+4);assert v and v[0]["instruction"]==t,(hex(a),v)
    check(0x02326960,"cmp w0, w20");check(0x02326964,"cset w0, hs")
    for a,t in ((0x02326910,0x02557120),(0x0232693C,0x02753180),(0x0232695C,0x025567F4),(0x025568F4,0x01AE4B30),(0x024A3AE8,0x023266FC),(0x024B8CA4,0x023266FC)):
        p=a-BASE;assert bl_target(struct.unpack_from("<I",code,p-start)[0],p)==t-BASE,(hex(a),hex(t))
    inventory_sites=[a for a in range(0x02674700,0x02674A80,4) if bl_target(struct.unpack_from('<I',code,a-BASE-start)[0],a-BASE)==0x027FA2DC-BASE]
    assert inventory_sites, 'inventory writer direct BL not found in enclosing function'
    print('INVENTORY_MUTATION_CALLS',json.dumps([va(a-BASE) for a in inventory_sites]))
    # No claim that this predicate alone triggers animation/removal.
    dest=out/"item_instance_v34.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE tool_break_predicate(item_id INTEGER REFERENCES tool_resource(item_id),use_count INTEGER,force_demo INTEGER,preconditions_pass INTEGER,break_requested INTEGER,PRIMARY KEY(item_id,use_count,force_demo,preconditions_pass)); CREATE TABLE tool_mutation_edge(source_va TEXT,target_va TEXT,role TEXT,PRIMARY KEY(source_va,target_va));")
        tools=db.execute("SELECT t.item_id,o.raw_use_parameter FROM tool_resource t JOIN tool_outfit_use_link l USING(item_id) JOIN outfit_use_parameter o USING(outfit_hash)").fetchall()
        assert len(tools)==37 and all(v>0 for _,v in tools)
        rows=[]
        for iid,limit in tools:
            for c in range(1024):
                for force in (0,1):
                    for gate in (0,1):
                        v=should_break(limit,c,force,gate)
                        assert v==bool(gate and (force or c>=limit))
                        rows.append((iid,c,force,gate,int(v)))
        db.executemany("INSERT INTO tool_break_predicate VALUES(?,?,?,?,?)",rows)
        edges=[("0x023266FC","0x02557120","effective limit"),("0x023266FC","0x025567F4","use count"),("0x025567F4","0x01AE4B30","masked getter"),("0x02326130","0x028166E0","equipped record update or clear"),("0x02326130","0x02675B70","empty record branch with slot and player gates"),("0x02675B70","0x02674700","write empty sentinel in mode 1"),("0x02674700","0x027FA2DC","inventory slot mutation"),("0x02674700","0x02673DE0","mode 1 post-update")]
        db.executemany("INSERT INTO tool_mutation_edge VALUES(?,?,?)",edges)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    for c in range(1024):
        assert not should_break(0,c,True,True)
    targets={x-BASE for x in (0x023266FC,0x02326130,0x02675B70,0x02674700,0x027FA2DC,0x028166E0)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    # Output all break predicate call sites with larger following windows; other
    # mutation callers are indexed, not all expanded into logs.
    windows={a:win(int(a,16)-32,int(a,16)+256) for a in calls["0x023266FC"]}
    print("BREAK_CALLS",json.dumps(windows))
    print("MUTATION_CALL_SITES",json.dumps({k:v[:150] for k,v in calls.items()}))
    dump(out/"tool_v34_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"direct_callers":dict(calls),"break_caller_windows":windows,"mutation_edges":edges,"predicate_verified":True,"break_to_removal_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.4","break_predicate_rows":len(rows),"zero_limit_vectors":1024,"mutation_edges":len(edges),"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"break_predicate_static_verified":True,"break_to_removal_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
