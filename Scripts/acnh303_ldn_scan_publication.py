#!/usr/bin/env python3
"""Pin LDN scan output arguments, copy loops, and publication boundaries."""
import argparse, hashlib, json, struct
from pathlib import Path
RANGES={
0x14b124:(0x94,"fe56359738602ded54f2a81c4d150a0500fbc6032b429414cefd991f4a7c5d15"),
0x14b254:(0x40,"9d61a1ad6a9371abc9165fb4f57415b7b5d6dd366b258ee7a3fbab7cdd5efc25"),
0x14b2d4:(0x2c,"21bc43f433377d905fd99a1f6cb31127244c0c15c184e717480931a4ca02829d"),
0x14bff4:(0x94,"a0a81c11ecae413c1455602a335b4017a83e022e1c138d91376e16c90fddf68d"),
0x14c130:(0x40,"cec4c9b404f4404758c5947313eb90b1a0b78286a9b366e44db12daf533e6bb9"),
0x14c1b4:(0x28,"fe54297d18119716f0d3cd075ce9b78dd6822f40315b9ba105bc73c6cc17269b")}
PATHS={
"scan":{"start":0x14b124,"end":0x14b300,"lock":0x14b134,"sdk":0x14b1b0,"copy":0x14b270,"publish":0x14b290,"unlock":0x14b2dc,"target":0x3f050b0},
"scan_private":{"start":0x14bff4,"end":0x14c1dc,"lock":0x14c004,"sdk":0x14c080,"copy":0x14c14c,"publish":0x14c16c,"unlock":0x14c1b8,"target":0x3f05100}}
SYMBOLS={
"50/040050b0.c":"nn::ldn::Scan(",
"51/04005100.c":"nn::ldn::ScanPrivate",
"44/04004470.c":"PTR_memcpy_",
"44/04004450.c":"PTR_memset_"}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        b=checked(x,n)
        return [{"rva":hex(i.address),"op":i.mnemonic,"args":i.op_str,"bytes":bytes(i.bytes).hex()} for i in cs.disasm(b,x)]
    for x,(n,h) in RANGES.items():
        if hashlib.sha256(checked(x,n)).hexdigest()!=h:raise ValueError("native drift "+hex(x))
    source_hashes={}
    for path,marker in SYMBOLS.items():
        pth=a.root/"derived/3.0.3/ghidra12.2/c"/path
        b=pth.read_bytes()
        if marker not in b.decode("utf-8"):raise ValueError("symbol marker missing "+path)
        source_hashes[path]=hashlib.sha256(b).hexdigest()
    paths={}
    for name,p in PATHS.items():
        w=window(p["start"],p["end"]-p["start"]);by={int(i["rva"],16):i for i in w}
        def expect(q,op,args):
            if (by[q]["op"],by[q]["args"])!=(op,args):raise ValueError("instruction drift "+hex(q))
        for k,t in [("lock",0x1214c4),("sdk",p["target"]),("copy",0x3f04470),("unlock",0x1214c8)]:
            expect(p[k],"bl",f"#{hex(t)}")
        expect(p["sdk"]-0x14,"mov","w2, #0x18")
        expect(p["sdk"]-0xc,"mov","w8, #0x8398")
        expect(p["sdk"]-4,"mov","x1, x22")
        expect(p["copy"]+0xc,"add","x23, x23, #0x488")
        expect(p["copy"]+0x10,"add","x21, x21, #0x480")
        expect(p["publish"],"str","w8, [x9, #0x488]")
        paths[name]={"sites":{k:hex(v) for k,v in p.items()},"window":w}
    # Search for other direct SDK callsites, including tails, to separate additional consumers.
    calls=[]
    def sx(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7c000000!=0x14000000:continue
        x=start+i*4;t=x+4*sx(w&0x3ffffff,26)
        if t in (0x3f050b0,0x3f05100):
            lo=max(start,x-0x40);hi=min(end,x+0x44)
            calls.append({"site":hex(x),"target":hex(t),"window":window(lo,hi-lo)})
    data={"schema":"acnh303-ldn-scan-publication-v1","native_ranges":len(RANGES),"native_bytes":sum(n for n,h in RANGES.values()),"symbol_source_sha256":source_hashes,
          "paths":paths,"sdk_direct_calls":calls,"layout":{"out_records":0x1798,"out_count":0x8398,"max_count":24,"source_stride":0x480,"wrapper_stride":0x488,"wrapper_pointer":0x370,"wrapper_payload_offset":8,"published_count":0x488},
          "runtime_verified":False,"production_eligible":False,
          "limits":"SDK import wrappers identify API output arguments, not internal SDK writes or network packet provenance. Copy-loop gates and errors require full CFG analysis; no generation counter or identity equivalence proven. No game execution."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_LDN_SCAN_PUBLICATION",json.dumps({"ranges":len(RANGES),"bytes":data["native_bytes"],"paths":len(paths),"symbols":len(source_hashes),"sdk_direct_calls":len(calls)}))
if __name__=="__main__":main()
