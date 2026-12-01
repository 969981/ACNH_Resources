#!/usr/bin/env python3
"""V2.8 native score gate, counter saturation and coordinate bitmap evidence."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"flower_instance_v27.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v2.7"
    assert sha(src.read_bytes())==prev["database_sha256"]=="7aca77161fdce0e4c5bff981560041d09904e1f7ff272322d07f1cfc16937441"
    p="ad/0122ade0.c";b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)=="a0492f83b8e495e176509d87e0591c528d59b164"
    source_sha=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(a):
        p=a-BASE;return next(cs.disasm(code[p-start:p-start+4],p))
    def check(a,m,o):
        i=ins(a);assert (i.mnemonic,i.op_str)==(m,o),(hex(a),i.mnemonic,i.op_str)
    def win(lo,hi):
        p=lo-BASE;q=hi-BASE;rows=[]
        for i in cs.disasm(code[p-start:q-start],p):
            r={"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
            if i.mnemonic.startswith(("b.","cb","tb")) or i.mnemonic in ("b","bl"):
                im=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
                if im:r["target"]=va(im[-1])
            rows.append(r)
        return rows
    assert bl_target(int.from_bytes(ins(0x012168D8).bytes,"little"),0x012168D8-BASE)==0x0124F50C-BASE
    check(0x012168E0,"mov","w21, w0")
    check(0x01216A14,"mov","w13, #0x64")
    check(0x01216A1C,"umull","x12, w12, w13")
    check(0x01216A20,"lsr","x12, x12, #0x20")
    check(0x01216A24,"cmp","w21, w12")
    i=ins(0x01216A28);assert i.mnemonic=="b.ls" and i.operands[0].imm==0x01216B84-BASE
    for a in (0x012168B0,0x01216908):
        check(a,"ubfx","w9, w8, #0xa, #3");check(a+4,"cmp","w9, #4")
        assert ins(a+8).mnemonic=="b.hi"
        check(a+12,"add","w9, w8, #0x100");check(a+16,"lsr","w9, w9, #8");check(a+20,"bfi","w8, w9, #8, #5")
    # Uniform uint32 input, exact integer probability. Not a whole-day reproduction chance.
    N=1<<32
    def hits(score):return (min(max(score,0),100)*N+99)//100
    for score in range(226):
        cut=hits(score)
        if cut>0:assert (((cut-1)*100)>>32)<score
        if cut<N:assert ((cut*100)>>32)>=score
    # c>>2 <= 4 means c=0..19; values already >=20 remain unchanged.
    for c in range(32):
        for gene in range(256):
            word=0xa5800000|(c<<8)|gene
            rawnext=(word&~0x1f00)|((((word+0x100)>>8)&31)<<8) if ((word>>10)&7)<=4 else word
            model=(word&~0x1f00)|((c+1 if c<20 else c)<<8)
            assert rawnext==model and (word^model)&~0x1f00==0
    # Coordinate reader 0122ADE0 mode 1 uses 144x128 tile bitmap, mode 0 a dynamic bitmap; mode 2 returns 0.
    coords=[]
    for y in range(128):
        for x in range(144):
            byte=(x+y*144)>>3;bit=x&7
            assert 0<=byte<2304 and bit==((x+y*144)&7)
            coords.append((x,y,byte,bit))
    assert len({(a[2],a[3]) for a in coords})==18432
    # The other Bit24 OR is on object+0x20, not the known flower wrapper+0xC.
    check(0x012303A4,"ldr","w8, [x19, #0x20]")
    check(0x012303AC,"orr","w8, w8, #0x1000000")
    check(0x012303B4,"str","w8, [x19, #0x20]")
    windows={"gold_setter_direct_caller":win(0x022C28C0,0x022C2A30),"bit23_getter_direct_caller":win(0x022ADD00,0x022ADE00),"coordinate_bitmap_call_1":win(0x011C7DC0,0x011C7E90),"coordinate_bitmap_call_4":win(0x022B3F40,0x022B4020),"score_gate":win(0x012169BC,0x01216A30),"coordinate_bitmap_function":win(0x0122ADE0,0x0122AF70)}
    for k,v in windows.items():print("NATIVE_BLOCK",k,json.dumps([r["va"]+" "+r["instruction"]+(" -> "+r["target"] if "target" in r else "") for r in v]))
    # Scope candidate scan to original plant region. This is not exhaustive over all native text.
    candidates=[]
    for a in range(0x0124C000,0x01250000,4):
        try:i=ins(a)
        except StopIteration:continue
        if i.mnemonic not in ("orr","and","bic","bfi","bfxil","ubfx","lsl","lsr","tbz","tbnz"):continue
        ims=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
        if any((n&0xffffffff) in (0x800000,0xff7fffff,0x7fe000,0xff801fff,0x1f00,0xffffe0ff,0x1000000) for n in ims) or (i.mnemonic in ("ubfx","bfi","bfxil") and tuple(ims[:2]) in ((8,5),(13,10),(23,1),(24,1))) or (i.mnemonic in ("tbz","tbnz") and ims and ims[0] in (23,24)):
            candidates.append({"site":va(i.address),"instruction":i.mnemonic+" "+i.op_str,"context":win(a-16,a+28)})
    print("STATE_CANDIDATES",json.dumps([{"site":r["site"],"instruction":r["instruction"]} for r in candidates]))
    dest=out/"flower_instance_v28.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE flower_score_probability(counter_raw INTEGER,bitmap_count INTEGER,regulation_increment INTEGER,accepted_uint32_values INTEGER NOT NULL,denominator INTEGER NOT NULL,PRIMARY KEY(counter_raw,bitmap_count,regulation_increment),FOREIGN KEY(counter_raw,bitmap_count,regulation_increment) REFERENCES flower_native_score(counter_raw,bitmap_count,regulation_increment)); CREATE TABLE flower_counter_increment(counter_raw INTEGER PRIMARY KEY,updated_counter INTEGER NOT NULL);")
        rows=[(c,n,b,hits(s),N) for c,n,b,s in db.execute("SELECT counter_raw,bitmap_count,regulation_increment,raw_score FROM flower_native_score")]
        assert len(rows)==704
        db.executemany("INSERT INTO flower_score_probability VALUES(?,?,?,?,?)",rows)
        db.executemany("INSERT INTO flower_counter_increment VALUES(?,?)",[(c,c+1 if c<20 else c) for c in range(32)])
        db.execute("UPDATE flower_free_param_field SET evidence=? WHERE bit_start=8",("0124F59C read; 012168B0..C4 and 01216908..1C increment only c<20",))
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"flower_v28_native_evidence.json",{"code_sha256":sha(code),"coordinate_reader_sha256":source_sha,"windows":windows,"state_candidates":candidates,"coordinate_bitmap":{"width":144,"height":128,"bytes":2304,"mode1":"DAT_0514DA88","mode0":"dynamic bitmap","mode2":"returns zero","producer_verified":False},"other_bit24_or":{"site":"0x012303AC","offset":32,"flower_identity_verified":False},"runtime_verified":False})
    report={"schema":"acnh-item-resource-v2.8","score_probability_rows":len(rows),"uniform_uint32_gate_verified":True,"probability_boundary_vectors":226,"counter_vectors":32*256,"counter_increment_upper_limit":20,"coordinate_bitmap_cells":len(coords),"coordinate_bitmap_bytes":2304,"state_candidates":len(candidates),"database_sha256":sha(dest.read_bytes()),"gold_watering_action_verified":False,"bitmap_producer_verified":False,"daily_total_probability_verified":False,"disk_save_verified":False,"tool_durability_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
