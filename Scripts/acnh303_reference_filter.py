#!/usr/bin/env python3
"""META-102: native reference filter core, compact conditional profiles, original provenance."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from acnh303_r100_nso_decode import decode
from resource_upgrade_item_metadata import load
from acnh303_aitag_metadata import RANKS,rank
BASE=0x100000
SLOTS={0x04a77090:0x0220cbb8,0x04a77068:0x0220c970,0x04a77018:0x0220c75c,
       0x04a77040:0x0220c808,0x049ff448:0x01a46128}
PERSONALITY_TAGS=tuple(range(22,30))
def decide(catalog_valid,masks,tag,personality,flag3,flag4):
    """021E0360 conditional static model. masks require a resolved native tag record.
    Unknown catalog/masks do not imply false. Invalid personality leaves tag30 in local_34.
    """
    if catalog_valid is False:return False
    if catalog_valid is None or masks is None:return None
    if len(masks)!=4:raise ValueError("four rank masks required")
    if flag3&1 and rank(masks,tag)==4:return False
    if rank(masks,30)!=4:return True
    if flag4&1 and all(rank(masks,t)==4 for t in PERSONALITY_TAGS):return True
    return rank(masks,22+personality if 0<=personality<=7 else 30)!=4

def secondary(kind,subtype):
    """0220C808 inverts 01AD9CB4. Inputs native enums, not BCSV IDs."""
    if kind is None or subtype is None:return None
    return not (subtype==0x10a and kind in (9,10))

def category_mask(kind_enum,mask):
    if kind_enum is None:return None
    return 0<=kind_enum<21 and bool(mask&(1<<kind_enum))

def test():
    assert decide(False,None,0,0,0,0) is False
    assert decide(None,[0]*4,0,0,0,0) is None
    assert decide(True,[0]*4,0,0,0,0) is False
    assert decide(True,[0]*4,0,0,0,1) is True
    assert decide(True,[0]*4,0,0,1,1) is False
    for t in range(51):
        for p in range(8):
            for f3 in range(2):
                for f4 in range(2):
                    m=[1<<t,1<<(22+p),0,0]
                    assert decide(True,m,t,p,f3,f4) is True
    assert decide(True,[1<<30,0,0,0],0,99,0,0) is True
    assert decide(True,[1<<22,0,0,0],0,99,0,0) is False
    assert secondary(9,0x10a) is False
    assert secondary(10,0x10a) is False
    assert secondary(11,0x10a) is True
    assert secondary(9,0x109) is True
    assert secondary(None,0x10a) is None
    assert category_mask(20,1<<20) is True and category_mask(21,1<<21) is False

def build(root,out):
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    for slot,target in SLOTS.items():
        r=rel[slot-BASE];assert r["symbol"]==0 and r["type"] in ("RELR",1027) and r["addend"]+BASE==target
    anchors={
      "cb/0220cbb8.c":("DAT_05326c28","uVar4 < 0x15","FUN_021e0360(param_2,puVar6[1]"),
      "c9/0220c970.c":("DAT_05326c28","uVar4 < 0x15","FUN_021e0360(param_2,puVar6[1]"),
      "c7/0220c75c.c":("FUN_021e0360(param_2","lVar1 + 0x10","lVar1 + 0x11"),
      "c8/0220c808.c":("FUN_01ad9cb4","(uVar2 ^ 0xffffffff) & 1"),
      "61/01a46128.c":("DAT_05326ec8","return uVar4 == local_34"),
      "03/021e0360.c":("param_2 + 4","param_2 + 0x28","local_34 = 0x1e","iVar3 != 4","param_3 & 1","param_4 & 1","0x1700000016","0x1d0000001c"),
      "9c/01ad9cb4.c":("DAT_05327198","uVar5 != 0x10a","uVar5 == 9","uVar5 == 10"),
      "0e/007b0ea4.c":("uVar2 < 0x33","puVar3 + 0x15","return 4;")
    }
    croot=root/"derived/3.0.3/ghidra12.2/c";hashes={}
    for name,terms in anchors.items():
        data=(croot/name).read_bytes();assert all(s.encode() in data for s in terms),name
        hashes[name]=hashlib.sha256(data).hexdigest()
    meta,items,blob=load(rom,rom,"ItemParam")
    assert len(items)==11178
    layout={f["crc32"]:(f["offset"],f["width_hint"]) for f in meta["columns"]}
    for _,h,off in RANKS:assert layout[h]==(off,7)
    _,tags,tb=load(rom,rom,"AITag")
    by_name={r["hash_87BF00E8"]:r for r in tags};assert len(by_name)==51
    domain=[]
    for t in range(51):
        r=rel[0x4a35ae0+t*8-BASE];assert r["symbol"]==0 and r["type"] in ("RELR",1027)
        a=r["addend"];label=None
        for start,buf in mapped[1:]:
            if start<=a<start+len(buf):
                p=a-start;k=buf.find(b"\0",p,min(len(buf),p+128))
                if k>=p:label=buf[p:k].decode("utf-8")
                break
        assert label in by_name
        domain.append((t,label,int(by_name[label]["hash_54706054"])))
    assert len({x[1] for x in domain})==51
    out.mkdir(parents=True,exist_ok=False)
    profiles=[]
    for r in items:
        ident=int(r["hash_54706054"]);off=int(r["_row_offset_raw"])
        masks=[int.from_bytes(blob[off+p:off+p+7],"little") for _,_,p in RANKS]
        union=masks[0]|masks[1]|masks[2]|masks[3]
        pm=(union>>22)&255
        valid=bool(union&(1<<30))
        # one byte per personality truth vector; conditional catalog valid + tag gate disabled
        normal=sum(int(decide(True,masks,0,p,0,0))<<p for p in range(8))
        relaxed=sum(int(decide(True,masks,0,p,0,1))<<p for p in range(8))
        assert normal==(255 if valid else pm)
        assert relaxed==(255 if valid or pm==0 else pm)
        profiles.append((ident,r["_row_sha256"],f"{union&((1<<51)-1):013x}",pm,int(valid),normal,relaxed))
    with sqlite3.connect(out/"reference_filter.sqlite3") as db:
        db.executescript("""
        CREATE TABLE tag_domain(tag_bit INTEGER PRIMARY KEY,label TEXT NOT NULL,unique_id INTEGER NOT NULL);
        CREATE TABLE item_filter_profile(item_id INTEGER PRIMARY KEY,source_row_sha256 TEXT NOT NULL,
          tag_present_mask_hex TEXT NOT NULL,personality_tag_mask INTEGER NOT NULL,tag30_present INTEGER NOT NULL,
          conditional_normal_mask INTEGER NOT NULL,conditional_relaxed_mask INTEGER NOT NULL);
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        """)
        db.executemany("INSERT INTO tag_domain VALUES(?,?,?)",domain)
        db.executemany("INSERT INTO item_filter_profile VALUES(?,?,?,?,?,?,?)",profiles)
        db.executemany("INSERT INTO metadata VALUES(?,?)",[("scope","conditional static tags; catalog valid and flag3 disabled"),("runtime_verified","false"),("full_filter_verified","false")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert db.execute("SELECT count(*) FROM item_filter_profile").fetchone()[0]==11178
    report=dict(schema="acnh-reference-filter-v1",profile_count=len(profiles),
                tag30_present=sum(x[4] for x in profiles),personality_masks_by_flag={
                  "normal":[sum(bool(x[5]&(1<<i)) for x in profiles) for i in range(8)],
                  "relaxed":[sum(bool(x[6]&(1<<i)) for x in profiles) for i in range(8)]},
                tag_domain=[dict(bit=t,label=l,unique_id=i) for t,l,i in domain if t in (*PERSONALITY_TAGS,30)],
                callback_targets={hex(k):hex(v) for k,v in SLOTS.items()},
                source_sha256={**hashes,"ItemParam":hashlib.sha256(blob).hexdigest(),"AITag":hashlib.sha256(tb).hexdigest(),
                               "ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest()},
                callback_mutation_excluded=False,runtime_verified=False,actual_preference_computed=False)
    (out/"reference_filter.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("REFERENCE_FILTER",json.dumps(report,ensure_ascii=False))

if __name__=="__main__":
    test()
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();build(a.root,a.out)
