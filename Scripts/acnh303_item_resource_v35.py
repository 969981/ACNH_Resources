#!/usr/bin/env python3
"""V3.5 original break EventFlow graph, native telemetry, and slot mutation evidence."""
import argparse,hashlib,json,sqlite3,struct
from collections import defaultdict
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,bl_target,adr_target,adrp_target,add_imm
from acnh303_item_resource_v12 import dump
from acnh303_item_resource_v14 import locate
from acnh303_airport_eventflow_audit import parse
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def run(root,inputs,out):
    prev=json.loads(locate(inputs,"manifest.json").read_text());src=locate(inputs,"item_instance_v34.sqlite3")
    assert prev["schema"]=="acnh-item-resource-v3.4"
    assert sha(src.read_bytes())==prev["database_sha256"]=="5ad694c122c11a6d296f8adb47804d8473105112c17d8b0188ea6f35b73deab2"
    specs={"Player_ToolBreak":"38d51b48a83ba71aa92a66a36212af7f61f66d3604668845b36d2c74f3ab1ca9","Player_ToolActionError":"f68414a4f254052581524d667d1129a50d3853b34d1932aefb3e36ffa5d06907","Player_GetDemo_Recipe_DIY":"100c8b3b5d370b1ec5cdde4de6aa3de64e40261a8cab4248d7faae914fa20109"}
    graphs={}
    for name,h in specs.items():
        raw=(root/"e10617820db06889e1638499478da0de_NCA/1/EventFlow"/(name+".bfevfl")).read_bytes()
        assert sha(raw)==h
        g=parse(raw);old=json.loads((root/"UnPack/1/EventFlow"/(name+".json")).read_text())["graph"]
        assert g["flowchart_name"]==name and len(g["events"])==len(old["events"])
        assert g["entrypoints"]==[{k:e[k] for k in ("name","main_event")} for e in old["entrypoints"]]
        for e,o in zip(g["events"],old["events"]):
            for k,v in e.items():
                if k not in ("offset","params"):assert v==o[k],(name,e["index"],k)
            for k,v in e.get("params",{}).items():
                if isinstance(v,(str,int,bool,float)):assert v==o["params"][k],(name,e["index"],k)
        graphs[name]=g
    g=graphs["Player_ToolBreak"];e=g["events"]
    assert len(e)==10 and len(g["actors"])==2 and len(g["entrypoints"])==6
    assert {x["name"]:x["main_event"] for x in g["entrypoints"]}=={"ToolBreak_Axe":2,"ToolBreak_Scoop":0,"ToolBreak_Watering":0,"ToolBreak_Net":0,"ToolBreak_Slingshot":0,"ToolBreak_FishingRod":0}
    assert e[0]["next"]==1 and e[1]["next"] is None and e[1]["params"]["MessageID"]=="TalkSys/SYS_Player:290"
    assert e[2]["next"]==3 and e[3]["next"]==9
    assert e[9]["query"]=="EventFlowQueryNetIsDreaming" and e[9]["cases"]==[{"value":1,"target":4}]
    assert e[4]["params"]["ItemUniqueId"]==9617 and e[4]["cases"]==[{"value":1,"target":6}]
    assert e[6]["params"]=={"AccessKey":"cPlayer:GoldenAxeLearningCount","Border":99,"FlagCheckType":3}
    assert e[7]["params"]=={"AccessKey":"cPlayer:GoldenAxeLearningCount","AddNum":1}
    assert e[8]["params"]["EntryPointName"]=="GetRecipe_GoldenAxe" and e[8]["params"]["EventFileName"]=="Player_GetDemo_Recipe_DIY"
    ge=graphs["Player_GetDemo_Recipe_DIY"];assert next(x for x in ge["entrypoints"] if x["name"]=="GetRecipe_GoldenAxe")["main_event"]==11
    assert ge["events"][14]["action"]=="EventFlowActionPlayerSetCraftRecipe" and ge["events"][14]["params"]["ItemUniqueId"]==9617
    sources={}
    for p,h in (("8e/02308eb4.c","56d627613274586193c78641b17b7c8aded3c6cc"),("cc/0232cc00.c","2f404a90ed37a604f762f02f619cc961c643ef54"),("ba/0232ba00.c","0aaf64b57f970bb4db253bcfd2ac2204663c0a2c"),("b4/0277b494.c","e08311038914ad5324fb96c16f9dc609ac28e235")):
        b=(root/"derived/3.0.3/ghidra12.2/c"/p).read_bytes();assert blob(b)==h;sources[p]=sha(b)
    elf,nso,mapped,_,raw,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1];start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def win(lo,hi):
        p=max(start,lo-BASE);q=min(end,hi-BASE)
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(code[p-start:q-start],p)]
    for a,t in ((0x026749E0,0x027FA2DC),(0x024A3B88,0x02308EB4),(0x024A3AE8,0x023266FC),(0x024B8CA4,0x023266FC)):
        p=a-BASE;assert bl_target(struct.unpack_from("<I",code,p-start)[0],p)==t-BASE
    # Exact NUL-terminated native string leads, with bounded address formation candidates.
    names=["Player_ToolBreak"]+[x["name"] for x in g["entrypoints"]]+["ForceToolBreakDemo","act_break_tool","BreakToolCount","cPlayer:GoldenAxeLearningCount","EventFlowQueryNetIsDreaming","EventFlowActionReservePlayerMutterDemo"]
    strings=defaultdict(list)
    for seg,b in mapped[1:]:
        for name in names:
            needle=name.encode()+b"\0";off=0
            while True:
                p=b.find(needle,off)
                if p<0:break
                if p==0 or b[p-1]==0:strings[name].append(seg+p)
                off=p+1
    targets=defaultdict(list)
    for name,addresses in strings.items():
        for a in addresses:targets[a].append(name)
    pages={a&~4095 for a in targets};refs=[]
    call_targets={a-BASE for a in (0x023266FC,0x02308EB4,0x02326130,0x02675B70,0x0277B494)}
    calls=defaultdict(list)
    for j,(w,) in enumerate(struct.iter_unpack("<I",code)):
        p=start+j*4;t=bl_target(w,p)
        if t in call_targets:calls[va(t)].append(va(p))
        t=adr_target(w,p)
        if t in targets:refs.append({"names":targets[t],"site":va(p),"target":va(t),"form":"ADR"})
        page=adrp_target(w,p)
        if page not in pages:continue
        rd=w&31
        for k in range(1,9):
            if j+k>=len(code)//4:break
            z=struct.unpack_from("<I",code,(j+k)*4)[0];a=add_imm(z)
            if a and a["rn"]==rd and page+a["imm"] in targets:
                t=page+a["imm"];refs.append({"names":targets[t],"site":va(p),"consumer":va(p+k*4),"target":va(t),"form":"bounded ADRP_ADD"});break
            if z&0x7c000000==0x14000000:break
    contexts=[{**r,"context":win(int(r["site"],16)-24,int(r["site"],16)+80)} for r in refs]
    print("BREAK_NATIVE_STRINGS",json.dumps({k:[va(a) for a in v] for k,v in strings.items()}))
    print("BREAK_NATIVE_REFS",json.dumps(contexts[:120]))
    print("BREAK_NATIVE_CALLS",json.dumps({k:v[:150] for k,v in calls.items()}))
    # Event graph normalization only: query result meanings are not inferred from raw case numbers.
    dest=out/"item_instance_v35.sqlite3"
    with sqlite3.connect(src) as old,sqlite3.connect(dest) as db:
        old.backup(db);db.execute("PRAGMA foreign_keys=ON")
        db.executescript("CREATE TABLE tool_eventflow_node(flow TEXT,node_index INTEGER,event_type TEXT,operation TEXT,params_json TEXT,PRIMARY KEY(flow,node_index)); CREATE TABLE tool_eventflow_entry(flow TEXT,entry TEXT,node_index INTEGER,PRIMARY KEY(flow,entry),FOREIGN KEY(flow,node_index) REFERENCES tool_eventflow_node(flow,node_index)); CREATE TABLE tool_eventflow_edge(flow TEXT,source_index INTEGER,edge_type TEXT,case_value INTEGER,target_index INTEGER,FOREIGN KEY(flow,source_index) REFERENCES tool_eventflow_node(flow,node_index),FOREIGN KEY(flow,target_index) REFERENCES tool_eventflow_node(flow,node_index));")
        edge_count=0
        for name,graph in graphs.items():
            for node in graph["events"]:
                db.execute("INSERT INTO tool_eventflow_node VALUES(?,?,?,?,?)",(name,node["index"],node["type"],node.get("action",node.get("query",node.get("entrypoint",""))),json.dumps(node.get("params",{}),ensure_ascii=False,sort_keys=True)))
            db.executemany("INSERT INTO tool_eventflow_entry VALUES(?,?,?)",[(name,x["name"],x["main_event"]) for x in graph["entrypoints"]])
            for node in graph["events"]:
                edges=[]
                if node.get("next") is not None:edges.append(("next",None,node["next"]))
                for c in node.get("cases",[]):edges.append(("case",c["value"],c["target"]))
                for target in node.get("forks",[]):edges.append(("fork",None,target))
                if node.get("join") is not None:edges.append(("join",None,node["join"]))
                db.executemany("INSERT INTO tool_eventflow_edge VALUES(?,?,?,?,?)",[(name,node["index"],kind,value,target) for kind,value,target in edges]);edge_count+=len(edges)
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
    dump(out/"tool_v35_eventflow.json",graphs)
    dump(out/"tool_v35_native_evidence.json",{"code_sha256":sha(code),"decompile_sha256":sources,"native_strings":{k:[va(a) for a in v] for k,v in strings.items()},"address_candidates":contexts,"direct_callers":dict(calls),"break_action_telemetry":"0x02308EB4","inventory_writer":"0x0277B494","runtime_verified":False})
    report={"schema":"acnh-item-resource-v3.5","flow_count":len(graphs),"event_nodes":sum(len(x["events"]) for x in graphs.values()),"entrypoints":sum(len(x["entrypoints"]) for x in graphs.values()),"edges":edge_count,"break_flow_nodes":10,"break_flow_entries":6,"native_string_refs":len(refs),"database_sha256":sha(dest.read_bytes()),"break_flow_static_verified":True,"break_to_removal_verified":False,"runtime_verified":False}
    dump(out/"manifest.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.root,a.inputs,a.out)
