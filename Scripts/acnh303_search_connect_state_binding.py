#!/usr/bin/env python3
"""Correct state callback attribution by record index; extract connect and join subflows."""
import argparse,hashlib,json,struct
from pathlib import Path
SOURCES={
"derived/3.0.3/ghidra12.2/c/18/01d41828.c":"042eaad9d045be6ce7073873dc8d61fb0fde9f44",
"derived/3.0.3/ghidra12.2/c/b1/03ebb160.c":"ec3b9e269c410a0194b572c3fc3e666073990839",
"derived/3.0.3/ghidra12.2/c/cc/01c9cc70.c":"165fbc1b062751dbe842a0fb07ddbb77081eacbf",
"derived/3.0.3/ghidra12.2/c/4a/01d54ad0.c":"d5f685bf7c98b48fb6ccce2f798a08e82c15abe1"}
RANGES={
0x1c42154:(644,"0a0b6358dd8febb77219ebf1929ce6ee2d3f61e8900660ec72fbecdb476b3032"),
0x3dbb22c:(48,"6ec80017bf47065a4e045e4ff635ecbec53d7f0316b451a9e1550671540f0885"),
0x1c44764:(68,"7d7fb87b683dc2fef16b802b03013fce41ac4b4a374aeb4d8f6ea2f74a887ec5"),
0x1c448f8:(68,"195524fc137300fe38584350e9fd9260892ed4f622329b051b5cd8aa4bb9f6f3")}
# Names come from separate registration calls; callback offsets from actual array stores.
STATES=[
(9,"cOpenSession",0x240,0x3f7c9e5,0x1c44764,0x1c447a8,0x1c448ec),
(10,"cConnect",0x280,0x3fc9c6e,0x1c448f8,0x1c4493c,0x1c44abc),
(11,"cDisconnect",0x2c0,0x3fef8e3,0x1c44ae0,0x1c44b20,0x1c44c64),
(12,"cWaitEntry",0x300,0x3fda61d,0x1c44c68,0x1c44c6c,0x1c44d28),
(13,"cEntry",0x340,0x3f920e4,0x1c44d2c,0x1c44d4c,0x1c44fe4),
(14,"cCancelEntry",0x380,0x3f5cec7,0x1c44fe8,0x1c450fc,0x1c45244),
(15,"cJoinGame",0x3c0,0x3ff4eb0,0x1c45248,0x1c453f4,0x1c455c4)]
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    for path,h in SOURCES.items():
        b=(a.root/path).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=h:raise ValueError("source drift "+path)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("range drift "+hex(x))
    states=[]
    for state,name,offset,string,*slots in STATES:
        literal=("State::"+name).encode()+b"\0"
        if checked(string,len(literal))!=literal or offset!=state*0x40:raise ValueError("state name/offset drift "+name)
        states.append({"id":state,"name":name,"record_offset":hex(offset),"name_rva":hex(string),"callbacks":[hex(x) for x in slots]})
    # A record consists of two member pointer descriptors, 0x10 bytes each.
    tables=[]
    for name,t,count in (("open_session",0x49558a8,1),("connect",0x49558c8,2)):
        records=[]
        for i in range(count):
            desc=[]
            for j in range(2):
                q=t+i*0x20+j*0x10;v=resolve(q);raw_words=struct.unpack("<QQ",checked(q,16))
                if not isinstance(v,int) or not start<=v<end or v%4:raise ValueError("noncode flow target "+hex(q))
                desc.append({"slot":hex(q),"target":hex(v),"raw_words":[hex(x) for x in raw_words],"relocation":rel.get(q),"second_relocation":rel.get(q+8),"window":window(v,min(0x300,end-v))})
            records.append({"index":i,"members":desc})
        tables.append({"name":name,"base":hex(t),"count":count,"records":records})
    # Search manager state 10 cJoinSession is at 10*0x40, not preceding cCreateSession.
    targets={0x1b9f1c0:"search_manager_join_slot1",0x1b9f4cc:"search_manager_join_slot2",0x1c4493c:"session_connect_slot2"}
    for t in tables:
        for r in t["records"]:
            for s in r["members"]:targets[int(s["target"],16)]=t["name"]+"_flow"
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in targets:
            lo=max(start,x-0x20);hi=min(end,x+0x60)
            edges.append({"site":hex(x),"target":hex(t),"name":targets[t],"window":window(lo,hi-lo)})
    data={"schema":"acnh303-search-connect-state-binding-v1","source_blobs":SOURCES,"range_hashes":len(RANGES),"range_bytes":sum(n for n,h in RANGES.values()),
          "states":states,"flow_tables":tables,"direct_edges":edges,
          "windows":{"session_connect_update":window(0x1c4493c,0x180),"session_wait_entry":window(0x1c44c68,0xc4),"session_entry":window(0x1c44d2c,0x2bc),
                     "manager_join_slot1":window(0x1b9f1c0,0x30c),"manager_join_slot2":window(0x1b9f4cc,0x1d4)},
          "runtime_verified":False,"production_eligible":False,"limits":"Fixed static windows and source-backed callback indexing; no independent selected identity or live generation proof. No real identity values collected."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_CONNECT_STATE_BINDING",json.dumps({"ranges":len(RANGES),"sources":len(SOURCES),"states":len(states),"flow_records":sum(t["count"] for t in tables),"edges":len(edges)}))
if __name__=="__main__":main()
