#!/usr/bin/env python3
"""V3.8 exact outfit category join, effective limit and remake result provenance."""
import argparse,hashlib,json,sqlite3,struct,zlib
from collections import Counter,defaultdict
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode("utf8")
def crc(s):return zlib.crc32(s.encode())&0xffffffff
def effective_limit(raw,index):
    return 1 if raw==0 and index<21 and ((0x104f00>>index)&1) else raw
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v37.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.7"
    assert sha(src.read_bytes())==prev["database_sha256"]=="c27d2e515971571287c1c67f4a3dfd92c6aa22bfca647f09452f68f96c6741e5"
    o,oc,orr,_=table(root,"ItemOutfitInfo");ip,ic,ir,_=table(root,"ItemParam")
    assert blob(o)=="ab90177cc3a8f7431ac5fe3af662759dfea0d6aa"
    assert sha(ip)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert oc["90466AFD"]==(4,4) and oc["68DB76C2"]==(40,2) and oc["C89FB7AF"]==(143,5)
    assert all(field(r,oc,"C89FB7AF")[2:]==b"\0\0\0" for r in orr)
    dest=out/"item_instance_v38.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        domain={crc(name):(i,name,special) for i,name,special in db.execute("SELECT native_index,label,special_counter_gate FROM native_outfit_category")}
        assert len(domain)==117 and domain[crc("PrTe")][0]==90 and domain[crc("HaLa")][0]==89
        links=[];outfits={}
        for j,r in enumerate(orr):
            h=u(r,oc,"90466AFD");i,n,special=domain[h];label=s(r,oc,"87BF00E8");oh=crc(label)
            limit=int.from_bytes(field(r,oc,"68DB76C2"),"little",signed=True)
            effective=effective_limit(limit,i);elig=int(bool(special or effective!=0))
            links.append((oh,h,i,int.from_bytes(field(r,oc,"C89FB7AF")[:2],"little"),limit,effective,elig,sha(r)));outfits[oh]=(i,elig,effective)
        assert len(links)==162 and len({r[2] for r in links})==116 and sum(r[4]!=0 for r in links)==23
        assert sum(r[6] for r in links)==28
        assert {r[2] for r in links if r[4]==0 and r[6]}=={38,58,90,99,100}
        db.executescript("CREATE TABLE outfit_native_category_link(outfit_hash INTEGER PRIMARY KEY REFERENCES outfit_use_parameter(outfit_hash),native_category_hash INTEGER,native_index INTEGER REFERENCES native_outfit_category(native_index),outfit_slot_mask INTEGER,raw_limit INTEGER,effective_limit INTEGER,static_counter_eligible INTEGER,source_row_sha256 TEXT); CREATE TABLE item_outfit_native_link(item_id INTEGER PRIMARY KEY,outfit_hash_raw INTEGER,outfit_hash_resolved INTEGER REFERENCES outfit_native_category_link(outfit_hash),native_index INTEGER REFERENCES native_outfit_category(native_index),static_counter_eligible INTEGER,effective_limit INTEGER,source_row_sha256 TEXT);")
        db.executemany("INSERT INTO outfit_native_category_link VALUES(?,?,?,?,?,?,?,?)",links)
        itemlinks=[]
        for r in ir:
            iid=u(r,ic,"54706054");h=u(r,ic,"7724BF93");v=outfits.get(h)
            itemlinks.append((iid,h,h if v else None,v[0] if v else None,v[1] if v else None,v[2] if v else None,sha(r)))
        assert len(itemlinks)==11178 and len({r[0] for r in itemlinks})==11178
        db.executemany("INSERT INTO item_outfit_native_link VALUES(?,?,?,?,?,?,?)",itemlinks)
        tools=db.execute("SELECT t.item_id,t.kind,l.native_index,l.effective_limit,l.static_counter_eligible FROM tool_resource t JOIN item_outfit_native_link l USING(item_id)").fetchall()
        expected={"Shovel":8,"Axe":9,"FishingRod":10,"Net":11,"Watering":14,"Slingshot":20}
        assert len(tools)==37 and all(i==expected[k] and lim>0 and eligible for _,k,i,lim,eligible in tools)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
        unused=db.execute("SELECT native_index,label FROM native_outfit_category WHERE native_index NOT IN (SELECT native_index FROM outfit_native_category_link)").fetchall()
        eligible_items=db.execute("SELECT native_index,COUNT(*) FROM item_outfit_native_link WHERE static_counter_eligible=1 GROUP BY native_index").fetchall()
    print("OUTFIT_JOIN",json.dumps({"unused":unused,"eligible_item_counts":eligible_items,"unresolved_hashes":dict(Counter(hex(r[1]) for r in itemlinks if r[2] is None))}))
    # Original limit reader is signed short, fallback mask applies only to zero.
    vectors=0
    for i in range(117):
        for v in (-32768,-1,0,1,10,999,32767):
            assert effective_limit(v,i)==(1 if v==0 and i in (8,9,10,11,14,20) else v);vectors+=1
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    for a,t in ((0x02BD4DE0,0x01AE5024),(0x02BD4DEC,0x01AE4E50),(0x03590CC0,0x01AE5024),(0x03590CCC,0x01AE4E50),(0x0358DEB8,0x03590AC0),(0x0358E734,0x03590AC0)):
        p=a-BASE;assert bl_target(struct.unpack_from("<I",code,p-start)[0],p)==t-BASE
    # Bounded code windows and relocations are leads, not proven ownership of virtual dispatch.
    windows={"second_reset":win(0x02BD4A00,0x02BD51A0),"result_writer":win(0x03590E30,0x03591010),"result_caller_a":win(0x0358DE80,0x0358DF00),"result_caller_b":win(0x0358E6F0,0x0358E780)}
    refs=[]
    targets={0x03590AC0-BASE,0x035906B4-BASE}
    for p,r in rel.items():
        if r.get("symbol")==0 and r.get("type") in (1027,"RELR") and r.get("addend") in targets:
            refs.append({"slot":va(p),"target":va(r["addend"]),"type":r["type"]})
    # Candidate materialization of original 90466AFD via adjacent MOVZ/MOVK pairs.
    hash_refs=[]
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7f800000!=0x52800000:continue
        sh=((w>>21)&3)*16;imm=(w>>5)&65535
        if sh not in (0,16) or imm!=((0x90466afd>>sh)&65535):continue
        rd=w&31
        for k in range(1,5):
            if j+k>=len(code)//4:break
            z=struct.unpack_from("<I",code,(j+k)*4)[0]
            if z&0x7f800000==0x72800000 and z&31==rd and ((z>>21)&3)*16==16-sh and ((z>>5)&65535)==((0x90466afd>>(16-sh))&65535):
                p=start+j*4;hash_refs.append({"site":va(p),"second":va(p+k*4),"context":win(p+BASE-16,p+BASE+64)});break
    print("REMAKE_SECOND_RESET",json.dumps(windows["second_reset"]))
    print("REMAKE_RESULT_RELOCS",json.dumps(refs))
    print("OUTFIT_CATEGORY_HASH_REFS",json.dumps(hash_refs[:80]))
    dump(out/"tool_v38_native_evidence.json",{"code_sha256":sha(code),"windows":windows,"relocation_candidates":refs,"category_hash_candidates":hash_refs,"unused_native_categories":unused,"runtime_verified":False,"inventory_commit_verified":False})
    report={"schema":"acnh-item-resource-v3.8","outfit_links":len(links),"native_categories_used":116,"item_link_rows":len(itemlinks),"item_outfit_resolved":sum(r[2] is not None for r in itemlinks),"static_counter_eligible_items":sum(r[4]==1 for r in itemlinks),"static_counter_eligible_outfits":sum(r[6] for r in links),"effective_limit_vectors":vectors,"category_hash_candidates":len(hash_refs),"result_relocation_candidates":len(refs),"database_sha256":sha(dest.read_bytes()),"inventory_commit_verified":False,"runtime_verified":False,"studio_integrated":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
