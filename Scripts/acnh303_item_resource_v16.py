#!/usr/bin/env python3
"""V1.6 original flower phenotype table and conditional instance parameter evidence."""
import argparse, hashlib, json, sqlite3, struct, re, itertools
from collections import Counter, defaultdict
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from acnh303_item_resource_v12 import table,field,dump
from acnh303_itemparam_field_recovery import BASE,crc,candidates
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm
from acnh303_remake_codec import decode as decode_remake, vectors
from acnh303_item_resource_v14 import locate

PINS={"FgFlowerHeredity":"71cfc95962f4d47f7f64498ccc98998e50a138a7","FgMainParam":"cd1a59016b2214ccfb7405ebdda1d965d06b741c"}
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def label(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode("utf8")
def va(a):return f"0x{a+BASE:08X}"
def flowers(root,out):
    a,ac,ar,_=table(root,"FgFlowerHeredity");b,bc,br,_=table(root,"FgMainParam")
    assert blob(a)==PINS["FgFlowerHeredity"] and blob(b)==PINS["FgMainParam"]
    assert len(ar)==270 and len(br)==540 and len(ac)==8 and len(bc)==25
    assert ac=={"9B7AA0A0":(4,4),"6AA33BF0":(8,2),"753336DD":(10,2),"08D23365":(12,1),"C7208ADE":(13,1),"D5952530":(14,1),"6D294255":(15,1),"F0FE7AEC":(16,4)}
    plant={u(x,bc,"54706054"):x for x in br};assert len(plant)==540
    g=defaultdict(set);colors=defaultdict(set);secondary=0;result=[]
    for i,x in enumerate(ar):
        species=u(x,ac,"9B7AA0A0");pid=u(x,ac,"6AA33BF0");alt=u(x,ac,"753336DD")
        y=plant[pid];assert species==u(y,bc,"9B7AA0A0")
        kind=label(y,bc,"48EF0398");name=label(y,bc,"87BF00E8")
        assert kind.startswith("PltFlw") and name.startswith("PltFlw")
        vals=tuple(u(x,ac,h) for h in ("C7208ADE","D5952530","6D294255","F0FE7AEC"))
        assert all(v in (0,1,2) for v in vals) and vals not in g[kind]
        g[kind].add(vals);colors[kind].add(pid)
        flag=u(x,ac,"08D23365");assert flag in (0,1)
        altname=None
        if alt!=65534:
            z=plant[alt];altname=label(z,bc,"87BF00E8");secondary+=1
        result.append((i,species,kind,pid,name,alt,altname,flag,*vals,sha(x),sha(y),x.hex()))
    assert len(g)==8 and secondary==24 and sum(map(len,colors.values()))==52
    for kind,vs in g.items():
        expected=set(itertools.product(range(3),repeat=4)) if kind=="PltFlwRose" else {(*v,0) for v in itertools.product(range(3),repeat=3)}
        assert vs==expected,(kind,len(vs))
    with sqlite3.connect(out/"item_instance_v16.sqlite3") as db:
        db.executescript("""
        CREATE TABLE flower_heredity(row_index INTEGER PRIMARY KEY,species_hash INTEGER,plant_kind TEXT,plant_id INTEGER,plant_label TEXT,secondary_id_raw INTEGER,secondary_label TEXT,flag_raw INTEGER,gene_column_a INTEGER,gene_column_b INTEGER,gene_column_c INTEGER,gene_column_d INTEGER,source_row_sha256 TEXT,plant_row_sha256 TEXT,raw_hex TEXT,UNIQUE(plant_kind,gene_column_a,gene_column_b,gene_column_c,gene_column_d));
        CREATE TABLE parameter_location(native_type TEXT PRIMARY KEY,record_offset INTEGER,gate TEXT,evidence_level TEXT);
        CREATE TABLE instance_layout_candidate(field TEXT PRIMARY KEY,record_offset INTEGER,width INTEGER,source TEXT,native_verified INTEGER CHECK(native_verified=0));
        """)
        db.executemany("INSERT INTO flower_heredity VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",result)
        db.executemany("INSERT INTO parameter_location VALUES(?,?,?,?)",[
            ("Ftr",4,"CanFtr and valid context","historical_static"),
            ("Tool",4,"01AE4D10 non-Fence; first set bit among 1..13 equals 9","historical_static"),
            ("Smartphone",4,"kind index 0xA8 or 0x61","historical_static"),
            ("Fence",6,"kind index 0x78","historical_static"),
            ("SettingLadder",4,"kind index 0x9D","historical_static")])
        db.executemany("INSERT INTO instance_layout_candidate VALUES(?,?,?,?,0)",[
            ("tool_use_count",6,2,"NHSE external reference; native getter/setter unresolved"),
            ("flower_gene_byte",4,1,"NHSE external reference; original packing/order unresolved")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    return {"source_sha256":{"FgFlowerHeredity":sha(a),"FgMainParam":sha(b)},"rows":len(result),"species":{k:{"tuples":len(v),"primary_ids":len(colors[k])} for k,v in sorted(g.items())},"primary_matches":len(result),"secondary_matches":secondary,"primary_unique":sum(map(len,colors.values())),"database_sha256":sha((out/"item_instance_v16.sqlite3").read_bytes())}

def native(root,out):
    elf,nso,mapped,_,_,_,rel=decode(root)
    segs=parse_elf(elf);base=min(s["vaddr"] for s in segs)&~4095;ex=[s for s in segs if s["flags"]&1]
    start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(p,left=16,right=64):
        lo=max(start,p-left);hi=min(end,p+right)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[lo-start:hi-start],lo)]
    names={}
    pattern=re.compile(rb"(?i)(?:FgFlowerHeredity\.bcsv|FgMainParam\.bcsv|[A-Za-z_][A-Za-z0-9_]{0,110})\x00")
    for seg,data in mapped[1:]:
        for m in pattern.finditer(data):
            name=m.group()[:-1].decode("ascii")
            if name in ("FgFlowerHeredity.bcsv","FgMainParam.bcsv") or any(t in name.lower() for t in ("durability","usecount","usenum","uselimit","toollife","flowergene","heredity","watercount")):
                names[seg+m.start()]=name
    for p,r in rel.items():
        if r.get("symbol")==0 and r.get("type") in (1027,"RELR") and r.get("addend") in names:
            # no recursive mutation while iterating source relocation table
            names.setdefault(p,names[r["addend"]])
    pages={p&~4095 for p in names}
    xrefs=defaultdict(list);calls=defaultdict(list)
    targets={a-BASE for a in (0x01AD5D04,0x01AFD600,0x01AE4D10,0x01AFDCC4,0x01AFDD70,0x01AFDE50)}
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+i*4
        if w&0xfc000000==0x94000000:
            d=w&0x3ffffff;d-=0x4000000 if d&0x2000000 else 0;t=p+d*4
            if t in targets:calls[va(t)].append({"site":va(p),"context":win(p)})
        q=adr_target(w,p)
        if q in names:xrefs[names[q]].append({"site":va(p),"address":va(q),"form":"ADR","context":win(p)})
        pg=adrp_target(w,p)
        if pg not in pages:continue
        # Adjacent pair only; bounded candidate, not proof of consumer identity.
        if i*4+8>len(code):continue
        z=struct.unpack_from("<I",code,i*4+4)[0];ad=add_imm(z)
        if ad and ad["rn"]==w&31 and pg+ad["imm"] in names:
            q=pg+ad["imm"];xrefs[names[q]].append({"site":va(p),"address":va(q),"form":"ADRP_ADD","context":win(p)})
        if z&0xffc00000==0xf9400000 and ((z>>5)&31)==(w&31):
            q=pg+((z>>10)&4095)*8
            if q in names:xrefs[names[q]].append({"site":va(p),"address":va(q),"form":"ADRP_LDR","context":win(p)})
    focus={hex(a):win(a-BASE,0,n) for a,n in [(0x01AD5D04,112),(0x01AFD600,1576),(0x01AFDC18,32),(0x01AE4D10,512),(0x01AFDD00,96),(0x01AFDFB8,192)]}
    dump(out/"instance_native_evidence.json",{"code_sha256":sha(code),"strings":[{"va":va(p),"label":n} for p,n in sorted(names.items())],"string_xrefs":dict(xrefs),"direct_callers":dict(calls),"focus":focus,"durability_native_verified":False,"flower_gene_packing_native_verified":False})
    return {"string_addresses":len(names),"string_xref_counts":{k:len(v) for k,v in xrefs.items()},"direct_call_counts":{k:len(v) for k,v in calls.items()}}
def tests():
    for row in vectors():
        if row["expected"] is None:continue
        for offset in (4,6):
            data=bytearray.fromhex("3412a55a00000000")
            data[offset:offset+2]=row["word"].to_bytes(2,"little")
            old=bytes(data);data[offset:offset+2]=row["expected"].to_bytes(2,"little")
            assert data[:offset]==old[:offset] and data[offset+2:]==old[offset+2:]
            assert int.from_bytes(data[offset:offset+2],"little")&0xe007==row["word"]&0xe007
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();tests();a.out.mkdir(parents=True,exist_ok=True)
    report={"schema":"acnh-item-resource-v1.6","flower":flowers(a.root,a.out),"native":native(a.root,a.out),"runtime_verified":False,"new_durability_proof":False,"new_gene_packing_proof":False}
    dump(a.out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
