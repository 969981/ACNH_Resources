#!/usr/bin/env python3
"""ItemResourceCore V1.2: domain-scoped CRC joins and native reader anchors.
All string matches are evidence, not proof of gameplay semantics.
"""
import argparse,csv,hashlib,json,re,sqlite3,struct,zlib
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_itemparam_field_recovery import value,crc,sha,BASE,DICT,NCA
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

# Explicit, field-specific BCSV label domains. Do not use a global hash as a proven join.
DOMAINS={
 "ItemKind":("ItemKind","87BF00E8"),"ItemSize":("ItemSize","87BF00E8"),
 "ItemMenu":("ItemMenuIcon","87BF00E8"),"ItemFrom":("ItemFrom","87BF00E8"),
 "Color1":("ItemColor","87BF00E8"),"Color2":("ItemColor","87BF00E8"),
 "ClothGroup":("ItemClothGroup","13AB5198"),"ItemAct":("ItemAct","87BF00E8"),
 "ItemNpcRoomReplaceCategory":("ItemNpcRoomReplaceCategory","87BF00E8"),
 "ItemOutfitInfo":("ItemOutfitInfo","87BF00E8"),
 "ItemPlayerTopsBottomsForm":("ItemPlayerTopsForm","13AB5198"),
 "ItemUnitIcon":("ItemUnitIcon","87BF00E8"),
 "ItemUIFurnitureCategory":("ItemUIFurnitureCategory","13AB5198"),
}
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def table(root,name):
    raw=(root/NCA/"1/Bcsv"/(name+".bcsv")).read_bytes()
    count,size,n=struct.unpack_from("<IIH",raw)
    start=28 if raw[10]==1 else 12
    if start==28:assert raw[12:16]==b"VSCB"
    cols=[struct.unpack_from("<II",raw,start+8*i) for i in range(n)]
    offsets={f"{h:08X}":(o,(cols[i+1][1] if i+1<n else size)-o) for i,(h,o) in enumerate(cols)}
    off=start+8*n
    assert off+count*size<=len(raw) and len(offsets)==n
    return raw,offsets,[raw[off+i*size:off+(i+1)*size] for i in range(count)],off
def field(b,cols,h):
    o,n=cols[h];return b[o:o+n]
def text(b):return b.split(b"\0",1)[0].decode("utf8")
def domain(root,name,key):
    raw,cols,rows,off=table(root,name); result=defaultdict(list)
    for i,b in enumerate(rows):
        label=text(field(b,cols,key))
        ident=int.from_bytes(field(b,cols,"54706054"),"little")
        result[crc(label)].append({"label":label,"id":ident,"row":i})
    return result,{"table":name,"sha256":sha(raw),"rows":len(rows),"label_hash":key}
