#!/usr/bin/env python3
"""V1.3: reuse original ADB enum anchors and trace ItemParam reader relocation slots.
Exact label/CRC joins are separate from loader dataflow and runtime behavior.
"""
import argparse,collections,json,re,sqlite3,struct
from pathlib import Path
from acnh303_item_resource_v12 import table,field,text,dump
from acnh303_itemparam_field_recovery import BASE,DICT,crc,sha,candidates
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from collections import defaultdict,Counter

def run(root,out):
    d=json.loads((root/DICT).read_text("utf8"));fs=d["fields"]
    src,cols,items,off=table(root,"ItemParam")
    assert len(items)==11178 and len(cols)==107 and sha(src)=="9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609"
    assert all(cols[f["hash"]]==(f["offset"],f["span"]) for f in fs)
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0];end=start+len(code);ex=[s for s in es if s["flags"]&1]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    def va(a):return f"0x{a+BASE:08X}"
    def ptr(p):
        r=rel.get(p,{})
        return r.get("addend") if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and isinstance(r.get("addend"),int) else None
    def readstr(a):
        if a is None:return None
        for s,b in mapped[1:]:
            if s<=a<s+len(b):
                o=a-s;z=b.find(b"\0",o,min(o+256,len(b)))
                if z<0 or z==o:return None
                try:t=b[o:z].decode("utf8")
                except UnicodeDecodeError:return None
                return t if all(c.isprintable() for c in t) else None
        return None
    def extract(p,n):
        result=[]
        for i in range(n):
            q=p+8*i;a=ptr(q);s=readstr(a)
            assert s is not None,(va(q),a)
            result.append({"index":i,"slot_va":va(q),"string_va":va(a),"label":s,"crc32":crc(s)})
        return result
    # Re-run the exact original ADB pointer-table validations; no external label dictionary.
    known=[]
    for name,h,t,count,ep,jp in (
        ("ItemKind","5270EB75","ItemKind",189,ptr(0x04bb8f90-BASE)+0x830,0x491cb20+0x1260),
        ("ItemOutfitInfo","7724BF93","ItemOutfitInfo",162,ptr(0x04bbe238-BASE)+0x760,0x4928e80+0xbe0)):
        tr,tc,rs,_=table(root,t)
        assert len(rs)==count
        en=extract(ep,count);ja=extract(jp,count)
        assert [r["label"] for r in en]==[text(field(b,tc,"87BF00E8")) for b in rs]
        assert [r["label"] for r in ja]==[text(field(b,tc,"036E8EBE")) for b in rs]
        ix={r["crc32"]:r for r in en};assert len(ix)==count
        assert all(int.from_bytes(field(b,cols,h),"little") in ix for b in items)
        known.append({"field":name,"hash":h,"table":t,"source_sha256":sha(tr),"english_table_va":va(ep),"japanese_table_va":va(jp),"english":en,"japanese":ja,"item_join_count":len(items),"evidence":"NATIVE_RELOCATED_POINTER_TABLE_AND_BCSV_ORDER"})
    extra=[]
    for name,p,n in (("six_type_jp",0x4932a90+0x38,6),("six_type_en",0x4932a30+0x30,6),("remake_property_en",0x04a1e688-BASE,11),("remake_property_jp",ptr(0x04bc01d0-BASE)+0x80,11)):
        extra.append({"domain":name,"table_va":va(p),"rows":extract(p,n),"itemparam_field_binding_proven":False})
    dump(out/"prior_native_domains_reverified.json",{"known_itemparam_domains":known,"related_domains":extra})
    # Exact filename pointer-return body, then every relative relocation targeting it.
    targets=set()
    for s,b in mapped[1:]:
        for m in re.finditer(rb"ItemParam\.bcsv\x00",b):targets.add(s+m.start())
    pages={x&~4095 for x in targets};getters={}
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&31:continue
        pc=start+j*4;pos=j*4;a=adr_target(w,pc)
        if a in targets and pos+8<=len(code) and struct.unpack_from("<I",code,pos+4)[0]==0xd65f03c0:getters[pc]=a
        pg=adrp_target(w,pc)
        if pg not in pages or pos+12>len(code):continue
        add=add_imm(struct.unpack_from("<I",code,pos+4)[0])
        if add and add["rn"]==add["rd"]==0 and pg+add["imm"] in targets and struct.unpack_from("<I",code,pos+8)[0]==0xd65f03c0:getters[pc]=pg+add["imm"]
    assert len(getters)==1
    slots=[p for p in rel if ptr(p) in getters];assert len(slots)==2
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def instr(p):
        if not start<=p<end:return None
        return next(cs.disasm(code[p-start:p-start+4],p),None)
    def record(i):return {"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
    # Bounded CFG-like exploration. Branch target is retained even if outside budget.
    # No inferred function boundaries or full call graph claims.
    def trace(entry,limit=384):
        todo=[entry];seen=set();ins=[];calls=set();branches=set();unexplored=set()
        while todo and len(seen)<limit:
            p=todo.pop()
            if p in seen:continue
            if not start<=p<end or abs(p-entry)>0x3000:unexplored.add(p);continue
            i=instr(p)
            if i is None:continue
            seen.add(p);ins.append(record(i))
            m=i.mnemonic
            imm=[o.imm for o in i.operands if o.type==ARM64_OP_IMM]
            t=imm[-1] if imm else None
            if m=="bl" and t is not None:calls.add(t);todo.append(p+4)
            elif m=="b" and t is not None:branches.add(t);todo.append(t)
            elif (m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz")) and t is not None:branches.add(t);todo.extend((t,p+4))
            elif m in ("ret","br","brk","eret"):pass
            else:todo.append(p+4)
        return {"entry_va":va(entry),"instructions":sorted(ins,key=lambda x:x["va"]),"direct_calls":[va(x) for x in sorted(calls)],"branch_targets":[va(x) for x in sorted(branches)],"unexplored_targets":[va(x) for x in sorted(unexplored|set(todo))],"bounded":True}
    vtables=[];traces={}
    for slot in sorted(slots):
        entries=[]
        for delta in range(-64,105,8):
            p=slot+delta;t=ptr(p);istext=t is not None and start<=t<end
            entries.append({"relative_to_getter":delta,"slot_va":va(p),"target_va":va(t) if t is not None else None,"target_is_text":istext})
            if istext and t not in traces:traces[t]=trace(t)
        vtables.append({"getter_slot_va":va(slot),"candidate_base_va":va(slot-48),"entries":entries})
    # Cross-reference all known field-key materializations to traced instruction addresses.
    addr_to_hash=defaultdict(set)
    keys={int(f["hash"],16) for f in fs}
    for h,reg,a,b in candidates(code,keys):addr_to_hash[va(start+b)].add(f"{h:08X}")
    trace_index=[]
    for t,tr in sorted(traces.items()):
        hashes=sorted(set().union(*(addr_to_hash.get(i["va"],set()) for i in tr["instructions"])))
        trace_index.append({"entry_va":va(t),"instruction_count":len(tr["instructions"]),"direct_calls":tr["direct_calls"],"field_hash_candidates":hashes,"known_anchors":[i["va"] for i in tr["instructions"] if i["va"] in {"0x01A74014","0x01A74120","0x01A88150","0x01A7B588"}]})
    anchors={va(x-BASE):trace(x-BASE,512) for x in (0x01A88150,0x01A74014,0x01A7B568,0x01AED730)}
    dump(out/"itemparam_vtable_trace.json",{"getters":[{"function_va":va(p),"filename_va":va(a)} for p,a in getters.items()],"vtables":vtables,"method_traces":list(traces.values()),"trace_index":trace_index,"prior_anchor_traces":anchors,"loader_semantics_proven":False})
    # Identify contiguous relocated string pointer runs. A full value-set match is
    # a domain candidate, not a field-to-loader dataflow proof; adjacent tables may merge.
    enum=[f for f in fs if f["declared_type"]=="hshCstringRef" or (f["exact_name"] is None and f["span"]==4)]
    prof={f["hash"]:Counter(int.from_bytes(field(b,cols,f["hash"]),"little") for b in items) for f in enum}
    wanted=set().union(*(set(p) for p in prof.values()))
    runs=[];current=[];prev=None
    for p in sorted(rel):
        a=ptr(p);s=readstr(a)
        # Include valid names only, reject arbitrary text/code bytes.
        valid=s is not None and len(s)<=96 and not any(c in s for c in "\r\n\t")
        if prev is None or p!=prev+8 or not valid:
            if len(current)>=2:runs.append(current)
            current=[]
        if valid:current.append((p,a,s,crc(s)))
        prev=p
    if len(current)>=2:runs.append(current)
    results=[]
    for f in enum:
        target=set(prof[f["hash"]]);matches=[]
        if len(target)<2:continue
        for run in runs:
            hits={x[3] for x in run}&target
            if len(hits)<len(target):continue
            # Minimal window containing the full observed hash set, per run.
            counts=Counter();left=0;best=None
            for right,x in enumerate(run):
                if x[3] in target:counts[x[3]]+=1
                while len(counts)==len(target):
                    if best is None or right-left<best[1]-best[0]:best=(left,right)
                    z=run[left][3];left+=1
                    if z in counts:
                        counts[z]-=1
                        if counts[z]==0:del counts[z]
            if best is None:continue
            lo,hi=best;window=run[lo:hi+1]
            # Limit enormous mixed windows; report only relatively compact leads.
            if len(window)>max(64,len(target)*3):continue
            matches.append({"table_va":va(window[0][0]),"length":len(window),"observed_value_count":len(target),"labels":[{"slot_va":va(p),"string_va":va(a),"label":s,"crc32":h,"observed":h in target} for p,a,s,h in window]})
        matches.sort(key=lambda x:(x["length"],x["table_va"]))
        results.append({"field_hash":f["hash"],"field_name":f["exact_name"],"value_count":len(target),"full_coverage_candidate_count":len(matches),"candidates":matches[:12],"native_field_binding_proven":False})
    dump(out/"native_enum_pointer_candidates.json",results)
    dbpath=out/"native_domain_evidence.sqlite3"
    with sqlite3.connect(dbpath) as db:
        db.executescript("CREATE TABLE native_domain(field_hash TEXT,field_name TEXT,native_index INTEGER,english TEXT,japanese TEXT,english_crc32 INTEGER,japanese_crc32 INTEGER,english_slot_va TEXT,japanese_slot_va TEXT,PRIMARY KEY(field_hash,native_index)); CREATE TABLE item_native_enum(item_id INTEGER,field_hash TEXT,native_index INTEGER,PRIMARY KEY(item_id,field_hash),FOREIGN KEY(field_hash,native_index) REFERENCES native_domain(field_hash,native_index));")
        db.execute("PRAGMA foreign_keys=ON")
        for k in known:
            for e,j in zip(k["english"],k["japanese"]):db.execute("INSERT INTO native_domain VALUES(?,?,?,?,?,?,?,?,?)",(k["hash"],k["field"],e["index"],e["label"],j["label"],e["crc32"],j["crc32"],e["slot_va"],j["slot_va"]))
            ix={e["crc32"]:e["index"] for e in k["english"]}
            for b in items:db.execute("INSERT INTO item_native_enum VALUES(?,?,?)",(int.from_bytes(field(b,cols,"54706054"),"little"),k["hash"],ix[int.from_bytes(field(b,cols,k["hash"]),"little")]))
        assert db.execute("SELECT count(*) FROM native_domain").fetchone()[0]==351
        assert db.execute("SELECT count(*) FROM item_native_enum").fetchone()[0]==22356
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    report={"schema":"acnh-item-resource-core-v1.3","nso_sha256":sha(nso),"elf_sha256":sha(elf),"filename_getter":[va(p) for p in getters],"getter_slots":[va(p) for p in slots],"vtable_candidates":len(vtables),"unique_method_targets":len(traces),"method_targets_with_field_hash_candidates":sum(bool(t["field_hash_candidates"]) for t in trace_index),"method_trace_index":trace_index,"reverified_native_itemparam_domains":2,"reverified_native_domain_labels":351,"reverified_item_domain_joins":22356,"related_domain_labels":sum(len(x["rows"]) for x in extra),"pointer_runs":len(runs),"fields_with_full_pointer_candidates":[{"field":x["field_name"] or x["field_hash"],"count":x["full_coverage_candidate_count"],"shortest":x["candidates"][0]["length"],"table":x["candidates"][0]["table_va"]} for x in results if x["candidates"]],"new_field_binding_proven":0,"unknown_field_names_remaining":16,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.out)
