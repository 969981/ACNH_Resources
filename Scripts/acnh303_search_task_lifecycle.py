#!/usr/bin/env python3
"""Verify native find completion and task submission; extract state map and wrapper tables."""
import argparse, hashlib, json, struct
from pathlib import Path

BODIES = {
    0x3afd648: (176, "75a4e4634849fa0ca240e437fb069cee9b9a18b73aca395470f66e32c439fdf2"),
    0x3b01a60: (400, "4f6eade3cf7a0921ea4af56cb58df456a22c191ca03a93bb62244c22d6bcc909"),
    0x37755f4: (400, "a20be026c4cde5152d1c8e57985e3f19052aa3d6fd98bfbc34f77127569962ba"),
    0x3b02264: (12, "adc9f3e5b3efb1679d73460143c5a90cc93c4997d74988d527d3fd9912aa97ef"),
    0x3b01bf0: (92, "867f6720e2ba6592693fe2dba8e59058833f065effafc5cdf7c8120060aad71c"),
}
SOURCES = {
    "derived/3.0.3/ghidra12.2/c/1a/03c01a60.c": "95a544ff19d6d2f8fea687a0c540bbbcdfc30b9c",
    "derived/3.0.3/ghidra12.2/c/55/038755f4.c": "5b4780e7167a1b37ff06fed9c21f38a76295510f",
}
TARGETS = {
    0x3b02264: "backend_job_thunk", 0x377407c: "participant_job_thunk",
    0x3773890: "participant_job_shared", 0x3b01bf0: "job_wrapper_dispatch",
    0x3afad3c: "backend_init", 0x3afd648: "find_match_done",
    0x3b09480: "search_update", 0x3b09a50: "search_update_dispatch",
}
CONTROL = {0x4acb868: 0x377407c, 0x4acb8a8: 0x4a60270, 0x4acb7d8: 0x59e6a60}
TABLES = {"ordinary_job_wrapper": 0x4a7c468, "participant_job_wrapper": 0x4a60280,
          "search_result_wrapper": 0x4a7c9c0}

def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf, get_bytes_va
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    for path, expected in SOURCES.items():
        b=(a.root/path).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=expected:
            raise ValueError("source drift "+path)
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
    for x,(n,h) in BODIES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("body drift "+hex(x))
    for q,v in CONTROL.items():
        if resolve(q)!=v:raise ValueError("GOT drift "+hex(q))
    entries=struct.unpack("<16I",checked(0x40e84e0,64))
    state_map=[{"result":i,"raw_state":v,"selected_by_mask":bool(0x80f7&(1<<i))} for i,v in enumerate(entries)]
    tables={}
    for name,t in TABLES.items():
        rows=[]
        for off in range(0,0x40,8):
            q=t+off;v=resolve(q)
            ok=isinstance(v,int) and start<=v<end and v%4==0
            rows.append({"offset":hex(off),"raw":checked(q,8).hex(),"relocation":rel.get(q),
                         "target":hex(v) if ok else None,"window":window(v,min(0x100,end-v)) if ok else []})
        tables[name]={"vptr":hex(t),"neighbors":rows}
    refs=[{"slot":hex(q),"target":hex(v),"name":TARGETS[v]} for q in rel if (v:=resolve(q)) in TARGETS]
    # Known initializer pointers do not establish vtable boundaries.
    initializer_neighbors=[]
    for q in (0x47f9968,0x4a7c308):
        if resolve(q)!=0x3afad3c:raise ValueError("initializer reference drift")
        initializer_neighbors.append({"initializer_slot":hex(q),"neighbors":[
            {"slot":hex(s),"raw":checked(s,8).hex(),"relocation":rel.get(s)} for s in range(q-0x80,q+0xc8,8)]})
    edges=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        d=w&0x3ffffff
        if d&0x2000000:d-=0x4000000
        x=start+i*4;t=x+d*4
        if t in TARGETS:
            lo=max(start,x-0x40);hi=min(end,x+0x84)
            edges.append({"site":hex(x),"target":hex(t),"name":TARGETS[t],"window":window(lo,hi-lo)})
    data={"schema":"acnh303-search-task-lifecycle-v1","verified_bodies":len(BODIES),"source_blobs":SOURCES,
          "body_bytes":sum(n for n,_ in BODIES.values()),"state_map":state_map,
          "wrapper_neighbors":tables,"initializer_neighbors":initializer_neighbors,
          "direct_edges":edges,"relative_references":refs,
          "windows":{"participant_shared":window(0x3773890,0x300),
                     "participant_thunk":window(0x377407c,8),
                     "backend_initializer_entry":window(0x3afad3c,0x180),
                     "matching":window(0x3afd6f8,0x240)},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Raw map entries outside mask are unused in this function. Neighbor slots may cross table boundaries. Static job dispatch does not establish result callback execution or live identity."}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_SEARCH_TASK_LIFECYCLE",json.dumps({"bodies":len(BODIES),"state_entries":len(state_map),"selected_entries":sum(r["selected_by_mask"] for r in state_map),"edges":len(edges),"refs":len(refs)}))
if __name__=="__main__":main()