def native(root,targets):
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0];ex=[s for s in es if s["flags"]&1]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    strings=defaultdict(dict);filename=[]
    # NUL-terminated ASCII identifier leads; same value may refer to different domains.
    for seg,data in mapped[1:]:
        for m in re.finditer(rb"(?<![A-Za-z0-9_./-])[A-Za-z_][A-Za-z0-9_./-]{0,127}\x00",data):
            label=m.group()[:-1].decode("ascii");a=seg+m.start();h=crc(label)
            if h in targets:strings[h].setdefault(label,[]).append(hex(a+BASE))
            if label=="ItemParam.bcsv":filename.append(a)
    target=set(filename);pages={x&~4095 for x in target};getters=[]
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+j*4
        if w&31!=0:continue
        a=adr_target(w,pc)
        if a in target and j*4+8<=len(code) and struct.unpack_from("<I",code,j*4+4)[0]==0xd65f03c0:
            getters.append((pc,a,8))
        page=adrp_target(w,pc)
        if page not in pages or j*4+12>len(code):continue
        add=add_imm(struct.unpack_from("<I",code,j*4+4)[0])
        if add and add["rn"]==add["rd"]==0 and page+add["imm"] in target and struct.unpack_from("<I",code,j*4+8)[0]==0xd65f03c0:
            getters.append((pc,page+add["imm"],12))
    # Relocated pointer slots targeting the exact getter; vtable layout is a hypothesis
    # until the neighboring method bodies and RTTI are independently analyzed.
    getter_set={g[0] for g in getters};slots=defaultdict(list)
    for p,r in rel.items():
        if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in getter_set:slots[r["addend"]].append(p)
    evidence=[]
    for pc,a,n in getters:
        vt=[]
        for slot in slots[pc]:
            methods=[]
            for off,name in [(0,"IsDerivedFrom"),(8,"GetTypeInfo"),(16,"Destructor"),(24,"DeletingDestructor"),(32,"Load"),(40,"Reload"),(48,"GetFileName"),(56,"Clear"),(64,"SetupRows")]:
                p=slot-48+off;r=rel.get(p,{});t=r.get("addend")
                methods.append({"slot_va":hex(p+BASE),"role_candidate":name,"target_va":hex(t+BASE) if isinstance(t,int) and r.get("symbol")==0 and r.get("type") in ("RELR",1027) else None,"target_is_text":isinstance(t,int) and start<=t<start+len(code)})
            vt.append({"vtable_candidate_va":hex(slot-48+BASE),"methods":methods,"vtable_identity_proven":False})
        evidence.append({"getter_va":hex(pc+BASE),"string_va":hex(a+BASE),"instructions":[{"va":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[pc-start:pc-start+n],pc+BASE)],"vtable_candidates":vt})
    return strings,{"nso_sha256":sha(nso),"elf_sha256":sha(elf),"code_sha256":sha(code),"filename_addresses":[hex(a+BASE) for a in filename],"exact_filename_getters":evidence,"loader_identity_proven":False}
