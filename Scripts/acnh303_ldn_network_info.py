#!/usr/bin/env python3
"""Offline NetworkInfo layout and scan publication evidence."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={0x14b124:(476,"3ada67b15611ba1b83b65e387e6bca566be707b8a9ecc8f63f9f6e67a5cc8f06"),
        0x14bff4:(488,"7d7ccd20adcfb6dfede24e9f44d1c86d350c524157c769f84fb6f8e6b292f8a9")}
FIELDS=[("NetworkId",0,0x20),("CommonNetworkInfo",0x20,0x30),
        ("LdnNetworkInfo",0x50,0x430),("NodeCountMax",0x66,1),
        ("NodeCount",0x67,1),("Nodes",0x68,0x200),
        ("AdvertiseDataSize",0x26a,2),("AdvertiseData",0x26c,0x180)]
def decode_record(raw):
    if len(raw)!=0x480:raise ValueError("record size")
    n=struct.unpack_from("<H",raw,0x26a)[0]
    if n>0x180:raise ValueError("advertise size")
    return raw[0x26c:0x26c+n]
def fixtures():
    results=[]
    for n in (0,1,15,16,20,368,383,384,385,65535):
        raw=bytearray(0x480)
        struct.pack_into("<H",raw,0x26a,n)
        raw[0x26c:0x3ec]=bytes(i%256 for i in range(384))
        wrap=b"\x00"*8+raw
        leaf=b"\x00"*16+wrap
        if struct.unpack_from("<H",wrap,0x272)[0]!=n or struct.unpack_from("<H",leaf,0x282)[0]!=n:
            raise ValueError("coordinate mismatch")
        try:
            payload=decode_record(raw)
        except ValueError:
            if n<=384:raise
            results.append({"length":n,"accepted":False});continue
        if n>384 or payload!=wrap[0x274:0x274+n] or payload!=leaf[0x284:0x284+n]:
            raise ValueError("payload mismatch")
        results.append({"length":n,"accepted":True,"payload_sha256":hashlib.sha256(payload).hexdigest()})
    return results
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"op":i.mnemonic,"args":i.op_str,"bytes":bytes(i.bytes).hex()} for i in cs.disasm(checked(x,n),x)]
    by={}
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("native drift "+hex(x))
        by.update({int(i["rva"],16):(i["op"],i["args"]) for i in window(x,n)})
    controls={
        0x14b1fc:("cbz","w8, #0x14b218"),0x14b218:("cbz","w23, #0x14b244"),
        0x14b250:("b.lt","#0x14b290"),0x14b29c:("cbz","w8, #0x14b300"),
        0x14c0c8:("cbz","w8, #0x14c0f0"),0x14c0fc:("bl","#0x147918"),
        0x14c104:("cbz","w8, #0x14c120"),0x14c12c:("b.lt","#0x14c16c"),
        0x14c178:("cbz","w8, #0x14c1dc")}
    for q,expected in controls.items():
        if by.get(q)!=expected:raise ValueError("gate drift "+hex(q))
    tests=fixtures()
    extra={hex(x):window(x,n) for x,n in [(0x14b300,0x60),(0x14c1dc,0x60),(0x147918,0x200),(0x14853c,0xa0),(0x1586b0,0xb0)]}
    data={"schema":"acnh303-ldn-network-info-v1","fields":[{"name":k,"offset":x,"size":n} for k,x,n in FIELDS],
          "native_bytes":sum(n for n,h in RANGES.values()),"controls":len(controls),"fixtures":tests,
          "extra_windows":extra,"reference":"https://switchbrew.org/wiki/LDN_services",
          "runtime_verified":False,"production_eligible":False,
          "limits":"Public reverse-engineered SDK layout, not official Nintendo headers. Synthetic records only. Extra windows are bounded and may span adjacent functions. No proof of remote identity, callback completion on every path, or live behavior."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_LDN_NETWORK_INFO",json.dumps({"bytes":data["native_bytes"],"controls":len(controls),"fixtures":len(tests),"fields":len(FIELDS)}))
if __name__=="__main__":main()
