#!/usr/bin/env python3
"""Read-only corpus-wide EventFlow factory candidate inventory (NSO/ELF/RELR)."""
from __future__ import annotations
import argparse,json,struct
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir
from acnh303_eventflow_layout_ir import digest
from acnh_formats import parse_byml
from acnh303_r95_native_eventflags import murmur3
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va

# Independently documented, static factory/constructor anchors (RVA).
# These are not claimed to be runtime registration or callable ABI evidence.
ANCHORS={
"EventFlowActionSystemDeletePlayerItem":(0x487b8f0,0x10089f8),
"EventFlowActionDeleteSelectUIItem":(0x487bb20,0x100a8b4),
"EventFlowActionPynDeleteTargetExchangeEgg":(0x487d480,0x1022264),
"EventFlowActionMncBoxSetMaterialCount":(0x487da20,0x10273cc),
"EventFlowActionDeleteTargetItem":(0x487ec30,0x1037fb0),
"EventFlowActionDeleteSelectedSettlerQuestInsideMaterial":(0x487f400,0x103f544),
"EventFlowActionUIItemSelectWindowHandling":(0x487d220,0x1020120),
"EventFlowActionOpenMessageWindow":(0x487ed20,0x1038ef0),
"EventFlowActionMessageSuspend":(0x487d690,0x1024104),
"EventFlowActionMessageLockNext":(0x487e2d0,0x102f220),
"EventFlowActionMessageUnlockNext":(0x487b880,0x10083d8),
"EventFlowActionSetSubflowResult":(0x487eae0,0x1036bdc),
"EventFlowQueryGeneralChoice":(0x4881670,0x105dcd0),
"EventFlowQueryCheckSubflowResult":(0x4880930,0x1052aa8),
"EventFlowQueryNpcInviteCheck":(0x4881690,0x105de50),
"EventFlowQueryIsCollaboNpc":(0x48825f0,0x106aee8),
"EventFlowActionNpcDecideQuestReward":(0x487df30,0x102bcf8),
"EventFlowActionNpcAddFriendship":(0x487d760,0x1024d30),
"EventFlowQueryCheckNpcFavorLevel":(0x4883310,0x1076188),
}
def collect(base):
    usage=Counter();declarations=Counter();names=set();flows=0
    for p in sorted(base.rglob("*.bfevfl")):
        ir=read_ir(p.read_bytes(),preserve_case_order=True);flows+=1
        for a in ir["actors"]:
            for k,kind in (("actions","action"),("queries","query")):
                for name in a[k]:names.add((kind,name));declarations[kind,name]+=1
        for e in ir["events"]:
            kind={"ActionEvent":"action","SwitchEvent":"query"}.get(e["type"])
            if kind:
                actor=ir["actors"][e["actor_index"]];op=actor["actions" if kind=="action" else "queries"][e["operation_index"]]
                usage[kind,op]+=1
    root=parse_byml((base/"Info/BindInfo.byml").read_bytes())["root"]
    aliases=defaultdict(list)
    for kind,k in (("action","ActionBindData"),("query","QueryBindData")):
        for i,row in enumerate(root[k]):
            a,b=row["Key"],row["Value"]
            aliases[kind,a].append({"ordinal":i,"target":b})
            names.add((kind,a));names.add((kind,b))
    return flows,names,usage,declarations,aliases

