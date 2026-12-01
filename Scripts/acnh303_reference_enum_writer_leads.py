#!/usr/bin/env python3
"""META-107: relocation alias scan and bounded enum writer chain candidates."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from bisect import bisect_right
from pathlib import Path
from collections import Counter,defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import adrp_target,add_imm,ldr_uimm,bl_target
from acnh303_itemparam_field_recovery import candidates
BASE=0x100000
DOMAINS={"filter_21":0x5326c20,"kind_189":0x5326ec0,"secondary_318":0x5327190}
# Control reference: known season converter from the prior passed study.
TARGETS={**DOMAINS,"season_control":0x53271b0}

def sha(b):return hashlib.sha256(b).hexdigest()

def build(root,out):
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    start,code=mapped[0];end=start+len(code)
    listing=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c"],cwd=root,text=True)
    files={int(m.group(1),16):s for s in listing.splitlines() if (m:=re.search(r"/([0-9a-f]{8})\.c$",s))}
    starts=sorted(files)
    def owner(va):
        j=bisect_right(starts,va)-1
        return starts[j] if j>=0 else None
    targets={v-BASE:(k,"descriptor") for k,v in TARGETS.items()}
    targets.update({v+8-BASE:(k,"pointer_field") for k,v in TARGETS.items()})
    aliases={a:targets[r["addend"]] for a,r in rel.items()
             if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in targets}
    assert aliases[0x04bc01b0-BASE]==("season_control","descriptor")
    pages={a&~0xfff for a in aliases};pages|={p-4096 for p in pages}
    # Gather exact address-forming candidates to relocated slots, including
    # globally (not just the previously studied loader window).
    hits={}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code[:len(code)//4*4])):
        a=start+j*4;pg=adrp_target(w,a)
        if pg is None or pg not in pages:continue
        for q in range(a+4,min(a+64,end),4):
            x=struct.unpack_from("<I",code,q-start)[0]
            op=add_imm(x) or ldr_uimm(x)
            if not op or op["rn"]!=w&31:continue
            slot=pg+op["imm"]
            if slot not in aliases:continue
            name,role=aliases[slot]
            hits[(q,slot)]=dict(domain=name,slot_role=role,slot_va=hex(slot+BASE),adrp_va=hex(a+BASE),
                access_va=hex(q+BASE),owner_va=hex(owner(q+BASE)) if owner(q+BASE) is not None else None,
                source_path=files.get(owner(q+BASE)),raw_hex=code[q-start:q-start+4].hex(),
                status="bounded_relocated_address_pair_candidate")
    assert (0x01a81b14-BASE,0x04bc01b0-BASE) in hits,"known season loader control not recovered"
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    defs=json.loads((root/"Research/ItemMetadataReadable/ItemParam.field_dictionary_v11.json").read_text())
    fieldnames={int(f["hash"],16):f["exact_name"] or "unknown" for f in defs["fields"] if f["declared_type"]=="hshCstringRef"}
    # Restrict detailed windows to original item loader neighborhood; retain
    # every global alias hit in artifact, but do not label arbitrary nearby
    # stores as actual writes through the alias.
    focus=[]
    for (q,slot),r in sorted(hits.items()):
        va=q+BASE
        if not 0x01a50000<=va<0x01ad0000:continue
        lo=max(start,q-0x100);hi=min(end,q+0x180)
        ins=list(cs.disasm(raw(lo,hi-lo),lo))
        stores=[dict(va=hex(i.address+BASE),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex())
                for i in ins if i.mnemonic.startswith("st") and i.address>=q]
        if not any(x["instruction"].startswith("strh ") for x in stores):continue
        ll=max(start,q-0x1800);hh=min(end,q+0x100)
        hashes=[dict(field_crc32=f"{k:08X}",field_name=fieldnames[k],movz_va=hex(ll+a+BASE),movk_va=hex(ll+b+BASE),distance=va-(ll+b+BASE),reg=reg)
                for k,reg,a,b in candidates(raw(ll,hh-ll),set(fieldnames))]
        calls=[dict(va=hex(i.address+BASE),target=hex(t+BASE),source_path=files.get(t+BASE))
               for i in ins if (t:=bl_target(int.from_bytes(i.bytes,"little"),i.address)) is not None]
        focus.append({**r,"stores":stores,"hash_candidates":sorted(hashes,key=lambda x:abs(x["distance"]))[:12],"nearby_calls":calls,
            "instructions":[dict(va=hex(i.address+BASE),instruction=i.mnemonic+" "+i.op_str,raw_hex=i.bytes.hex()) for i in ins]})
    report=dict(schema="acnh-reference-enum-writer-leads-v1",
                aliases=[dict(slot_va=hex(a+BASE),domain=k,role=role,descriptor_target=hex(rel[a]["addend"]+BASE)) for a,(k,role) in sorted(aliases.items())],
                access_counts=dict(Counter(r["domain"] for r in hits.values())),
                loader_window_counts=dict(Counter(r["domain"] for r in focus)),
                loader_focus=[{k:v for k,v in r.items() if k!="instructions"} for r in focus],
                positive_control_verified=True,writer_dataflow_verified=False,runtime_verified=False,
                source_sha256={"ELF":sha(elf),"NSO":sha(nso)})
    out.mkdir(parents=True,exist_ok=False)
    (out/"enum_writer_leads.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    (out/"enum_alias_accesses.json").write_text(json.dumps(list(hits.values()),ensure_ascii=False,indent=2)+"\n")
    (out/"enum_loader_windows.json").write_text(json.dumps(focus,ensure_ascii=False,indent=2)+"\n")
    print("ENUM_WRITER_LEADS",json.dumps(report,ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();build(a.root,a.out)
