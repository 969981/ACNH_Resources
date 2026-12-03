#!/usr/bin/env python3
"""Pin header generation and inventory native record-field producer candidates."""
import argparse, hashlib, json, struct, zlib
from pathlib import Path
RANGES={
0x149ad8:(0xa4,"564a2b5e94e12bdd4a35a4cc195c28537ccf0d70a2b6a8bb5143efc4946c3fed"),
0x149b7c:(8,"183fc0504b0e989bb3cbf70a85c693cdad424230b5740b18795b5a065e916614"),
0x1474fc:(0x3c,"a91ce8b05153cf544e1230c07b8665d8b3024c7809e1117d86a463480eb3f289"),
0x149b8c:(0xd8,"2818d074b2ed698c92a904c77da8b0b3b2dbbcfea0a44e4cb10696fa96834e8c"),
0x149368:(0x1c,"bada9a9700838dc1f59b310ddeb27b3fe2ff5df43d9ef535fbc476f0b558364a"),
0x1574c4:(0x2c,"e7ae533c6542783642f5a1e45d1ff18d5260e68bfb7a6541bcee08f7b54fedeb")}
def crc_reference(data):
    c=0xffffffff
    for b in data:
        c^=b
        for _ in range(8):c=(c>>1)^(0xedb88320 if c&1 else 0)
    return c^0xffffffff
def header(a,data,b):
    return struct.pack("<IIBBHI",a,crc_reference(data),8,16,0,b)
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code)
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        x=max(start,x);n=min(n,end-x)
        return [{"rva":hex(i.address),"op":i.mnemonic,"args":i.op_str,"bytes":bytes(i.bytes).hex()} for i in cs.disasm(checked(x,n),x)]
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("native drift "+hex(x))
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    vp=0x47427f8
    for k,t in [(0x98,0x14a274),(0xb0,0x149ad8),(0xb8,0x149b7c),(0x130,0x149b8c),(0xf0,0x149310)]:
        if resolve(vp+k)!=t:raise ValueError("slot drift")
    lengths={0x26a,0x272,0x282};starts={0x26c,0x274,0x284}
    stores=[];loads=[];adds=[];calls=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        x=start+i*4;op=w&0xffc00000;imm=(w>>10)&0xfff
        kind=None
        if op==0x79000000 and imm*2 in lengths:kind="store"
        elif op==0x79400000 and imm*2 in lengths:kind="load"
        elif op==0x91000000 and imm in starts:kind="add"
        if kind:
            row={"site":hex(x),"window":window(x-0x30,0x78)}
            {"store":stores,"load":loads,"add":adds}[kind].append(row)
        if w&0x7c000000==0x14000000:
            t=x+4*sx(w&0x3ffffff,26)
            if t in (0x149ad8,0x149b7c,0x149b8c,0x185e20):
                calls.append({"site":hex(x),"target":hex(t),"window":window(x-0x30,0x78)})
    if not any(r["site"]=="0x149a28" for r in loads):raise ValueError("known extraction load absent")
    if not any(r["site"]=="0x149a40" for r in adds):raise ValueError("known extraction add absent")
    fixtures=[]
    for b in (b"",b"123456789",bytes(range(256)),bytes(range(256))*2):
        c=crc_reference(b)
        if c!=zlib.crc32(b):raise ValueError("crc mismatch")
        h=header(0x12345678,b,0x89abcdef)
        if len(h)!=16 or h[8:12]!=b"\x08\x10\x00\x00":raise ValueError("header mismatch")
        fixtures.append({"length":len(b),"crc32":hex(c),"header":h.hex()})
    if crc_reference(b"123456789")!=0xcbf43926:raise ValueError("known crc vector")
    data={"schema":"acnh303-header-producer-v1","native_ranges":len(RANGES),"native_bytes":sum(n for n,h in RANGES.values()),"fixtures":fixtures,"length_store_candidates":stores,"length_load_candidates":loads,"data_address_candidates":adds,"direct_calls":calls,
          "additional_windows":{hex(x):window(x,n) for x,n in [(0x185e20,0x240),(0x127acc,8),(0x127ad4,8),(0x149b8c,0xe0)]},
          "runtime_verified":False,"production_eligible":False,
          "limits":"Only unsigned immediate STRH/LDRH and ADD candidates for three known coordinate systems; does not cover all stores, aliases or bulk copies. Header fixtures are synthetic; CRC range business meaning and connection from generated header to received record unproven. No live game execution."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_HEADER_PRODUCER",json.dumps({"ranges":len(RANGES),"fixtures":len(fixtures),"stores":len(stores),"loads":len(loads),"adds":len(adds),"calls":len(calls)}))
if __name__=="__main__":main()
