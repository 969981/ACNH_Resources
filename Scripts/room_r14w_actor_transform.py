#!/usr/bin/env python3
"""R14W: byte-checked direct callers and conditional actor-center candidates."""
import argparse, hashlib, json, struct, collections
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
import acnh303_r100_nso_decode as dec
from acnh303_round11_elf_xref import parse_elf, get_bytes_va
BASE=0x100000
TARGETS={0x01473944:"actor_size",0x01afb1a0:"size_fields",0x017f7a50:"bounds_producer",0x017f7884:"dynamic_bounds",0x01a4fa00:"scene_bounds_getter",0x0153dfac:"wall_actor_a",0x0153e274:"wall_actor_b",0x0093a950:"height_registry",0x0153a17c:"controller_factory",0x017ba710:"bounds_dispatch",0x015bc77c:"height_correction",0x015cb668:"height_interpolation"}
PINS={"wall_inputs.json":"2acd85beacbc21a07218665e9d75579256bc1eb198339624b5f3b9eab6278dea","FurniturePlacementCore.v1.json":"9c1a700e981451173c5c882f04ae51eebf68234058b0f2e7cd35125e8394a2b2"}
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):
    b=p.read_bytes();assert sha(b)==PINS[p.name],p
    return json.loads(b)
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def main(root,walls,catalog,out):
    out.mkdir(parents=True,exist_ok=True)
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root);es=parse_elf(elf)
    assert len(rel)==380793
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def matched(va,n):
        b=raw(va-BASE,n);assert len(b)==n and get_bytes_va(elf,es,va-BASE,n)==b,hex(va)
        return b
    def window(va,n):
        b=matched(va,n)
        return {"sha256":sha(b),"rows":[{"va":hex(i.address),"bytes":i.bytes.hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(b,va)]}
    windows={hex(a):window(a,n) for a,n in [(0x01473944,0x100),(0x0153dfac,0x2c8),(0x0153e274,0x43c),(0x017f7884,0x1cc),(0x01afb1a0,0x330),(0x0093a950,0x2b0)]}
    # Scan aligned direct B/BL encodings in authenticated text. A hit is not
    # a proven function boundary, indirect xref or field-write attribution.
    start,code=mapped[0];assert segments[0]["type"]=="text"
    hits=collections.defaultdict(list)
    for off,(word,) in enumerate(struct.iter_unpack("<I",code[:len(code)//4*4])):
        opcode=word&0xfc000000
        if opcode not in (0x94000000,0x14000000):continue
        imm=word&0x3ffffff
        if imm&0x2000000:imm-=0x4000000
        va=start+BASE+off*4;target=va+imm*4
        if target in TARGETS:
            lo=max(start+BASE,va-0x60);hi=min(start+BASE+len(code),va+0x84)
            hits[TARGETS[target]].append({"va":hex(va),"target":hex(target),"kind":"bl" if opcode==0x94000000 else "b","context":window(lo,hi-lo)})
    # Capture relocation-backed pointers to known wall functions for vtable
    # investigation; pointer identity alone does not establish actor class.
    pointers=[]
    for slot,r in rel.items():
        if r.get("symbol")==0 and r.get("addend") is not None and r["addend"]+BASE in TARGETS:
            pointers.append({"slot":hex(slot+BASE),"target":hex(r["addend"]+BASE),"relocation_type":r["type"]})
    save(out/"native_windows.json",windows);save(out/"direct_call_candidates.json",dict(hits));save(out/"pointer_candidates.json",pointers)
    # Four related controller tables, proven by relocation archive replay.
    bases=[0x049a79d8,0x049a7b00,0x049a7c28,0x049a7d50]
    def ptr(va):
        r=rel[va-BASE];b=matched(va,8)
        assert r["type"]=="RELR" and r["symbol"]==0 and int.from_bytes(b,"little")==r["addend"]
        return r["addend"]+BASE
    tables=[]
    for j,base in enumerate(bases):
        alias=0x04bbd438+j*8
        assert ptr(alias)==base-16
        slots=[ptr(base+i*8) for i in range(35)]
        tables.append({"got":hex(alias),"vptr_candidate":hex(base),"slots":{hex(i*8):hex(x) for i,x in enumerate(slots)}})
    assert sum(len({t["slots"][hex(i*8)] for t in tables})==1 for i in range(35))==25
    assert [t["slots"]["0xf8"] for t in tables]==["0x1538ea8","0x153afb0","0x153ccd8","0x153e274"]
    save(out/"controller_tables.json",tables)
    # Find ADRP + unsigned 64-bit LDR / ADD address candidates. This is a
    # syntactic scan, not register-liveness analysis or exhaustive xrefs.
    addresses={0x04bbd438,0x04bbd440,0x04bbd448,0x04bbd450,0x04bb27a8,0x04bb5ce0,0x0519d040,0x05292338}
    pages={a&~0xfff for a in addresses}
    got_hits=[]
    for off,(word,) in enumerate(struct.iter_unpack("<I",code[:len(code)//4*4])):
        if word&0x9f000000!=0x90000000:continue
        va=start+BASE+off*4
        imm=((word>>5)&0x7ffff)<<2|((word>>29)&3)
        if imm&0x100000:imm-=0x200000
        page=(va&~0xfff)+(imm<<12)
        if page not in pages:continue
        rd=word&31
        for delta in range(1,9):
            k=(off+delta)*4
            if k+4>len(code):break
            w=struct.unpack_from("<I",code,k)[0]
            if ((w>>5)&31)!=rd:continue
            if w&0xffc00000==0xf9400000:
                address=page+((w>>10)&0xfff)*8
                mode="ldr64"
            elif w&0xff800000==0x91000000:
                address=page+(((w>>10)&0xfff)<<(12 if w&(1<<22) else 0))
                mode="add64"
            else:continue
            if address in addresses:
                lo=max(start+BASE,va-0x40);hi=min(start+BASE+len(code),va+delta*4+0x84)
                got_hits.append({"adrp":hex(va),"consumer":hex(va+delta*4),"address":hex(address),"mode":mode,"context":window(lo,hi-lo)})
    save(out/"controller_scene_reference_candidates.json",got_hits)
    # Byte-checked windows for the missing controller implementations.
    for va in (0x01538ea8,0x0153afb0,0x0153ccd8,0x0153b170,0x0153df48,0x0153d1d4,0x0153bf40):
        windows[hex(va)]=window(va,0x100)
    # R14Z: expand windows to adjacent known entry boundaries; these
    # are bounded byte ranges, not claims of complete CFG coverage.
    for va,n in [(0x01538ea8,0x174),(0x0153afb0,0x1c0),(0x0153b170,0x6b8),(0x0153ccd8,0x118),(0x0153a17c,0x2b0),(0x00705c50,0x160),(0x0099aad0,0x200),(0x015bc77c,0x240),(0x015cb668,0x260),(0x0093b024,0x120)]:
        windows[hex(va)]=window(va,n)
    save(out/"native_windows.json",windows)
    # R15D: bounded owner-neighborhood scan. Offset match does not establish
    # owner identity; include paired stores and overlapping qword stores.
    owner_window=window(0x0146cc00,0x3e84)
    owner_writes=[]
    import re
    pattern=re.compile(r"^((?:stp|str|stur|stnp)(?:b|h)?) +(.+), \[x([0-9]+), #(-?0x[0-9a-f]+|-?[0-9]+)\]")
    for ins in owner_window["rows"]:
        m=pattern.search(ins["instruction"])
        if not m:continue
        off=int(m.group(4),0)
        regs=m.group(2).split(", ")
        widths={"w":4,"x":8,"s":4,"d":8,"q":16,"b":1,"h":2}
        n=sum(widths.get(reg[0],0) for reg in regs)
        if m.group(1).endswith("b"):n=1
        elif m.group(1).endswith("h"):n=2
        if any(off<=x<off+n for x in (0x2a4,0x2d0,0xa90,0x68)):
            owner_writes.append(ins)
    save(out/"owner_neighborhood_window.json",owner_window)
    save(out/"owner_field_write_candidates.json",owner_writes)
    rows=load(walls);cat={r["item_id"]:r for r in load(catalog)}
    assert len(rows)==608 and len(cat)==11178
    assert len({(p["npc"],p["ordinal"]) for p in rows})==608
    results=[];counts=collections.Counter()
    for p in rows:
        c=cat[p["item_id"]];w,h=c["half_cells"]
        # Size getter does not require a floor support place enum.
        # Restrict to clear instance bits, identity lookup and non-special kind.
        # Static dimensions remain conditional on row/actor provenance.
        eligible=(not p["is_room_marker"] and c["ordinary_instance_profile"]["kind_can_ftr"] and not (p["system_param"]&0x3c) and p["additional_param"]==0 and c["kind_enum"] not in (164,166) and min(w,h)>0)
        q={"npc":p["npc"],"item_id":p["item_id"],"ordinal":p["ordinal"],"layer":p["layer"],"anchor":[p["unit_x"],p["unit_z"]],"static_size_half_cells":[w,h],"conditional_actor_center":None,"native_xyz":None,"runtime_verified":False}
        if eligible:
            q["conditional_actor_center"]=[5*(p["unit_x"]+w/2),0,5*(p["unit_z"]+h/2)]
            counts["candidate"]+=1
            if (w,h)!=(1,1):counts["different_from_cell_center"]+=1
        else:counts["excluded_marker" if p["is_room_marker"] else "excluded_profile"]+=1
        results.append(q)
    assert sum(counts[k] for k in ("candidate","excluded_marker","excluded_profile"))==608
    assert (counts["candidate"],counts["different_from_cell_center"],counts["excluded_marker"],counts["excluded_profile"])==(538,538,20,50)
    for w,h in [(1,1),(2,2),(4,2),(4,4),(6,4)]:
        for a in (-7,0,26,37):
            assert (a*5+(a+w-1)*5+5)*.5==5*(a+w/2)
            assert (a*5+(a+h-1)*5+5)*.5==5*(a+h/2)
    save(out/"wall_actor_center_candidates.json",results)
    report={"source_elf_sha256":sha(elf),"source_nso_sha256":sha(nso),"direct_call_candidates":{v:len(hits[v]) for v in TARGETS.values()},"relocated_pointer_candidates":len(pointers),"controller_table_count":len(tables),"controller_scene_reference_candidates":len(got_hits),"native_window_count":len(windows),"wall_records":608,"center_counts":dict(counts),"wall_native_xyz_verified":0,"native_support_height_verified":0,"runtime_verified":False}
    save(out/"report.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--walls",type=Path,required=True);p.add_argument("--catalog",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.root.resolve(),a.walls,a.catalog,a.out)
