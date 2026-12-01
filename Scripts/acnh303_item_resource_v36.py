#!/usr/bin/env python3
"""V3.6 static native break animation, clear and EventFlow dispatch."""
import argparse,hashlib,json,sqlite3,struct
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v35.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.5"
    assert sha(src.read_bytes())==prev["database_sha256"]=="3d4abf5abe854e2ac76d4135149b72cdd4142272ba5580e0fcf4696bf7f6da43"
    sources={}
    for p,h in (("04/02480498.c","0ec9c1367a141da3ee368a0aabf71fada51ca529"),("0e/02480ee8.c","9016738895ef5339a99a4ae26fee027c91f52222"),("02/024802e4.c","376869e720113251a9758dc658a59420f7d8f57b")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    def scan(lo,hi,target):
        return [a for a in range(lo,hi,4) if bl_target(struct.unpack_from("<I",code,a-BASE-start)[0],a-BASE)==target-BASE]
    edgespec=[(0x02480498,0x02480EE8,0x017081D0,"animation request"),(0x02480498,0x02480EE8,0x024802E4,"animation milestone clear"),(0x02480498,0x02480EE8,0x038D1270,"format ToolBreak_%s"),(0x02480498,0x02480EE8,0x02328D9C,"event request"),(0x02480EE8,0x02480FB0,0x027533A8,"clear ForceToolBreakDemo"),(0x02480EE8,0x02480FB0,0x024802E4,"pending clear on exit"),(0x024802E4,0x02480498,0x02326130,"submit empty record"),(0x024802E4,0x02480498,0x02308EB4,"break telemetry")]
    edges=[]
    for lo,hi,target,role in edgespec:
        sites=scan(lo,hi,target);assert sites,(hex(lo),hex(target))
        edges.extend((hex(lo),hex(target),hex(a),role) for a in sites)
    assert raw(0x040CAFD4-BASE,17)==b"Player_ToolBreak\0"
    # Resolve the original table through RELA/RELR, without inferring enum indices from resource row order.
    def pointer(p):
        r=rel.get(p)
        if r and r.get("symbol")==0 and r.get("type") in (1027,"RELR"):return r["addend"]
        try:return int.from_bytes(raw(p,8),"little")
        except (ValueError,IndexError,struct.error):return None
    def string(p):
        if p is None:return None
        try:
            b=raw(p,96).split(b"\0",1)[0]
            return b.decode("ascii") if b and all(32<=x<127 for x in b) else None
        except (ValueError,IndexError,struct.error,UnicodeError):return None
    tablebase=pointer(0x04BB4678-BASE);suffixes=[]
    if tablebase:
        for i in range(0x75):
            slot=tablebase+0x370+8*i;p=pointer(slot);s=string(p)
            suffixes.append({"native_index":i,"slot":va(slot),"target":va(p) if p else None,"suffix":s})
    entries={"Axe","Scoop","Watering","Net","Slingshot","FishingRod"}
    matches=[r for r in suffixes if r["suffix"] in entries]
    # Do not assert enum mapping unless six distinct labels have actual readable pointers.
    verified={r["suffix"] for r in matches}==entries and len(matches)==6
    dest=out/"item_instance_v36.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE tool_break_native_edge(function_va TEXT,target_va TEXT,call_va TEXT PRIMARY KEY,role TEXT); CREATE TABLE tool_break_dispatch_candidate(native_index INTEGER PRIMARY KEY,slot_va TEXT,target_va TEXT,suffix TEXT,event_entry TEXT); CREATE TABLE tool_break_context_field(offset INTEGER PRIMARY KEY,width INTEGER,mask INTEGER,role TEXT);")
        db.executemany("INSERT INTO tool_break_native_edge VALUES(?,?,?,?)",edges)
        db.executemany("INSERT INTO tool_break_dispatch_candidate VALUES(?,?,?,?,?)",[(r["native_index"],r["slot"],r["target"],r["suffix"],"ToolBreak_"+r["suffix"]) for r in matches])
        db.executemany("INSERT INTO tool_break_context_field VALUES(?,?,?,?)",[(0x17cc,4,1,"pending equipment clear bit; cleared at animation marker or exit"),(0x17d0,4,0x100,"event request pending; cleared on request success"),(0x1900,8,None,"event item record"),(0x190c,1,None,"animation variant/status byte"),(0x9c0,4,None,"frame counter compared against native animation parameters"),(0x9c4,1,1,"initial action gate")])
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    windows={hex(a):win(a,b) for a,b in ((0x024802E4,0x02480498),(0x024808B0,0x02480BD0),(0x02480EE8,0x02480FB0))}
    print("BREAK_STATE_EDGES",json.dumps(edges))
    print("DISPATCH_TABLE",json.dumps({"table_base":va(tablebase) if tablebase else None,"suffixes":suffixes,"matches":matches,"verified":verified}))
    for k,v in windows.items():print("BREAK_STATE_BLOCK",k,json.dumps(v))
    dump(out/"tool_v36_native_evidence.json",{"decompile_sha256":sources,"code_sha256":sha(code),"edges":edges,"windows":windows,"dispatch_candidates":suffixes,"dispatch_table_verified":verified,"break_state_to_empty_submission_static":True,"runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.6","native_call_edges":len(edges),"dispatch_matches":len(matches),"dispatch_table_verified":verified,"context_fields":6,"database_sha256":sha(dest.read_bytes()),"break_state_to_empty_submission_static":True,"runtime_verified":False,"disk_save_verified":False,"studio_integrated":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
