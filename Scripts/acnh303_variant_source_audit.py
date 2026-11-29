#!/usr/bin/env python3
"""ADB-130/132: native selector field proof and original locale source inventory.

No text key is promoted to a verified variant join. No SKU or runtime claims.
"""
import argparse, collections, hashlib, json, re, sqlite3
from pathlib import Path
from acnh_formats import decompress, parse_sarc, parse_msbt
from acnh303_r75_original_message_npc_audit import LOCALES, ROM

FUNCTIONS = ("32/01ae3210", "3b/01ae3bc0")
EXPECTED = {
    "BodyParts": 1256, "FabricColor": 1578, "BodyColor": 6579,
    "BodyColorCommon": 93, "CmnFabricCategory": 11,
    "FabricColorCommon": 1, "PartsCommon": 2, "FabricParts": 260,
}
def sha(b): return hashlib.sha256(b).hexdigest()

def verify_selector_fields(root, body, fabric):
    metadata=json.loads((root/"UnPack/1/Bcsv/ItemRemake.json").read_text("utf-8"))
    offsets={c["crc32"]:c["offset"] for c in metadata["columns"]}
    assert len(body)==len(fabric)==16 and len(set(body+fabric))==32
    evidence=[]
    for channel, fn in enumerate(FUNCTIONS):
        p=root/"derived/3.0.3/ghidra12.2/c"/(fn+".c")
        b=p.read_bytes()
        switches=re.findall(r"switch\([^)]*\)\s*\{([\s\S]*?)default:",b.decode("utf-8"))
        assert len(switches)==2,fn
        for selector, block, fields in (("fabric",switches[0],fabric),("body",switches[1],body)):
            cases=re.findall(r"case (\d+):([\s\S]*?)break;",block)
            assert len(cases)==8,(fn,selector)
            for i,(idx,code) in enumerate(cases):
                assert int(idx)==i
                hashes=[f"{int(x,16):08X}" for x in re.findall(r"=\s*(0x[0-9a-fA-F]+)\s*;",code) if int(x,16)>0xffff]
                field=fields[2*i+channel]
                assert hashes==[field],(fn,selector,i,hashes,field)
                expected_offset=(83+2*i+channel) if selector=="body" else ((101 if i==0 else 102+2*i)+channel)
                assert offsets[field]==expected_offset,(field,offsets[field],expected_offset)
                evidence.append(dict(function=fn,selector=selector,index=i,channel=channel,field=field,offset=offsets[field],decompile_sha256=sha(b)))
    return evidence

def run(root,out):
    out.mkdir(parents=True,exist_ok=False)
    dbpath=out/"variant_locale_sources.sqlite3"
    stats={}; samples={}; sources=[]
    expected={"Remake/STR_Remake_"+k+".msbt":v for k,v in EXPECTED.items()}
    with sqlite3.connect(dbpath) as db:
        db.executescript("""
        CREATE TABLE locale_source(locale TEXT, member TEXT, archive_sha256 TEXT NOT NULL, member_sha256 TEXT NOT NULL, row_count INTEGER NOT NULL, PRIMARY KEY(locale,member));
        CREATE TABLE locale_text(locale TEXT, member TEXT, text_index INTEGER, label TEXT NOT NULL, text_raw TEXT NOT NULL, PRIMARY KEY(locale,member,text_index), FOREIGN KEY(locale,member) REFERENCES locale_source(locale,member));
        CREATE INDEX locale_label_idx ON locale_text(member,label,locale);
        """)
        db.execute("PRAGMA foreign_keys=ON")
        keysets={}
        for loc in LOCALES:
            blob=(root/ROM/("String_"+loc+".sarc.zs")).read_bytes()
            _,members=parse_sarc(decompress(blob,limit=30*1024*1024)[0])
            found={}; samples[loc]={}
            for name,raw in members:
                if name not in expected: continue
                assert name not in found
                rows=parse_msbt(raw)["entries"]
                assert len(rows)==expected[name],(loc,name,len(rows))
                assert all(r["label"] is not None for r in rows)
                labels=[r["label"] for r in rows]
                assert len(set(labels))==len(labels),(loc,name,"duplicate label")
                keys=set(labels)
                keysets.setdefault(name,[]).append((loc,keys))
                db.execute("INSERT INTO locale_source VALUES (?,?,?,?,?)",(loc,name,sha(blob),sha(raw),len(rows)))
                db.executemany("INSERT INTO locale_text VALUES (?,?,?,?,?)",[(loc,name,r["index"],r["label"],r["text"]) for r in rows])
                found[name]=len(rows)
                samples[loc][name]=[{"label":r["label"],"index":r["index"]} for r in rows[:8]]
                sources.append({"locale":loc,"member":name,"archive_sha256":sha(blob),"member_sha256":sha(raw)})
            assert found==expected,(loc,found)
            stats[loc]=sum(found.values())
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        total=db.execute("SELECT count(*) FROM locale_text").fetchone()[0]
        assert total==sum(stats.values())==136920
        key_report={name:{"intersection":len(set.intersection(*(k for _,k in ls))),"union":len(set.union(*(k for _,k in ls))),"same_keys":all(k==ls[0][1] for _,k in ls)} for name,ls in keysets.items()}
    report={"schema":"acnh-variant-locale-source-v1","locale_rows":stats,"total":total,"member_key_parity":key_report,"label_samples":samples,"sources":sources,"sqlite_sha256":sha(dbpath.read_bytes()),"verified_variant_joins":0,"runtime_verified":False}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ADB_VARIANT_LOCALE",json.dumps({k:report[k] for k in ("total","locale_rows","member_key_parity")},separators=(",",":")))
    print("ADB_VARIANT_LOCALE_LABELS",json.dumps(samples["CNzh"],ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
