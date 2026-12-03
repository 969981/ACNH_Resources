#!/usr/bin/env python3
"""Pin native extraction and Leaf coordinate chain; test a static reference model."""
import argparse,hashlib,json,struct
from pathlib import Path
RANGES={
0x149a24:(0x3c,"bc8363085f689ebbf0f528f4d4015c9e2f9bec3e560860538f7b084509b11944"),
0x14a274:(0x48,"766173f4bf84e638eea31b0c8abd865f12847942a854db0629ed9a2365d63555"),
0x15048c:(0x34,"73cf0f35636944ac3b78274a987942793767c690bc48c2407d719f198860396c"),
0x144960:(0x18,"98014650f1d5284c22a814aed8e6229bb1011b7f160b3c8f7aabc285548fee26"),
0x14d9ec:(0x130,"c836e801ec25b31b46db6d5e2d939bf2c8f224be046ab233708cdb8a5c5b96d5"),
0x1505e8:(0x1c,"7eac89b9b9dcdda7d4b24ba2884b9f1435a90e4a4f4923d43a04fd4ff1715c64"),
0x1502f8:(0x74,"f764d646e37b0039761c2a40d8e1ca936f03578382e331f2988c414f21351cfd"),
0x15b4e8:(0xf4,"c0d17ce8a7017f94ba2a1bd8310db499dc35ccfab76cd20a0bf0bab7698cf533"),
0x15b394:(0x154,"d2502d6914efa1f920d047bf13eb168d78f7eb26a55e2f85d2712d91b757647b")}
def model(raw,header,scratch):
    # Model for immutable, valid-size Leaf input; explicitly retain prior buffers.
    if len(raw)!=0x480 or len(header)!=16 or len(scratch)!=384:raise ValueError("model buffer size")
    header=bytearray(header);scratch=bytearray(scratch)
    n=struct.unpack_from("<H",raw,0x26a)[0]
    converted=n if n<=384 else 0
    scratch[:converted]=raw[0x26c:0x26c+converted]
    h=min(converted,16)
    header[:h]=scratch[:h]
    if header[9]==0:header[9]=20
    prefix=header[9]
    length=converted-prefix
    result=0 if 0<length<=368 else (0x2c09 if length<=0 else 0x10c07)
    return {"converted":converted,"prefix":prefix,"key":struct.unpack_from("<I",header)[0],
            "result":result,"length":length if result==0 else 0,
            "payload":bytes(scratch[prefix:prefix+length]).hex() if result==0 else "",
            "header":header.hex()}
def fixtures():
    cases=[]
    # expected result, prefix, payload length; lengths <=9 preserve prior header[9].
    for n,p,prior,r,ep,ln in [(0,16,0,0x2c09,20,0),(4,16,7,0x2c09,7,0),
         (9,16,7,0,7,2),(10,0,7,0x2c09,20,0),(16,16,0,0x2c09,16,0),
         (17,16,0,0,16,1),(20,0,0,0x2c09,20,0),(21,0,0,0,20,1),
         (384,16,0,0,16,368),(384,15,0,0x10c07,15,0),
         (384,255,0,0,255,129),(385,16,7,0x2c09,7,0),
         (65535,16,0,0x2c09,20,0)]:
        raw=bytearray(0x480)
        struct.pack_into("<H",raw,0x26a,n)
        raw[0x26c:0x26c+384]=bytes(i%256 for i in range(384))
        raw[0x275]=p
        header=bytearray([0x55]*16);header[9]=prior
        actual=model(raw,header,bytearray(384))
        if (actual["result"],actual["prefix"],actual["length"])!=(r,ep,ln):raise ValueError("fixture mismatch")
        if r==0 and actual["payload"]!=raw[0x26c+ep:0x26c+ep+ln].hex():raise ValueError("payload mismatch")
        cases.append({"input_length":n,"input_prefix":p,"previous_prefix":prior,**actual})
    return cases
def main():
    import acnh303_r100_nso_decode as dec
    from acnh303_round11_elf_xref import parse_elf,get_bytes_va
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    elf,_,mapped,_,raw,_,rel=dec.decode(a.root)
    secs=parse_elf(elf);base=min(s["vaddr"] for s in secs)&~0xfff
    def resolve(q):
        r=rel.get(q)
        return r.get("addend") if r and r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    for x,(n,h) in RANGES.items():
        b=raw(x,n)
        if b!=get_bytes_va(elf,secs,base+x,n) or hashlib.sha256(b).hexdigest()!=h:raise ValueError("native drift "+hex(x))
    vp=0x47427f8
    if resolve(0x4acd570)!=vp-16:raise ValueError("concrete table drift")
    for k,t in [(0x98,0x14a274),(0xa0,0x14a27c),(0xa8,0x14a284),(0x1e0,0x149a24)]:
        if resolve(vp+k)!=t:raise ValueError("slot drift")
    cases=fixtures()
    data={"schema":"acnh303-record-extract-model-v1","native_ranges":len(RANGES),"native_bytes":sum(n for n,h in RANGES.values()),
          "allocation_request":0x8448,"coordinates":{"receiver":{"length":0x272,"data":0x274},"leaf":{"length":0x282,"data":0x284},"raw_copy":{"length":0x26a,"data":0x26c,"prefix":0x275}},
          "capacities":{"header_copy":16,"payload":368,"transform":384},"fixtures":cases,
          "runtime_verified":False,"production_eligible":False,"limits":"Synthetic reference tests only; immutable input, retained buffers. Does not execute game code or prove buffer lifetime, copy thunk symbol, or identity semantics."}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("ARRIVAL_RECORD_EXTRACT_MODEL",json.dumps({"ranges":len(RANGES),"bytes":data["native_bytes"],"fixtures":len(cases)}))
if __name__=="__main__":main()
