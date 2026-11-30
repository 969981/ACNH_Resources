#!/usr/bin/env python3
"""Independent signed BC5 mip-zero decode compared with the pinned PNG exporter."""
import argparse,hashlib,json,math,struct,tempfile
from pathlib import Path
from PIL import Image
from acnh303_babybed_texture_export import extract,convert
from acnh303_parasol_model_evidence import SOURCES,gitsha,NCA

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def signed(v):return v if v<128 else v-256
def palette(block,integer):
    a,b=map(signed,block[:2])
    if integer:
        # Reproduce the pinned converter's integer truncation for comparison.
        vals=[a,b]+([math.trunc(((6-i)*a+(i+1)*b)/7) for i in range(6)] if a>b else
                     [math.trunc(((4-i)*a+(i+1)*b)/5) for i in range(4)]+[-127,127])
        return [max(-127,v) for v in vals]
    a,b=max(-127,a),max(-127,b)
    return [a,b]+([((6-i)*a+(i+1)*b)/7 for i in range(6)] if a>b else
                   [((4-i)*a+(i+1)*b)/5 for i in range(4)]+[-127,127])
def channel(block,integer):
    vals=palette(block,integer);bits=int.from_bytes(block[2:8],"little")
    return [vals[(bits>>(3*i))&7] for i in range(16)]
def address(x,y,bw,bh,tile):
    xb=x*16
    if tile==1:return y*((bw*16+31)//32*32)+xb
    return ((y//(8*bh))*512*bh*((bw*16+63)//64)+(xb//64)*512*bh+
            ((y%(8*bh))//8)*512+(xb%64//32)*256+(y%8//2)*64+
            (xb%32//16)*32+(y%2)*16+xb%16)
def decode(b,tex):
    pos=int(tex["brti_offset_hex"],16);w,h=tex["width"],tex["height"]
    require(b[0xc:0xe]==b"\xff\xfe" and b[0x20:0x24]==b"NX  ","unsupported endian/platform")
    u16=lambda off:struct.unpack_from("<H",b,pos+off)[0]
    u32=lambda off:struct.unpack_from("<I",b,pos+off)[0]
    require(u32(0x1c)==0x1e02 and list(b[pos+0x58:pos+0x5c])==[2,3,0,1],"unexpected BC5 layout")
    tile=u16(0x12);bh=1<<(u32(0x34)&7);size=u32(0x50)
    ptr=struct.unpack_from("<Q",b,pos+0x70)[0]
    require(ptr+8<=len(b),"mip table bounds")
    start=struct.unpack_from("<Q",b,ptr)[0]
    require(tile in (0,1) and bh<=32 and 0<start<start+size<=len(b),"surface bounds")
    bw=(w+3)//4;hh=(h+3)//4
    integer=bytearray(w*h*2);ideal=bytearray(w*h*2);max_endpoint=0
    errors=[]
    for y in range(hh):
        for x in range(bw):
            off=address(x,y,bw,bh,tile)
            require(off+16<=size,"BC5 block bounds")
            block=b[start+off:start+off+16]
            for c in (0,1):
                q=block[c*8:c*8+8];iv=channel(q,True);fv=channel(q,False)
                max_endpoint+=sum(v==128 for v in q[:2])
                for i,(v,f) in enumerate(zip(iv,fv)):
                    px=x*4+i%4;py=y*4+i//4
                    if px>=w or py>=h:continue
                    idx=(py*w+px)*2+c
                    integer[idx]=(v+127)*255//254
                    ideal[idx]=max(0,min(255,round((f+127)*255/254)))
                    errors.append(abs((integer[idx]/127.5-1)-f/127))
    return integer,ideal,{"tile_mode":tile,"block_height":bh,"image_size":size,"mip0_offset":start,
        "negative_128_endpoints":max_endpoint,"signed_quantization_mae":sum(errors)/len(errors),"signed_quantization_max":max(errors)}
def run(root,wimgt,out):
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for stem,expected in SOURCES.items():
        rel="Model/"+stem+".Nin_NX_NVN.zs"
        original,containers=extract(root/NCA/"1"/rel,rel)
        require(gitsha(original)==expected and len(containers)==1,"source identity")
        c=containers[0];b=c["bntx_bytes"]
        with tempfile.TemporaryDirectory() as temp:
            pngs=convert(wimgt,b,Path(temp),180)
            require(len(pngs)==len(c["native_textures"]),"PNG count")
            for t in c["native_textures"]:
                if not t["name"].endswith("_Nrm"):continue
                p=next(x[0] for x in pngs if x[0].name==f"decoded.img{t['index']:03d}.png")
                im=Image.open(p).convert("RGBA")
                require(im.size==(t["width"],t["height"]),"PNG dimensions")
                actual=bytes(v for pix in im.getdata() for v in pix[:2])
                expected_rg,ideal,meta=decode(b,t)
                diff=[abs(a-b) for a,b in zip(actual,expected_rg)]
                errors=[abs(a-b) for a,b in zip(actual,ideal)]
                row={"source":stem,"texture":t["name"],"dimensions":list(im.size),"rg_values":len(actual),
                    "bntx_sha256":sha(b),"png_sha256":sha(p.read_bytes()),"exact_converter_rg":not any(diff),
                    "converter_mismatch_values":sum(v!=0 for v in diff),"converter_max_error":max(diff),
                    "ideal_rg_mae":sum(errors)/len(errors),"ideal_rg_max_error":max(errors),
                    "png_blue_values":sorted(set(im.getchannel("B").getdata())),
                    "png_alpha_values":sorted(set(im.getchannel("A").getdata())),**meta}
                rows.append(row);print("PARASOL_SNORM_AUDIT "+json.dumps(row,separators=(",",":")))
                Image.frombytes("RGB",im.size,bytes(v for i in range(0,len(ideal),2) for v in (ideal[i],ideal[i+1],0))).save(out/f"{stem}_ideal_rg.png")
    require(len(rows)==3,"normal coverage")
    report={"schema":"acnh303-parasol-snorm-transfer-audit-v1","rows":rows,
        "all_converter_rg_exact":all(x["exact_converter_rg"] for x in rows),
        "native_runtime_verified":False,"production_render_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")
    require(report["all_converter_rg_exact"],"converter RG transfer mismatch")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","wimgt","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.root,a.wimgt,a.out)
