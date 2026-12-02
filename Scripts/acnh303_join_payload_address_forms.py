#!/usr/bin/env python3
"""Bounded MOVZ+ADD register candidate scan with six known native controls."""
import argparse,hashlib,json,struct
from pathlib import Path
OFFSETS={0x5130,0x5180,0x5bec,0x5d5c,0x20d8,0x20e0,0x2110,0x2310,0x6438,0x6440,0x649c,0x661c}
CONTROLS={0x3772354:0x20d8,0x3772368:0x5130,0x377237c:0x6438,0x3770dcc:0x20d8,0x3770e0c:0x5130,0x3770e4c:0x6438}
SOURCES={
"derived/3.0.3/ghidra12.2/c/c0/002cc058.c":"b47332b2c0f93d03bc7f65e394c3b6d422681867",
"derived/3.0.3/ghidra12.2/c/24/002524c0.c":"c730f40fffdb323cbd13e77627b1fb78f9ed89d4",
"derived/3.0.3/ghidra12.2/c/c0/002cc034.c":"5ec2a71c07bae33e70704800a1840c0ae2ee0d63",
"derived/3.0.3/ghidra12.2/c/a2/0030a258.c":"6053ce97fea4680882cf3c0d8b4a0810cf847079",
"derived/3.0.3/ghidra12.2/c/c0/002cc0f4.c":"44a0dd4be4570d349f39f21edc069116872e0066",
"derived/3.0.3/ghidra12.2/c/47/00244768.c":"0ef35c0a9b614be2e6cc52b0cfe3ead34a2b9036",
"derived/3.0.3/ghidra12.2/c/c0/002cc04c.c":"811e58650467d08c514b49d30d1e670bfc274e88"}
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    for path,h in SOURCES.items():
        b=(a.root/path).read_bytes()
        if hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()!=h:raise ValueError("source drift "+path)
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    start,code=mapped[0];end=start+len(code);cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def checked(x,n):
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n):raise ValueError("mirror mismatch "+hex(x))
        return b
    def window(x,n):
        return [{"rva":hex(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in cs.disasm(checked(x,n),x)]
    hits=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",code)):
        if w&0x7fe00000!=0x52800000:continue
        off=(w>>5)&0xffff;reg=w&31
        if off not in OFFSETS or reg==31:continue
        x=start+i*4
        for delta in (4,8,12,16,20,24):
            y=x+delta
            if y>=end:break
            q=struct.unpack_from("<I",code,i*4+delta)[0]
            if q&0xffe0fc00==0x8b000000 and (q>>16)&31==reg:
                lo=max(start,x-0x20);hi=min(end,y+0x44)
                hits.append({"constant_site":hex(x),"address_site":hex(y),"offset":hex(off),"base_reg":(q>>5)&31,"dest_reg":q&31,"window":window(lo,hi-lo)})
                break
            ins=next(cs.disasm(code[i*4+delta:i*4+delta+4],y),None)
            if ins is None or ins.mnemonic in ("b","bl","br","blr","ret") or ins.mnemonic.startswith(("b.","cb","tb")):break
            _,writes=ins.regs_access()
            if any(ins.reg_name(r) in ("w"+str(reg),"x"+str(reg)) for r in writes):break
    actual={(int(h["address_site"],16),int(h["offset"],16)) for h in hits}
    if not set(CONTROLS.items())<=actual:raise ValueError("known copy/reset address form not recovered")
    data={"schema":"acnh303-join-payload-address-forms-v1","source_blobs":SOURCES,"positive_controls":{hex(x):hex(v) for x,v in CONTROLS.items()},"candidates":hits,"runtime_verified":False,"production_eligible":False,"limits":"Bounded MOVZ+ADD register forms only; not CFG or receiver provenance. MOVK, multiple ADDs, aliases and other indirect forms not covered. No live values."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_JOIN_PAYLOAD_ADDRESS_FORMS",json.dumps({"sources":len(SOURCES),"controls":len(CONTROLS),"candidates":len(hits)}))
if __name__=="__main__":main()
