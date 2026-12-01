#!/usr/bin/env python3
"""V1.8: trace relocated flower method candidates and distinguish PlayReport.
Bounded static CFG, not decompilation or runtime proof. Read only.
"""
import argparse, hashlib, json, struct
from collections import defaultdict, deque
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate

def sha(b):return hashlib.sha256(b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def rva(a):return int(a,16)-BASE
def main(root,inputs,out):
    old=json.loads(locate(inputs,"flower_loader_native_evidence.json").read_text())
    elf,nso,mapped,_,_,_,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;ex=[s for s in es if s["flags"]&1]
    start,code=mapped[0];end=start+len(code)
    assert sha(code)==old["code_sha256"]
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def intext(p):return start<=p<=end-4 and p%4==0
    def word(p):return struct.unpack_from("<I",code,p-start)[0]
    def ptr(p):
        r=rel.get(p,{})
        return r.get("addend") if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and isinstance(r.get("addend"),int) else None
    def ins(p):
        return next(cs.disasm(code[p-start:p-start+4],p),None) if intext(p) else None
    def serial(i):
        return {"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str}
    def window(p,back=16,forward=100):
        return [serial(i) for i in cs.disasm(code[max(start,p-back)-start:min(end,p+forward)-start],max(start,p-back))]
    keys=defaultdict(set)
    for h,rows in old["field_hash_candidates"].items():
        for row in rows:
            keys[rva(row["movk"])].add(h)
    def trace(entry,limit=2048):
        todo=deque([entry]);seen={};calls=set();tails=set();unexplored=set();indirect=[];returns=[]
        while todo and len(seen)<limit:
            p=todo.popleft()
            if p in seen:continue
            if not intext(p) or abs(p-entry)>0x10000:
                unexplored.add(p);continue
            i=ins(p)
            if i is None:continue
            seen[p]=serial(i)
            m=i.mnemonic
            im=[o.imm for o in i.operands if o.type==ARM64_OP_IMM];t=im[-1] if im else None
            if m=="bl" and t is not None:calls.add(t);todo.append(p+4)
            elif m=="b" and t is not None:
                # Keep a tail edge as candidate, not inferred function ownership.
                tails.add(t);todo.append(t)
            elif (m.startswith("b.") or m in ("cbz","cbnz","tbz","tbnz")) and t is not None:todo.extend((p+4,t))
            elif m.startswith(("ret","eret")):returns.append(p)
            elif m in ("br","brk","udf") or m.startswith("bra"):indirect.append(p)
            elif m.startswith("blr"):indirect.append(p);todo.append(p+4)
            else:todo.append(p+4)
        hits=[{"site":va(p),"hashes":sorted(keys[p])} for p in sorted(seen) if p in keys]
        return {"entry":va(entry),"instruction_count":len(seen),"field_hash_hits":hits,"direct_calls":[va(x) for x in sorted(calls)],"unconditional_branch_targets":[va(x) for x in sorted(tails)],"indirect_sites":[va(x) for x in indirect],"return_sites":[va(x) for x in returns],"unexplored":[va(x) for x in sorted((set(todo)|unexplored)-set(seen))],"instructions":[seen[p] for p in sorted(seen)]}
    roots=set();tables=[]
    for getter in old["file_getters"]:
        for t in getter["relocated_function_pointer_slots"]:
            slot=rva(t["getter_slot_va"]);assert ptr(slot)==rva(getter["site_va"])
            entries=[]
            for off in range(-64,73,8):
                p=slot+off;target=ptr(p)
                if target is not None and intext(target):
                    roots.add(target);entries.append({"offset":off,"slot":va(p),"target":va(target)})
            tables.append({"name":getter["name"],"slot":va(slot),"entries":entries})
    primary={p:trace(p) for p in sorted(roots)}
    secondary_targets={rva(v) for tr in primary.values() for v in tr["direct_calls"] if intext(rva(v))}-roots
    # Bound expansion; prioritize calls geographically close to hash materializations.
    def rank(p):return (min(abs(p-q) for q in keys),p)
    chosen=sorted(secondary_targets,key=rank)[:128]
    secondary={p:trace(p,1024) for p in chosen}
    # Collect contiguous windows for every original field materialization independently.
    clusters=[]
    for p in sorted(keys):
        if clusters and p-clusters[-1][-1]<=0x400:clusters[-1].append(p)
        else:clusters.append([p])
    groups=[{"start":va(g[0]),"end":va(g[-1]),"hashes":sorted(set().union(*(keys[p] for p in g))),"sites":[va(p) for p in g],"context":window(g[0],32,g[-1]-g[0]+128)} for g in clusters]
    # Verify the actual branch destination (Capstone operands use RVA, report uses image VA).
    call=0x025DAB30-BASE;target=bl_target(word(call),call)
    assert target==0x02605B30-BASE
    decomp=root/"derived/3.0.3/ghidra12.2/c/5b/02605b30.c"
    d=decomp.read_bytes();assert hashlib.sha1(b"blob "+str(len(d)).encode()+b"\0"+d).hexdigest()=="8a9b1bb9a0204d2fb4f01f1cb64fff3dbf521f3e"
    assert b"nn::prepo::PlayReport::Add" in d and b"lVar4 + 0x44" in d
    report_trace=trace(target,2048)
    # Do not rename the original UseCount event itself as a specific tool stat.
    evidence={"code_sha256":sha(code),"tables":tables,"primary_traces":list(primary.values()),"secondary_traces":list(secondary.values()),"field_clusters":groups,"use_count":{"call_site":va(call),"target":va(target),"target_decompile_sha256":sha(d),"classification":"PlayReport parameter path; not a proven instance durability reader","call_context":window(call,48,32),"target_trace":report_trace},"runtime_verified":False}
    dump(out/"flower_method_traces.json",evidence)
    def summarize(tr):return {"entry":tr["entry"],"hashes":sorted({h for x in tr["field_hash_hits"] for h in x["hashes"]}),"sites":len(tr["field_hash_hits"]),"instructions":tr["instruction_count"],"unexplored":len(tr["unexplored"])}
    summary={"schema":"acnh-item-resource-v1.8","tables":[{"name":t["name"],"slot":t["slot"],"method_candidates":len(t["entries"])} for t in tables],"primary_targets":len(primary),"secondary_targets_total":len(secondary_targets),"secondary_targets_traced":len(secondary),"primary_hash_matches":[summarize(t) for t in primary.values() if t["field_hash_hits"]],"secondary_hash_matches":[summarize(t) for t in secondary.values() if t["field_hash_hits"]],"field_clusters":[{"start":x["start"],"end":x["end"],"hashes":x["hashes"]} for x in groups],"use_count_call_target":va(target),"playreport_decompile_anchor":True,"native_durability_verified":False,"packed_gene_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",summary);print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.root,a.inputs,a.out)
