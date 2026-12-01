#!/usr/bin/env python3
"""V2.1: original phenotype row indexing, species domain and child record proof."""
import argparse,hashlib,json,sqlite3,struct,zlib
from pathlib import Path
from collections import defaultdict,Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import table,field,dump
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def u(b,c,h):return int.from_bytes(field(b,c,h),"little")
def s(b,c,h):return field(b,c,h).split(b"\0",1)[0].decode()
def va(a):return f"0x{a+BASE:08X}"
def run(root,out):
    f,fc,fr,_=table(root,"FgFlowerHeredity");m,mc,mr,_=table(root,"FgMainParam")
    assert blob(f)=="71cfc95962f4d47f7f64498ccc98998e50a138a7" and blob(m)=="cd1a59016b2214ccfb7405ebdda1d965d06b741c"
    assert len(fr)==270 and len(mr)==540
    decomp={}
    for p,h in (("03/01240360.c","a432328d952e0cdd620196c494f2f81f2856e8d7"),("6a/01246a90.c","1461fa91ca2bc8e62600776b6ea2a3b94e2daa85"),("c0/0124c030.c","5ed4196071790bce1402367b4d1f0ea63ace8bff")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;decomp[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1]
    start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    dec=list(raw(0x04102EF8-BASE,4));enc=list(raw(0x041749E0-BASE,3));assert dec==[0,1,1,2] and enc==[0,1,3]
    counts=list(struct.unpack("<8I",raw(0x040580C0-BASE,32)));assert sorted(counts)==[3]*7+[4]
    def ptr(p):
        r=rel[p];assert r.get("symbol")==0 and r.get("type") in ("RELR",1027)
        return r["addend"]
    def readstr(p):
        for a,b in mapped[1:]:
            if a<=p<a+len(b):
                off=p-a;return b[off:b.index(0,off)].decode()
        raise AssertionError(hex(p))
    enum_base=ptr(0x04BBBCA0-BASE)+0x4e0
    domain=[readstr(ptr(enum_base+i*8)) for i in range(47)]
    crc=lambda x:zlib.crc32(x.encode())&0xffffffff
    species={crc(domain[i]):(i,domain[i],counts[i-0x23]) for i in range(0x23,0x2b)}
    groups=defaultdict(list);plants={u(x,mc,"54706054"):x for x in mr}
    for j,x in enumerate(fr):groups[u(x,fc,"9B7AA0A0")].append((j,x))
    assert set(groups)==set(species),(species,list(groups))
    rows=[];examples=[];group_info=[];stage2_selected=Counter()
    for h,items in groups.items():
        idx,name,n=species[h];offset=items[0][0]
        assert len(items)==3**n and [j for j,_ in items]==list(range(offset,offset+3**n))
        kind=s(plants[u(items[0][1],fc,"6AA33BF0")],mc,"48EF0398")
        assert n==(4 if kind=="PltFlwRose" else 3)
        for j,x in items:
            genes=[u(x,fc,k) for k in ("C7208ADE","D5952530","6D294255","F0FE7AEC")]
            k=0
            for a in genes[:n]:k=k*3+a
            assert j-offset==k and (n==4 or genes[3]==0)
        group_info.append({"species_hash":h,"native_index":idx,"native_name":name,"kind":kind,"loci":n,"row_start":offset,"row_count":len(items)})
        for byte in range(256):
            g=[dec[(byte>>(2*i))&3] for i in range(4)]
            index=0
            for v in g[:n]:index=index*3+v
            j,x=items[index];assert j==offset+index
            primary=u(x,fc,"6AA33BF0");alt=u(x,fc,"753336DD")
            candidate=alt if alt!=0xfffe else primary
            # Exact row and original ID preference; stage normalization is not emulated.
            stage2_selected["secondary" if alt!=0xfffe else "primary"]+=1
            rows.append((idx,kind,byte,j,primary,alt,candidate,s(plants[primary],mc,"87BF00E8"),s(plants[candidate],mc,"87BF00E8")))
            if kind=="PltFlwRose" and byte==0x3f:
                assert primary==60282
                examples.append({"kind":kind,"byte":byte,"row":j,"primary":primary,"secondary":alt,"preferred_before_stage":candidate})
    assert len(rows)==2048
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def inst(addr):
        p=addr-BASE;return next(cs.disasm(code[p-start:p-start+4],p))
    def check(addr,mn,op):
        i=inst(addr);assert i.mnemonic==mn and i.op_str==op,(hex(addr),i.mnemonic,i.op_str)
    check(0x01218678,"ldrb","w1, [x20, #0x28]")
    check(0x0121867C,"ldrb","w0, [x8, #0xc]")
    check(0x012186BC,"strh","w0, [x20, #0x1c]")
    check(0x012186D0,"strb","w19, [x20, #0x20]")
    assert bl_target(int.from_bytes(inst(0x01218680).bytes,"little"),0x01218680-BASE)==0x01240CD0-BASE
    assert bl_target(int.from_bytes(inst(0x012186B8).bytes,"little"),0x012186B8-BASE)==0x01240360-BASE
    assert bl_target(int.from_bytes(inst(0x012186D4).bytes,"little"),0x012186D4-BASE)==0x0124C030-BASE
    check(0x012186CC,"add","x1, x1, #0xdc")
    # x20=sp+0x30b8; child starts sp+0x30d4. x1 to constructor sp+0x30dc is a DIFFERENT pointer.
    # Child temporary pair is proven relative; do not infer final persistent record from a nearby constructor.
    child={"id_store":"0x012186BC","gene_store":"0x012186D0","id_relative_x20":28,"gene_relative_x20":32,"gene_minus_id":4,"persistent_record_offset_verified":False,"constructor_argument_note":"x1 is sp+0x30dc, not sp+0x30d4; follow subsequent transfer"}
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    with sqlite3.connect(out/"flower_gene_lookup_v21.sqlite3") as db:
        db.executescript("CREATE TABLE species(native_index INTEGER PRIMARY KEY,kind TEXT UNIQUE,native_name TEXT,species_hash INTEGER,loci INTEGER,row_start INTEGER,row_count INTEGER); CREATE TABLE gene_lookup(native_index INTEGER REFERENCES species(native_index),kind TEXT,gene_byte INTEGER CHECK(gene_byte BETWEEN 0 AND 255),original_row INTEGER,primary_id INTEGER,secondary_id INTEGER,preferred_id_before_stage INTEGER,primary_label TEXT,preferred_label TEXT,PRIMARY KEY(native_index,gene_byte));")
        db.execute("PRAGMA foreign_keys=ON")
        db.executemany("INSERT INTO species VALUES(?,?,?,?,?,?,?)",[(x["native_index"],x["kind"],x["native_name"],x["species_hash"],x["loci"],x["row_start"],x["row_count"]) for x in group_info])
        db.executemany("INSERT INTO gene_lookup VALUES(?,?,?,?,?,?,?,?,?)",rows)
        assert db.execute("SELECT count(*) FROM gene_lookup").fetchone()[0]==2048
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"flower_lookup_evidence.json",{"species_domain":domain,"species":group_info,"locus_counts":counts,"decompile_sha256":decomp,"child":child,"callsite":win(0x01218620,0x01218770),"gene_initializer":win(0x01241780,0x01241940),"lookup_entry":win(0x01240360,0x01240550),"code_sha256":sha(code),"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.1","species":group_info,"locus_counts":counts,"lookup_rows":len(rows),"original_rows":270,"blue_rose":examples,"preferred_before_stage_counts":dict(stage2_selected),"child":child,"database_sha256":sha((out/"flower_gene_lookup_v21.sqlite3").read_bytes()),"lookup_column_order_verified":True,"stage_normalization_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.out)
