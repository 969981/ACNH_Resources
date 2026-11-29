#!/usr/bin/env python3
"""ADB original matched NSO/ELF XREFs for kind-map and pickup/stack paths.
Bounded address formation leads, not whole-program dataflow or runtime proof.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from acnh303_item_capability_xrefs import branch_target, BASE

# Ghidra VA, not Main RVA; alias and direct globals kept distinct.
GLOBALS = (0x04BC00C8, 0x05326EC0, 0x05326EC8, 0x04BC0148, 0x04BC0288, 0x0532A7A0, 0x0532A7C8, 0x04BC02E0)
TARGETS = (0x01B14730,0x0277E788,0x0277E8B4,0x0277E9E0,0x016E49E4,
           0x0277E56C,0x0124C1E8,0x01B09000,0x0232697C,0x025579BC,
           0x02677890,0x0267BA70,0x01AF0020,0x01AF02D0,0x027FAA50,
           0x0242E2CC,0x026738B0,0x02673A50,0x027FE840,0x027FC440,
           0x02805B60,0x02806344,0x02677C70,0x01AEDD20,0x01AF0964,
           0x01A5A3E8,0x01A59500,0x01B14990,0x01AF2610,0x0277D6C4,
           0x01AED730,0x01AF28AC,0x01AF2E60,0x02806010,0x0277D7B4,
           0x01B032D0,0x02582D8C,0x02583354,0x01B04F00,0x028BCB18,
           0x02813DF0,0x0277C210,0x01ADAB50,0x01AFD600,0x01AFCFA0,0x01AE4D10,0x01AFA2DC,0x01AFC110,0x01B09F44,0x01AEDF10,0x027FF9E0,0x01AD7260,0x01AF4C7C,0x01AFDCC4,0x01AFDD70,0x01AFDE50,0x01B006B0,0x01AE4840,0x03853B94)
def sha(b): return hashlib.sha256(b).hexdigest()
def run(root,out):
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adrp_target,adr_target,add_imm,ldr_uimm
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    elf,nso,mapped,segments,raw,tags,rel=dec.decode(root)
    es=parse_elf(elf); base=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0];end=start+len(code)
    assert len(code)%4==0
    executable=[s for s in es if s["flags"]&1]
    for off in range(0,len(code),4096):
        b=code[off:off+4096]
        assert get_bytes_va(elf,executable,base+start+off,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def window(pc,before=16,after=48):
        lo,hi=max(start,pc-before),min(end,pc+after)
        return [{"va":hex(i.address+BASE),"bytes":bytes(i.bytes).hex(),
                 "mnemonic":i.mnemonic,"operands":i.op_str}
                for i in cs.disasm(code[lo-start:hi-start],lo)]
    orig={a-BASE for a in GLOBALS}
    alias={}
    for slot,rr in rel.items():
        if rr.get("symbol")==0 and rr.get("type") in ("RELR",1027) and rr.get("addend") in orig:
            alias[slot]=rr["addend"]
        if slot in orig and rr.get("symbol")==0 and rr.get("type") in ("RELR",1027) and isinstance(rr.get("addend"),int):
            alias[slot]=rr["addend"]
    addresses=orig|set(alias)|set(alias.values())
    addresses|={a+8 for a in list(addresses)}
    pages={a&~4095 for a in addresses}
    targets={a-BASE for a in TARGETS}
    assert all(start<=a<end for a in targets)
    refs=[]; branches=[]; seen=set()
    # Look for a MOVZ+MOVK pair materializing ItemParam's class CRC column key.
    # Bounded, same-register candidates only, not proof of reaching definition.
    hash_refs=[]
    key=0x5270EB75
    low,high=key&0xffff,key>>16
    def add_ref(pc,site,a,form):
        key=(pc,site,a)
        if key in seen:return
        seen.add(key)
        ctx=window(site,24,80)
        refs.append({"site_va":hex(pc+BASE),"consumer_va":hex(site+BASE),
                     "formed_va":hex(a+BASE),"form":form,"context":ctx,
                     "store_mnemonic_in_window":any(i["mnemonic"].startswith(("str","stp","stur")) for i in ctx),
                     "writer_proven":False})
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        pc=start+j*4
        if (w&0x7f800000)==0x52800000 and ((w>>5)&0xffff)==low and ((w>>21)&3)==0:
            for step in range(1,9):
                off=(j+step)*4
                if off+4>len(code):break
                f=struct.unpack_from("<I",code,off)[0]
                if (f&0x7f800000)==0x72800000 and ((f>>5)&0xffff)==high and ((f>>21)&3)==1 and (f&31)==(w&31):
                    hash_refs.append({"site_va":hex(pc+BASE),"consumer_va":hex(pc+4*step+BASE),"context":window(pc,16,64),"field_consumer_proven":False})
        t=branch_target(w,pc)
        if t in targets:
            branches.append({"site_va":hex(pc+BASE),"target_va":hex(t+BASE),
                             "bytes":struct.pack("<I",w).hex(),"context":window(pc)})
        a=adr_target(w,pc)
        if a in addresses:add_ref(pc,pc,a,"ADR")
        page=adrp_target(w,pc)
        if page not in pages:continue
        rd=w&31
        for step in range(1,7):
            off=(j+step)*4
            if off+4>len(code):break
            f=struct.unpack_from("<I",code,off)[0]
            add=add_imm(f);ldr=ldr_uimm(f)
            if add and add["rn"]==rd:
                a=page+add["imm"]
                if a in addresses:add_ref(pc,pc+4*step,a,"ADRP_ADD")
            if ldr and ldr["rn"]==rd:
                a=page+ldr["imm"]
                if a in addresses:add_ref(pc,pc+4*step,a,"ADRP_LDR")
            # STR unsigned immediate (integer 32/64-bit), base register.
            if (f&0xFFC00000) in (0xB9000000,0xF9000000) and ((f>>5)&31)==rd:
                scale=8 if (f&0xFFC00000)==0xF9000000 else 4
                a=page+((f>>10)&0xfff)*scale
                if a in addresses:add_ref(pc,pc+4*step,a,"ADRP_STR")
    # Focus on the exact hash lead and nearby call edges; retain original bytes.
    focus=[]
    for h in hash_refs:
        pc=int(h["site_va"],16)-BASE
        ctx=window(pc,96,256)
        edges=[]
        for ins in ctx:
            va=int(ins["va"],16)-BASE
            w=struct.unpack("<I",bytes.fromhex(ins["bytes"]))[0]
            dest=branch_target(w,va)
            if dest is not None:
                edges.append({"site_va":ins["va"],"target_va":hex(dest+BASE),
                              "mnemonic":ins["mnemonic"]})
        focus.append({"hash_site_va":h["site_va"],"consumer_va":h["consumer_va"],
                      "instructions":ctx,"nearby_branch_candidates":edges,
                      "field_consumer_proven":False})
    # An address formed through ADR/ADRP+ADD can be used by a later store.
    # This bounded syntactic scan intentionally does not claim register liveness,
    # object identity, reachability, or array-content writes.
    import re
    indirect=[]
    for x in refs:
        if x["form"] not in ("ADR","ADRP_ADD","ADRP_LDR"):continue
        site=int(x["consumer_va"],16)-BASE
        ins=window(site,0,68)
        if not ins:continue
        reg=ins[0]["operands"].split(",",1)[0].strip()
        if not re.fullmatch(r"x[0-9]+",reg):continue
        for op in ins[1:]:
            if op["mnemonic"].startswith(("str","stp","stur","stlr")) and re.search(r"\["+reg+r"(?:,|\])",op["operands"]):
                indirect.append({"address_site":x["consumer_va"],"formed_va":x["formed_va"],
                                 "form":x["form"],"register":reg,"store":op,
                                 "writer_proven":False})
    # Fixed follow-up addresses derived from successful run 46213595877.
    # Keep Ghidra VA and NSO-relative address distinct in every record.
    writer_focus=[]
    for va in (0x01A684C8,0x01A74618,0x01A74804):
        pc=va-BASE
        writer_focus.append({"site_va":hex(va),"instructions":window(pc,144,128),
                             "writer_proven":False})
    # Full contiguous interval from field load through the indexed halfword store.
    # The decoder uses NSO-relative PCs; normalize direct/conditional branch operands
    # in the exported evidence separately rather than treating them as Ghidra VAs.
    chain=window(0x01A74108-BASE,0,0x01A74620-0x01A74108)
    call_focus={}
    for target in (0x01AF0964,0x01AEDD20,0x027FE840,0x027FAA50,0x0232697C,0x0242E2CC):
        rows=[x for x in branches if int(x["target_va"],16)==target]
        call_focus[hex(target)]=[{"site_va":x["site_va"],"instructions":window(int(x["site_va"],16)-BASE,40,48)} for x in rows]
    # Two native enum label domains: Japanese inline table and alternate GOT table.
    import zlib
    def relptr(slot):
        rr=rel.get(slot)
        if not rr or rr.get("symbol")!=0 or rr.get("type") not in ("RELR",1027):
            raise ValueError(f"no supported relative relocation at {slot:#x}")
        ptr=rr.get("addend")
        if not isinstance(ptr,int):raise ValueError("missing relocation addend")
        return ptr
    def extract(table_rva,count=189):
        labels=[]
        for index in range(count):
            slot=table_rva+index*8
            try:
                ptr=relptr(slot)
                buf=bytearray()
                for j in range(256):
                    b=raw(ptr+j,1)
                    if b==bytes(1):break
                    buf.extend(b)
                else:raise ValueError("unterminated string")
                labels.append({"index":index,"slot_va":hex(slot+BASE),"string_va":hex(ptr+BASE),
                    "label":buf.decode("utf-8"),"crc32":zlib.crc32(buf)&0xffffffff})
            except (ValueError,UnicodeError) as e:
                labels.append({"index":index,"slot_va":hex(slot+BASE),"error":str(e)})
        return {"table_va":hex(table_rva+BASE),"rows":labels,
            "resolved":sum("label" in x for x in labels),"runtime_verified":False}
    table_report=extract(0x491cb20+0x1260)
    try:
        alternate_report=extract(relptr(0x04bb8f90-BASE)+0x830)
    except ValueError as e:
        alternate_report={"resolved":0,"rows":[],"error":str(e),"runtime_verified":False}
    # 01A88150 selects the alternate domain. Verify against both columns,
    # never infer which string domain solely from matching row count.
    import csv
    kind_path=root/"UnPack/1/Bcsv/ItemKind.csv"
    if kind_path.exists():
        with kind_path.open(encoding="utf-8-sig",newline="") as fh:
            expected=list(csv.DictReader(fh))
        for tr in (table_report,alternate_report):
            tr["csv_count"]=len(expected)
            for domain,col in (("english","hash_87BF00E8"),("japanese","hash_036E8EBE")):
                tr[domain+"_order_matches"]=sum(x.get("label")==row[col] for x,row in zip(tr["rows"],expected))
                tr[domain+"_set_matches"]=len(set(x["label"] for x in tr["rows"] if "label" in x)&set(row[col] for row in expected))
            tr["distinct_crc32"]=len(set(x["crc32"] for x in tr["rows"] if "crc32" in x))
    parameter_globals={}
    for va in (0x04BC0148,0x04BC0288,0x0532A7A0,0x0532A7C8,0x04BC02E0):
        rv=va-BASE
        candidates={va,va+8}
        if rv in alias:
            candidates|={alias[rv]+BASE,alias[rv]+BASE+8}
        ar=[x for x in refs if int(x["formed_va"],16) in candidates]
        parameter_globals[hex(va)]={"aliases":[hex(x) for x in sorted(candidates)],"references":ar}
    parameter_windows=[]
    for va in (0x01A7B568,0x01A7BB88,0x01A92C60,0x01A92D60,0x01A966E8,0x01A96704,0x01A970E8,0x01A97104):
        parameter_windows.append({"site_va":hex(va),"instructions":window(va-BASE,128,160)})
    parameter_chains={}
    for name,lo,hi in (("outfit",0x01A7AF00,0x01A7B590),("six_type",0x01A95D00,0x01A96710),("remake_capability",0x01AAC400,0x01AAD3AC),("remake_capability_cold",0x01AADE40,0x01AAE350),("remake_eleven",0x01AAD3AC,0x01AAD5A0),("remake_eleven_full",0x01AAD5A0,0x01AADE40)):
        parameter_chains[name]=window(lo-BASE,0,hi-lo)
    variant_calls={hex(a):[{"site_va":b["site_va"],"instructions":window(int(b["site_va"],16)-BASE,16,80)} for b in branches if int(b["target_va"],16)==a] for a in (0x01AFD600,0x01AD7260,0x01AFCFA0,0x01AF4C7C,0x01ADAB50,0x01AFDCC4,0x01AFDD70,0x01AFDE50,0x01B006B0,0x01AE4840,0x03853B94)}
    mode_refs=parameter_globals["0x4bc02e0"]["references"]
    for x in mode_refs:
        print("ADB_REMAKE_MODE_REF",json.dumps(x,separators=(",",":")))
    parameter_labels={
        "outfit_inline":extract(0x4928e80+0xbe0,162),
        "outfit_alternate":extract(relptr(0x04bbe238-BASE)+0x760,162),
        "six_type_a":extract(0x4932a90+0x38,6),
        "six_type_b":extract(0x4932a30+0x30,6),
        "remake_property_en":extract(0x04a1e688-BASE,11),
        "remake_property_jp":extract(relptr(0x04bc01d0-BASE)+0x80,11)}
    for name,tr in parameter_labels.items():
        print("ADB_PARAMETER_LABELS",json.dumps({"name":name,**tr},ensure_ascii=False,separators=(",",":")))
    assert all(parameter_labels[k]["resolved"]==11 for k in ("remake_property_jp","remake_property_en"))
    assert parameter_labels["outfit_inline"]["resolved"]==162
    assert parameter_labels["outfit_alternate"]["resolved"]==162
    assert all(parameter_labels[k]["resolved"]==6 for k in ("six_type_a","six_type_b"))
    focused={"variant_calls":variant_calls,"parameter_labels":parameter_labels,"parameter_chains":parameter_chains,"parameter_windows":parameter_windows,"parameter_globals":parameter_globals,"alternate_kind_label_table":alternate_report,"kind_label_table":table_report,"kind_hash_to_writer_interval":chain,"denomination_pickup_calls":call_focus,"writer_focus":writer_focus,"schema":"acnh303-adb-native-focus-v2.1","hash_focus":focus,
             "bounded_indirect_store_candidates":indirect,
             "branch_counts":{hex(a+BASE):sum(int(x["target_va"],16)==a+BASE for x in branches) for a in sorted(targets)},
             "runtime_verified":False}
    report={"schema":"acnh303-adb-native-xref-v1","elf_sha256":sha(elf),
            "nso_sha256":sha(nso),"build_id":nso[0x40:0x60].hex(),
            "global_vas":[hex(a) for a in GLOBALS],
            "relative_alias_candidates":[{"slot_va":hex(a+BASE),"target_va":hex(t+BASE)} for a,t in sorted(alias.items())],
            "address_candidates":refs,"direct_branch_candidates":branches,"kind_hash_materialization_candidates":hash_refs,
            "runtime_verified":False,"kind_mapping_verified":False,"kind_hash_static_join_verified_by_separate_dataset":True,
            "limits":"Matched original text, bounded linear ADR/ADRP patterns. Register clobbers, aliases and control flow are not proven; direct stores need reaching-definition and object-identity checks. Does not recover dynamic array contents or actual visitor pickup."}
    out.mkdir(parents=True,exist_ok=True)
    (out/"adb_native_xrefs.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    counts={"address_candidates":len(refs),"direct_branches":len(branches),"kind_hash_materialization_candidates":len(hash_refs),
            "direct_store_candidates":sum(x["form"]=="ADRP_STR" for x in refs),
            "build_id":report["build_id"],"runtime_verified":False}
    (out/"adb_native_summary.json").write_text(json.dumps(counts,indent=2)+"\n",encoding="utf-8")
    (out/"adb_native_focus.json").write_text(json.dumps(focused,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(counts,indent=2))
    print("ADB_FOCUS_SUMMARY",json.dumps({"hash_sites":[{"site":x["hash_site_va"],"consumer":x["consumer_va"],"edges":x["nearby_branch_candidates"]} for x in focus],"indirect_store_candidates":len(indirect),"branch_counts":focused["branch_counts"]},separators=(",",":")))
    for x in focus:
        print("ADB_HASH_FOCUS",json.dumps(x,separators=(",",":")))
    print("ADB_KIND_LABEL_TABLE",json.dumps(table_report,separators=(",",":")))
    print("ADB_ALTERNATE_LABEL_TABLE",json.dumps(alternate_report,separators=(",",":")))
    (out/"adb_native_kind_labels.json").write_text(json.dumps({"japanese":table_report,"alternate":alternate_report},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if kind_path.exists():
        assert table_report["resolved"]==189, "native label extraction incomplete"
        assert table_report["csv_count"]==189, "unexpected ItemKind CSV row count"
        assert table_report["japanese_order_matches"]==189 and table_report["distinct_crc32"]==189
        assert alternate_report["resolved"]==189, "alternate label extraction incomplete"
        assert alternate_report["english_order_matches"]==189 and alternate_report["distinct_crc32"]==189, "alternate domain not confirmed"
    for name,rows in variant_calls.items():
        print("ADB_VARIANT_SITES",json.dumps({"target":name,"sites":[r["site_va"] for r in rows]},separators=(",",":")))
        for row in rows:
            print("ADB_VARIANT_CALL",json.dumps({"target":name,**row},separators=(",",":")))
    for name,ins in parameter_chains.items():
        print("ADB_PARAMETER_CHAIN",json.dumps({"name":name,"instructions":ins},separators=(",",":")))
    for x in parameter_windows:
        print("ADB_PARAMETER_WINDOW",json.dumps(x,separators=(",",":")))
    print("ADB_PARAMETER_GLOBALS",json.dumps({k:{"aliases":v["aliases"],"reference_count":len(v["references"]),"first_sites":[x["consumer_va"] for x in v["references"][:15]]} for k,v in parameter_globals.items()},separators=(",",":")))
    print("ADB_KIND_CHAIN",json.dumps(chain,separators=(",",":")))
    for target,rows in call_focus.items():
        print("ADB_CALL_SITES",json.dumps({"target":target,"sites":[x["site_va"] for x in rows]},separators=(",",":")))
        if target in ("0x1af0964","0x27fe840","0x242e2cc"):
            for row in rows:print("ADB_CALL_FOCUS",json.dumps({"target":target,**row},separators=(",",":")))
    for x in writer_focus:
        print("ADB_WRITER_FOCUS",json.dumps(x,separators=(",",":")))
    for x in indirect[:30]:
        print("ADB_STORE_CANDIDATE",json.dumps(x,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root.resolve(),a.out.resolve())
