#!/usr/bin/env python3
"""R15H native BNTX top mip and FMAT texture reference catalog."""
import argparse,collections,hashlib,json,struct
from pathlib import Path
import numpy as np
from PIL import Image
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
def unpack(b,f,o):return struct.unpack_from("<"+f,b,o)[0]
def u(b,o):return unpack(b,"I",o)
def h(b,o):return unpack(b,"H",o)
def q(b,o):return unpack(b,"Q",o)
def name(b,p):
    n=h(b,p);assert 0<n<256 and p+2+n<len(b) and b[p+2+n]==0
    return b[p+2:p+2+n].decode("utf8")
FORMATS={0x0201:(1,0,"R8","L"),0x0b06:(4,0,"RGBA8","RGBA"),0x1a06:(8,1,"BC1","RGBA"),0x1a01:(8,1,"BC1","RGBA"),0x1d01:(8,4,"BC4","L"),0x1e01:(16,5,"BC5","RGB"),0x1e02:(16,5,"BC5S","RGB"),0x2001:(16,7,"BC7","RGBA")}
def decode_bntx(b):
    assert b[:4]==b"BNTX" and u(b,0x1c)==len(b) and b[0x20:0x24]==b"NX  "
    n=u(b,0x24);tab=q(b,0x28);assert 0<n<=4096 and tab+n*8<=len(b)
    seen=set()
    for i in range(n):
        a=q(b,tab+8*i);assert b[a:a+4]==b"BRTI"
        fmt=u(b,a+0x1c);width=u(b,a+0x24);height=u(b,a+0x28);depth=u(b,a+0x2c);array=u(b,a+0x30);log=u(b,a+0x34);mips=h(b,a+0x16);size=u(b,a+0x50);mp=q(b,a+0x70);nm=name(b,q(b,a+0x60))
        assert nm not in seen;seen.add(nm);assert depth==array==1 and b[a+0x12]==0 and 0<=log<=5 and 0<width<=8192 and 0<height<=8192 and 0<mips<=16
        start=q(b,mp);end=q(b,mp+8) if mips>1 else start+size;assert 0<start<end<=start+size<=len(b)
        bs,k,codec,mode=FORMATS[fmt];bw,bh=(width,height) if k==0 else ((width+3)//4,(height+3)//4);block_height=1<<log;gobs=(bw*bs+63)//64
        y,x=np.indices((bh,bw),dtype=np.int64);xb=x*bs
        offsets=(y//(8*block_height))*512*block_height*gobs+(xb//64)*512*block_height+((y%(8*block_height))//8)*512+((xb%64)//32)*256+((y%8)//2)*64+((xb%32)//16)*32+(y%2)*16+xb%16
        assert int(offsets.max())+bs<=end-start and len(np.unique(offsets))==bw*bh
        payload=np.frombuffer(b,dtype=np.uint8)[start+offsets[...,None]+np.arange(bs)].tobytes();assert len(payload)==bw*bh*bs
        im=Image.frombytes(mode,(width,height),payload) if k==0 else Image.frombytes(mode,(width,height),payload,"bcn",(k,codec))
        yield dict(name=nm,width=width,height=height,format=hex(fmt),codec=codec,mips=mips,block_height=block_height,offset=start,top_mip_linear_sha256=sha(payload),pixel_sha256=sha(im.tobytes()),mode=mode,channel_selector_hex=b[a+0x58:a+0x5c].hex()),im
def fmat_refs(b):
    assert b[:4]==b"FRES" and u(b,8)==0x90000 and u(b,0x1c)==len(b)
    model=q(b,0x28);count=h(b,0xdc);assert 0<count<=128
    for mi in range(count):
        m=model+mi*0x78;assert b[m:m+4]==b"FMDL";mn=name(b,q(b,m+8));ma=q(b,m+0x38);sh=q(b,m+0x28);nmat=h(b,m+0x6c);ns=h(b,m+0x6a)
        for i in range(nmat):
            p=ma+i*0xa8;assert b[p:p+4]==b"FMAT";refs=q(b,p+0x30);n=b[p+0x9d];assert n<=64
            textures=[name(b,q(b,refs+j*8)) for j in range(n)];shapes=[]
            for j in range(ns):
                s=sh+j*0x60;assert b[s:s+4]==b"FSHP";idx=h(b,s+0x52);assert idx<nmat
                if idx==i:shapes.append(name(b,q(b,s+8)))
            yield dict(model=mn,material=name(b,q(b,p+8)),material_index=i,shapes=shapes,texture_refs=textures)
def main(inp,out):
    out.mkdir(parents=True,exist_ok=True);png=out/"png";png.mkdir(exist_ok=True)
    b=(inp/"asset_evidence.json").read_bytes();assert sha(b)=="60cde00c31d16dd4dc34008b575dfa16dc4139aa6e3f067dee4fceebe0c72d5b"
    ev=json.loads(b);tex=[];refs=[];errs=[];byfile={}
    for r in ev:
        for m in r["leaves"]:
            if "bntx" in m:
                t=m["bntx"];f=inp/"raw"/t["file"];b=f.read_bytes();assert sha(b)==t["sha256"];recs=[];assert f.name not in byfile
                for j,(q0,im) in enumerate(decode_bntx(b)):
                    fn=f"{f.stem}-{j:02d}.png";p=png/fn;im.save(p,compress_level=3)
                    with Image.open(p) as reread:assert sha(reread.tobytes())==q0["pixel_sha256"] and reread.size==im.size
                    q0.update(file=fn,source=f.name,source_sha256=t["sha256"],target=r["model"],source_stem=r["stem"],role=r["role"],png_sha256=sha(p.read_bytes()));tex.append(q0);recs.append(q0)
                byfile[f.name]=recs
            if m["format"]=="bfres":
                b=(inp/"raw"/m["file"]).read_bytes();assert sha(b)==m["sha256"]
                try:
                    for q0 in fmat_refs(b):q0.update(target=r["model"],source=m["file"],source_sha256=m["sha256"]);refs.append(q0)
                except Exception as e:errs.append(dict(model=r["model"],source=m["file"],error=repr(e)))
    assert len(byfile)==220 and len(tex)==641
    bytarget=collections.defaultdict(list)
    for t in tex:bytarget[(t["target"],t["name"])].append(t)
    counts=collections.Counter()
    for r in refs:
        r["candidate_matches"]={}
        for nm in r["texture_refs"]:
            hits=bytarget[r["target"],nm];counts["references"]+=1;counts["resolved_name"]+=bool(hits);counts["unique_name"]+=len(hits)==1
            r["candidate_matches"][nm]=[dict(file=t["file"],source_stem=t["source_stem"],role=t["role"],pixel_sha256=t["pixel_sha256"]) for t in hits]
    assert len(refs)==136 and not errs and (counts["references"],counts["resolved_name"],counts["unique_name"])==(367,281,178)
    save(out/"texture_catalog.json",tex);save(out/"material_reference_candidates.json",refs);save(out/"fmat_errors.json",errs)
    report=dict(containers=len(byfile),textures=len(tex),formats=dict(collections.Counter(t["format"] for t in tex)),albedo=sum(t["name"].endswith("_Alb") for t in tex),materials=len(refs),fmat_errors=errs,**counts,runtime_verified=False,normal_semantics="BC5S diagnostic channels only; no native shader reconstruction")
    save(out/"report.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--inputs",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.inputs,a.out)