def inventory(root,out):
    out.mkdir(parents=True,exist_ok=False);flows,names,usage,decls,aliases=collect(root/ROM)
    require(flows==875 and sum(usage.values())==55535 and sum(map(len,aliases.values()))==127,"corpus coverage")
    byhash=defaultdict(set)
    for kind,name in names:byhash[murmur3(name)].add(name)
    # Include historically documented names even when absent in this corpus.
    for name in ANCHORS:byhash[murmur3(name)].add(name)
    elf,nso,mapped,segments,raw,tags,rel=decode(root);require(len(rel)==380793,"relocation count")
    es=parse_elf(elf);elfbase=min(s["vaddr"] for s in es)&~4095;start,code=mapped[0];end=start+len(code)
    def executable(v):return type(v)==int and start<=v<end and v%4==0
    def read(a,n):
        try:return raw(a,n)
        except ValueError:return None
    def matched(a,n):
        b=read(a,n)
        return b if b is not None and get_bytes_va(elf,es,a+elfbase,n)==b else None
    candidates=defaultdict(list);counts=Counter();rejected=Counter()
    for slot,x in sorted(rel.items()):
        if x["type"] not in ("RELR",1027) or x["symbol"]!=0 or not executable(x["addend"]):continue
        a=slot-8
        if a<0 or a%8 or start<=a<end:continue
        b=read(a,16)
        if b is None:continue
        h,pad=struct.unpack_from("<II",b)
        if h not in byhash:continue
        if pad:rejected["nonzero_reserved"]+=1;continue
        if matched(a,16)!=b:rejected["record_elf_mismatch"]+=1;continue
        ctor=x["addend"];entry=matched(ctor,16)
        if entry is None:rejected["constructor_elf_mismatch"]+=1;continue
        row={"hash":f"{h:08X}","record_rva":a,"constructor_rva":ctor,"constructor_va":ctor+elfbase,
             "record_hex":b.hex(),"constructor_first16_hex":entry.hex(),"relocation_type":x["type"],
             "matching_names":sorted(byhash[h]),"unique_name_in_observed_catalog":len(byhash[h])==1,
             "evidence":"dual_source_hash_relocation_candidate","runtime_verified":False}
        candidates[h].append(row);counts["candidate_records"]+=1
    anchors=[]
    for name,(a,c) in sorted(ANCHORS.items()):
        matches=[v for v in candidates[murmur3(name)] if (v["record_rva"],v["constructor_rva"])==(a,c)]
        require(len(matches)==1,"historical anchor mismatch "+name)
        anchors.append({"name":name,**matches[0]})
    operations=[]
    for kind,name in sorted(names):
        rows=aliases.get((kind,name),[]);targets=sorted({x["target"] for x in rows}) or [name]
        # One-hop alias relationship only; preserve duplicate source rows.
        refs=[]
        for target in targets:
            h=murmur3(target);rs=candidates.get(h,[])
            refs.append({"name":target,"hash":f"{h:08X}","candidate_records":rs,"collision":len(byhash[h])>1})
        n=sum(len(x["candidate_records"]) for x in refs)
        state="no_candidate" if not n else "unique_candidate" if n==1 and len(refs)==1 and not refs[0]["collision"] else "ambiguous_candidate"
        counts[state]+=1
        if usage[kind,name]:counts["observed_"+state]+=1;counts["calls_"+state]+=usage[kind,name]
        operations.append({"kind":kind,"name":name,"declarations":decls[kind,name],"calls":usage[kind,name],"alias_rows":rows,"resolved_names":refs,"status":state})
    report={"schema":"acnh303-eventflow-native-factory-index-v1","flows":flows,"observed_names":len(names),"hashes":len(byhash),
            "hash_collisions":[{"hash":f"{h:08X}","names":sorted(v)} for h,v in sorted(byhash.items()) if len(v)>1],
            "counts":dict(counts),"rejected":dict(rejected),"elf_sha256":digest(elf),"nso_sha256":digest(nso),"elf_base":elfbase,
            "historical_anchors":anchors,"operations":operations,"native_abi_verified":False,"runtime_verified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (out/"operations.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n" for x in operations),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("operations","historical_anchors")},indent=2))
    print(json.dumps({"anchors_verified":len(anchors)},indent=2))
    require(len(anchors)==19 and sum(counts["calls_"+k] for k in ("unique_candidate","ambiguous_candidate","no_candidate"))==55535,"inventory coverage")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-native-factory-index"));a=p.parse_args();inventory(a.root,a.out)
