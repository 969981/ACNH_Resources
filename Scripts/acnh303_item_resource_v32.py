#!/usr/bin/env python3
"""V3.2 native tool counter and outfit limit evidence."""
import argparse,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
from acnh303_tool_counter_codec import *
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode()
def crc(s):return zlib.crc32(s.encode())&0xffffffff
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v31.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.1"
    assert sha(src.read_bytes())==prev["database_sha256"]=="e724d304fe50e3f3a596f161a2db619db2cec211e93e8efe8c309a8f7753f221"
    sources={}
    for p,h in (("4b/01ae4b30.c","5dd50a03769db596ebbcfe29d55c957fccd43355"),("4c/01ae4c0c.c","065b20a9fc38ce689f9271fb678a1de198f44769"),("4e/01ae4e50.c","911609142e92f9b00140db9bc679034f149b19ac"),("4f/01ae4f34.c","3ae04a1d2503282ba08cdbecaf277a5d414b2904"),("50/01ae5024.c","d24c7a0cab8a21552db535b6542201cdc62d3005"),("52/01ae5210.c","f74034171c5ff7a513a39934d51e6270eec39055"),("4d/01ae4d10.c","fa4b62d18a9ab944a798596f6d5365f85d37a859"),("5d/01ad5d04.c","df0b1a184adb7996770a4040ea878d9af3c3539c")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    o,oc,orr,_=table(root,"ItemOutfitInfo");ip,ic,ir,_=table(root,"ItemParam")
    assert blob(o)=="ab90177cc3a8f7431ac5fe3af662759dfea0d6aa" and sha(ip)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert oc["68DB76C2"]==(40,2)
    outfits={}
    for j,r in enumerate(orr):
        label=s(r,oc,"87BF00E8");h=crc(label);assert h not in outfits
        outfits[h]=(h,j,u(r,oc,"54706054"),label,int.from_bytes(field(r,oc,"68DB76C2"),"little",signed=True),u(r,oc,"C89FB7AF"),sha(r))
    assert len(outfits)==162
    items={u(r,ic,"54706054"):r for r in ir}
    dest=out/"item_instance_v32.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE outfit_use_parameter(outfit_hash INTEGER PRIMARY KEY,row_index INTEGER,unique_id INTEGER,label TEXT,raw_use_parameter INTEGER,category_hash INTEGER,source_row_sha256 TEXT); CREATE TABLE tool_outfit_use_link(item_id INTEGER PRIMARY KEY REFERENCES tool_resource(item_id),outfit_hash INTEGER REFERENCES outfit_use_parameter(outfit_hash));")
        db.executemany("INSERT INTO outfit_use_parameter VALUES(?,?,?,?,?,?,?)",outfits.values())
        links=[]
        for iid, in db.execute("SELECT item_id FROM tool_resource"):
            h=u(items[iid],ic,"7724BF93");assert h in outfits,(iid,hex(h));links.append((iid,h))
        assert len(links)==37
        db.executemany("INSERT INTO tool_outfit_use_link VALUES(?,?)",links)
        rows=db.execute("SELECT t.item_id,t.kind,t.resource_name,o.label,o.raw_use_parameter FROM tool_resource t JOIN tool_outfit_use_link l USING(item_id) JOIN outfit_use_parameter o USING(outfit_hash) ORDER BY t.kind,t.item_id").fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    # Exhaust all halfword values; preserve upper six bits and independent lower halfword.
    vectors=0
    for half in range(65536):
        r=ItemRecord(2100,0x91,0x83,(half<<16)|0xaaaa)
        assert get_count(r,eligible=True)==half&1023
        for d in (0,1,2,10,999):
            z=add_count(r,d,eligible=True);expected=(half&0xfc00)|min((half&1023)+d,999)
            assert z.free_param==(expected<<16)|0xaaaa and z.encode()[:4]==r.encode()[:4];vectors+=1
        assert clear_count(r,eligible=True).free_param==((half&0xfc00)<<16)|0xaaaa
        z=set_count(r,1023,eligible=True);assert z.free_param==(((half&0xfc00)|1023)<<16)|0xaaaa
    try:get_count(r)
    except ValueError:pass
    else:raise AssertionError("eligibility not enforced")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    targets={x-BASE for x in (0x01AE4B30,0x01AE4C0C,0x01AE4E50,0x01AE4F34,0x01AE5024,0x01AE5210)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in targets:calls[va(t)].append(va(p))
    windows={k:[{"site":a,"context":win(int(a,16)-48,int(a,16)+112)} for a in v[:128]] for k,v in calls.items()}
    blocks={hex(a):win(a,b) for a,b in ((0x01AE4BE8,0x01AE4C0C),(0x01AE4CCC,0x01AE4D10),(0x01AE4F08,0x01AE4F34),(0x01AE4FF4,0x01AE5024))}
    print("COUNTER_BLOCKS",json.dumps(blocks));print("TOOL_OUTFIT_LINKS",json.dumps(rows,ensure_ascii=False))
    for k,v in windows.items():print("COUNTER_CALLS",k,json.dumps(v))
    dump(out/"tool_v32_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"counter_blocks":blocks,"direct_callers":dict(calls),"caller_windows":windows,"mask":USE_MASK,"add_cap":999,"break_path_verified":False,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.2","outfit_rows":len(outfits),"tool_outfit_links":len(rows),"raw_parameter_counts":dict(Counter(r[4] for r in rows)),"counter_add_vectors":vectors,"counter_clear_vectors":65536,"counter_set_vectors":65536,"counter_read_vectors":65536,"counter_bit_start":16,"counter_bit_width":10,"add_cap":999,"direct_call_counts":{k:len(v) for k,v in calls.items()},"database_sha256":sha(dest.read_bytes()),"tool_counter_static_verified":True,"break_path_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