def run(root,out):
    root=root.resolve();out=out.resolve()
    d=json.loads((root/DICT).read_text("utf8"));fs=d["fields"]
    src,cols,rows,off=table(root,"ItemParam")
    assert len(rows)==11178 and len(cols)==107 and sha(src)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert all(cols[f["hash"]]==(f["offset"],f["span"]) for f in fs)
    for f in fs:
        if f["hashed_string"]:assert crc(f["hashed_string"])==int(f["hash"],16)
    enum=[f for f in fs if f["declared_type"]=="hshCstringRef"]
    unknown=[f for f in fs if f["exact_name"] is None and f["span"]==4]
    profiles={f["hash"]:Counter(int.from_bytes(field(b,cols,f["hash"]),"little") for b in rows) for f in enum+unknown}
    targets=set().union(*(set(c) for c in profiles.values()))
    strings,loader=native(root,targets);dump(out/"itemparam_loader_anchors.json",loader)
    sources={};domains={}
    for name,(t,k) in DOMAINS.items():
        if (t,k) not in domains:domains[t,k],sources[t]=domain(root,t,k)
    stats=[];records=[]
    for f in enum+unknown:
        name=f["exact_name"];p=profiles[f["hash"]];scope=DOMAINS.get(name);idx=domains.get(scope,{})
        statuses=Counter()
        for h,n in sorted(p.items()):
            matches=idx.get(h,[]);labels=sorted({r["label"] for r in matches})
            native_candidates=strings.get(h,{})
            if len(labels)==1:status="domain_exact_crc";resolved=labels[0]
            elif len(labels)>1:status="domain_crc_collision";resolved=None
            elif native_candidates:status="native_string_candidate";resolved=None
            else:status="unresolved";resolved=None
            statuses[status]+=n
            records.append({"field_hash":f["hash"],"field_name":name,"value_crc32":h,"value_hex":f"0x{h:08X}","count":n,"status":status,"label":resolved,"domain_table":scope[0] if scope else None,"domain_rows":matches,"native_string_candidates":native_candidates})
        stats.append({"field_hash":f["hash"],"field_name":name,"distinct":len(p),"domain":scope[0] if scope else None,"coverage":dict(statuses)})
    dump(out/"enum_domain_dictionary.json",records);dump(out/"enum_domain_coverage.json",stats)
    # Preserve the V1.0 database; extend a fresh build only.
    dbfile=out/"item_resource_core.sqlite3"
    assert dbfile.is_file()
    with sqlite3.connect(dbfile) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
        CREATE TABLE item_param_field(field_hash TEXT PRIMARY KEY,field_name TEXT,declared_type TEXT,row_offset INTEGER,byte_span INTEGER,evidence TEXT);
        CREATE TABLE item_param_enum(field_hash TEXT REFERENCES item_param_field(field_hash),value_crc32 INTEGER,label TEXT,status TEXT,domain_table TEXT,occurrence_count INTEGER,candidates_json TEXT,PRIMARY KEY(field_hash,value_crc32));
        CREATE INDEX item_param_enum_label ON item_param_enum(field_hash,label);
        """)
        db.executemany("INSERT INTO item_param_field VALUES(?,?,?,?,?,?)",[(f["hash"],f["exact_name"],f["declared_type"],f["offset"],f["span"],f["evidence"]) for f in fs])
        db.executemany("INSERT INTO item_param_enum VALUES(?,?,?,?,?,?,?)",[(r["field_hash"],r["value_crc32"],r["label"],r["status"],r["domain_table"],r["count"],json.dumps({"domain_rows":r["domain_rows"],"native_strings":r["native_string_candidates"]},ensure_ascii=False)) for r in records])
        names=[f["exact_name"] or "hash_"+f["hash"] for f in fs]
        # All field names originate from checked dictionary. SQLite quotes identifiers.
        assert len(set(names))==107 and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",n) for n in names)
        types=["INTEGER" if f["declared_type"]=="hshCstringRef" else "TEXT" if f["span_status"]!="equal" or (f["declared_type"] or "").startswith("string") else "REAL" if f["declared_type"]=="f32" else "INTEGER" for f in fs]
        db.execute("CREATE TABLE item_param_named(item_id INTEGER PRIMARY KEY REFERENCES item(id),"+",".join(f'"{n}" {t}' for n,t in zip(names,types))+")")
        sql="INSERT INTO item_param_named VALUES("+",".join("?" for _ in range(108))+")"
        for b in rows:
            i=int.from_bytes(field(b,cols,"54706054"),"little")
            vals=[int.from_bytes(field(b,cols,f["hash"]),"little") if f["declared_type"]=="hshCstringRef" else value(field(b,cols,f["hash"]),f) for f in fs]
            assert db.execute("SELECT raw_bytes FROM item_raw WHERE item_id=?",(i,)).fetchone()[0]==b
            db.execute(sql,[i]+vals)
        for name in DOMAINS:
            db.execute(f'CREATE INDEX item_param_idx_{name} ON item_param_named("{name}")')
        db.execute("""CREATE VIEW item_resource_readable AS SELECT i.*,p.ItemFrom AS source_crc,src.label AS source_label,c1.label AS color1,c2.label AS color2,fc.label AS furniture_category,p.Price AS original_price,p.DiyRecipeID AS diy_recipe_id,p.RemakeID AS remake_id
        FROM item i JOIN item_param_named p ON p.item_id=i.id
        LEFT JOIN item_param_enum src ON src.field_hash='DB1A2F07' AND src.value_crc32=p.ItemFrom
        LEFT JOIN item_param_enum c1 ON c1.field_hash='A6B1A7FD' AND c1.value_crc32=p.Color1
        LEFT JOIN item_param_enum c2 ON c2.field_hash='B7CCCD84' AND c2.value_crc32=p.Color2
        LEFT JOIN item_param_enum fc ON fc.field_hash='8221388C' AND fc.value_crc32=p.ItemUIFurnitureCategory""")
        assert db.execute("SELECT count(*) FROM item_param_named").fetchone()[0]==11178
        assert db.execute("SELECT count(*) FROM item_resource_readable").fetchone()[0]==11178
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    report={"schema":"acnh-item-resource-core-v1.2","items":len(rows),"fields":len(fs),"named_fields":sum(bool(f["exact_name"]) for f in fs),"enum_fields":len(enum),"unknown_u32_profiles":len(unknown),"scoped_domains":len(DOMAINS),"source_tables":sources,"enum_distinct_records":len(records),"coverage":stats,"exact_filename_getters":len(loader["exact_filename_getters"]),"vtable_candidates":sum(len(x["vtable_candidates"]) for x in loader["exact_filename_getters"]),"runtime_verified":False}
    dump(out/"resource_v12_manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.root,a.out)
