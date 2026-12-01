#!/usr/bin/env python3
"""Static airport target selection registration candidates; no game execution."""
import argparse, hashlib, json, struct
from pathlib import Path
from acnh303_r95_native_eventflags import murmur3

NAMES = ("EventFlowActionNetFindSessionVillage", "EventFlowQueryNetFoundVillageNum",
         "EventFlowActionOpenVillageList", "EventFlowQueryNetIsDecidedVillage",
         "EventFlowActionNetJoinSessionVillage", "EventFlowActionNetDemoLock",
         "EventFlowActionNetEnterVillage")
FLOWS = {
    "SNPC_dod_21_Airport_InetVisitor": ("f61261f5d7c6e0d1169e7977076ff294a677195d",135,5,
        {11:(0,"cFriend"),16:(0,"cPassword"),19:(1,None),27:(2,None),30:(4,None),32:(5,None),44:(3,None),49:(0,"cRetry")}),
    "SNPC_dod_11_Airport_LocalVisitor": ("934ca30d20ebfd4f4d83bab8c99e928abf43f34c",121,5,
        {20:(0,"cLocal"),21:(1,None),28:(0,"cLocal"),38:(2,None),39:(3,None),42:(4,None),44:(5,None)}),
    "SNPC_dod_30_Airport_DepartVisitor": ("b775e1c86a960b8931de703606f0517a9c4b7d65",25,1,{0:(6,None)})
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def graph(root):
    rows=[]
    for name,(digest,n,k,expected) in FLOWS.items():
        b=(root/"UnPack/1/EventFlow"/(name+".json")).read_bytes()
        if blob(b)!=digest:raise ValueError("flow drift "+name)
        g=json.loads(b)["graph"];events=g["events"]
        if len(events)!=n or len(g["entrypoints"])!=k:raise ValueError("count drift "+name)
        hits=[]
        for i,(j,typ) in expected.items():
            e=events[i]
            if (e.get("action") or e.get("query"))!=NAMES[j]:raise ValueError("node drift "+name+str(i))
            if typ is not None and e["params"].get("Type")!=typ:raise ValueError("type drift")
            hits.append({"index":i,"name":NAMES[j],"params":e.get("params",{}),"next":e.get("next"),"cases":e.get("cases")})
        rows.append({"flow":name,"blob":digest,"nodes":n,"entrypoints":g["entrypoints"],"selected_nodes":hits})
    return rows

def native(root):
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    elf,_,mapped,_,raw,_,rel=dec.decode(root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(a,n):
        try:b=raw(a,n)
        except ValueError:return None
        return b if b==get_bytes_va(elf,secs,base+a,n) else None
    hashes={}
    for name in NAMES:hashes.setdefault(murmur3(name),[]).append(name)
    rows=[]
    for q,r in rel.items():
        t=r.get("addend")
        if r.get("type") not in ("RELR",1027) or r.get("symbol")!=0 or not isinstance(t,int) or not(start<=t<end) or t%4:continue
        b=checked(q-8,16)
        if b is None:continue
        h=struct.unpack_from("<I",b)[0]
        if h not in hashes:continue
        window=checked(t,0x180)
        if window is None:continue
        rows.append({"names":hashes[h],"hash":f"{h:08X}","record_rva":hex(q-8),"slot_rva":hex(q),
            "constructor_candidate_rva":hex(t),"raw":b.hex(),"relocation":r,
            "instructions":[{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(window,t)],
            "callback_verified":False})
    control=[r for r in rows if "EventFlowActionNetEnterVillage" in r["names"] and int(r["record_rva"],16)==0x487c330 and int(r["constructor_candidate_rva"],16)==0x1011fa0]
    if len(control)!=1:raise ValueError("historical positive control missing")
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);p.add_argument("--graph-only",action="store_true");a=p.parse_args()
    flows=graph(a.root);hits=[] if a.graph_only else native(a.root)
    report={"schema":"acnh303-airport-target-identity-v1","flows":flows,"registration_candidates":hits,
            "native_executed":not a.graph_only,"target_identity_verified":False,"runtime_verified":False,"production_eligible":False,
            "limits":"Hash plus relative pointer candidates only; bounded constructor windows, not native method/target identity proof."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ARRIVAL_AIRPORT_TARGET_IDENTITY",json.dumps({"nodes":sum(r["nodes"] for r in flows),"entries":sum(len(r["entrypoints"]) for r in flows),"selected":sum(len(r["selected_nodes"]) for r in flows),"registrations":len(hits),"native_executed":not a.graph_only}))
if __name__=="__main__":main()
