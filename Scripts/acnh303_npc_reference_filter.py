#!/usr/bin/env python3
"""META-107/109: native enum access leads and conditional NPC outfit crosswalk."""
import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import zlib
from pathlib import Path
from collections import Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from resource_upgrade_item_metadata import load
import acnh303_reference_controlflow as cf
BASE=0x100000
DOMAINS={
 "filter_21":(0x05326c20,0x05326c28,21),
 "kind_189":(0x05326ec0,0x05326ec8,189),
 "secondary_318":(0x05327190,0x05327198,318),
}
EXPECTED=["Boy_normal","Boy_active","Boy_pride","Boy_snobby","Girl_normal","Girl_active","Girl_pride","Girl_big_sis"]
TAGS=["TempCreate_"+x for x in ("BO","HA","KO","ZK","FU","GE","OT","AN")]

def sha(b):return hashlib.sha256(b).hexdigest()
def build(root,filter_db,out):
    root=root.resolve();filter_db=filter_db.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out) or filter_db.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    def native_string(slot):
        r=rel[slot-BASE];assert r["symbol"]==0 and r["type"] in ("RELR",1027)
        a=r["addend"]
        for start,b in mapped[1:]:
            if start<=a<start+len(b):
                p=a-start;k=b.find(b"\0",p,min(len(b),p+256))
                if k>=p:return b[p:k].decode("utf-8")
        raise ValueError("missing native string")
    names=[native_string(0x04a743a8+8*i) for i in range(8)]
    assert names==EXPECTED
    labelmap={zlib.crc32(n.encode())&0xffffffff:i for i,n in enumerate(names)}
    _,npcs,nb=load(rom,rom,"NmlNpcParam")
    _,items,ib=load(rom,rom,"ItemParam")
    assert len(npcs)==417 and len(items)==11178
    assert sha(ib)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert sha(nb)=="5a68a96c7962058ec8119536b53a713acd125747d2c6f2c057d8c788d5f3a797"
    original={int(r["hash_54706054"]):r["_row_sha256"] for r in items}
    listing=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c"],cwd=root,text=True)
    starts=sorted({int(x,16) for x in re.findall(r"/([0-9a-f]{8})\.c$",listing,re.M)})
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    # Reuse V3.3 bounded address tracker. Include count and pointer slots.
    # This is not a complete alias or relocation-backed writer analysis.
    cf.GLOBALS={a for count,ptr,_ in DOMAINS.values() for a in (count,ptr)}
    refs=cf.scan_globals(cs,mapped,starts)
    for r in refs:
        addr=int(r["global_va"],16)
        r["domain"]=next(k for k,(a,b,_) in DOMAINS.items() if addr in (a,b))
        r["slot_role"]="count" if addr==DOMAINS[r["domain"]][0] else "pointer"
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"npc_reference_filter.sqlite3"
    with sqlite3.connect(filter_db.as_uri()+"?mode=ro",uri=True) as src,sqlite3.connect(dest) as db:
        assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert dict(src.execute("SELECT item_id,source_row_sha256 FROM item_filter_profile"))==original
        tags=dict(src.execute("SELECT tag_bit,label FROM tag_domain"))
        assert [tags[i] for i in range(22,30)]==TAGS and tags[30]=="TempCreate_All"
        assert src.execute("SELECT count(*) FROM item_filter_profile").fetchone()[0]==11178
        src.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
          CREATE TABLE personality_tag_link(personality_index INTEGER PRIMARY KEY,personality_label TEXT NOT NULL,tag_bit INTEGER NOT NULL REFERENCES tag_domain(tag_bit),tag_label TEXT NOT NULL);
          CREATE TABLE npc_filter_context(source_index INTEGER PRIMARY KEY,npc_id INTEGER NOT NULL,res_name TEXT NOT NULL,personality_index INTEGER NOT NULL REFERENCES personality_tag_link(personality_index),source_row_sha256 TEXT NOT NULL);
          CREATE VIEW npc_item_tag_only AS
          SELECT n.source_index,n.npc_id,n.res_name,n.personality_index,i.item_id,
            (i.conditional_normal_mask >> n.personality_index)&1 AS normal_tag_pass,
            (i.conditional_relaxed_mask >> n.personality_index)&1 AS relaxed_tag_pass,
            NULL AS actual_preference,0 AS runtime_verified
          FROM npc_filter_context n CROSS JOIN item_filter_profile i;
        """)
        db.executemany("INSERT INTO personality_tag_link VALUES(?,?,?,?)",[(i,n,i+22,TAGS[i]) for i,n in enumerate(names)])
        rows=[(int(r["_row_index"]),int(r["hash_54706054"]),r["hash_48EF0398"],labelmap[int(r["hash_04F52F6A"])],r["_row_sha256"]) for r in npcs]
        db.executemany("INSERT INTO npc_filter_context VALUES(?,?,?,?,?)",rows)
        counts=Counter(r[3] for r in rows)
        assert [counts[i] for i in range(8)]==[63,58,57,37,64,54,58,26]
        groups=[]
        for i in range(8):
            n,a,b=db.execute("SELECT COUNT(*),SUM((conditional_normal_mask >> ?) & 1),SUM((conditional_relaxed_mask >> ?) & 1) FROM item_filter_profile",(i,i)).fetchone()
            groups.append(dict(personality_index=i,label=names[i],tag=TAGS[i],npc_count=counts[i],item_count=n,normal_count=a,relaxed_count=b))
        totals=db.execute("SELECT COUNT(*),SUM(normal_tag_pass),SUM(relaxed_tag_pass),COUNT(actual_preference) FROM npc_item_tag_only").fetchone()
        assert totals[0]==417*11178 and totals[3]==0
        assert totals[1]==sum(g["npc_count"]*g["normal_count"] for g in groups)
        assert totals[2]==sum(g["npc_count"]*g["relaxed_count"] for g in groups)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    report=dict(schema="acnh-npc-reference-filter-v1",personality_groups=groups,logical_pairs=totals[0],
                normal_tag_only_pairs=totals[1],relaxed_tag_only_pairs=totals[2],
                enum_domains={k:dict(count_va=hex(a),pointer_va=hex(b),consumer_bound=c) for k,(a,b,c) in DOMAINS.items()},
                enum_access_candidates=refs,enum_writer_verified=False,full_filter_verified=False,runtime_verified=False,
                source_sha256={"ELF":sha(elf),"NSO":sha(nso),"NmlNpcParam":sha(nb),"ItemParam":sha(ib),"filter_db":sha(filter_db.read_bytes())},
                database_sha256=sha(dest.read_bytes()))
    (out/"npc_reference_filter.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("NPC_REFERENCE_FILTER",json.dumps(report,ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","filter-db","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();build(a.root,a.filter_db,a.out)
