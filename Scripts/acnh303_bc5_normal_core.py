#!/usr/bin/env python3
"""Bounded BRTI BC5 decode for NX surfaces; mip layout is a reference candidate."""
import math,struct
from array import array

def require(ok,msg):
    if not ok:raise ValueError(msg)
def palette(block,signed):
    a,b=block[:2]
    if signed:
        a,b=(max(-127,v if v<128 else v-256) for v in (a,b))
        lo,hi=-127,127
    else:lo,hi=0,255
    vals=[a,b]+([((6-i)*a+(i+1)*b)/7 for i in range(6)] if a>b else
        [((4-i)*a+(i+1)*b)/5 for i in range(4)]+[lo,hi])
    return [v/127 if signed else v/255 for v in vals]
def address(x,y,bw,bh,tile):
    xb=x*16
    if tile==1:return y*((bw*16+31)//32*32)+xb
    return ((y//(8*bh))*512*bh*((bw*16+63)//64)+(xb//64)*512*bh+
            ((y%(8*bh))//8)*512+(xb%64//32)*256+(y%8//2)*64+
            (xb%32//16)*32+(y%2)*16+xb%16)
def layout(b,tex):
    pos=int(tex["brti_offset_hex"],16)
    require(b[0xc:0xe]==b"\xff\xfe" and b[0x20:0x24]==b"NX  ","unsupported endian/platform")
    require(0<=pos and pos+0x78<=len(b),"BRTI bounds")
    u16=lambda off:struct.unpack_from("<H",b,pos+off)[0]
    u32=lambda off:struct.unpack_from("<I",b,pos+off)[0]
    fmt=u32(0x1c);tile=u16(0x12);bh=u32(0x34)&7
    count=u16(0x16);size=u32(0x50);ptr=struct.unpack_from("<Q",b,pos+0x70)[0]
    require(fmt in (0x1e01,0x1e02) and fmt==int(tex["format_hex"],16),"not BC5")
    require(tile in (0,1) and bh<=5 and 1<=count<=32 and count==tex["mip_count"],"unsupported layout")
    require(u32(0x2c)==1 and u32(0x30)==1,"not single-layer 2D texture")
    require(ptr+count*8<=len(b),"mip table bounds")
    starts=list(struct.unpack_from("<"+"Q"*count,b,ptr))
    require(0<starts[0]<starts[0]+size<=len(b),"surface bounds")
    end=starts[0]+size
    require(all(x<y for x,y in zip(starts,starts[1:])) and starts[-1]<end,"mip offsets")
    return {"format":fmt,"tile":tile,"base_block_height_log2":bh,"offsets":starts,
        "ends":starts[1:]+[end],"channel_mapping":list(b[pos+0x58:pos+0x5c]),"width":tex["width"],"height":tex["height"]}
def decode_mip(b,info,level):
    require(0<=level<len(info["offsets"]),"mip index")
    w=max(1,info["width"]>>level);h=max(1,info["height"]>>level)
    require(w*h<=16_777_216,"surface too large")
    bw=(w+3)//4;hh=(h+3)//4
    # Pinned nintoolbox reference policy, not independently verified on GPU.
    bh=1<<max(0,info["base_block_height_log2"]-level)
    start,end=info["offsets"][level],info["ends"][level]
    values=array("f",[0.0])*(w*h*2);seen=set();raw_blocks=bytearray();negative128=0
    for y in range(hh):
        for x in range(bw):
            off=address(x,y,bw,bh,info["tile"])
            require(off not in seen and off+16<=end-start,"mip block overlap/bounds")
            seen.add(off);block=b[start+off:start+off+16];raw_blocks.extend(block)
            for c in (0,1):
                q=block[c*8:c*8+8];pal=palette(q,info["format"]==0x1e02)
                negative128+=sum(v==128 for v in q[:2]) if info["format"]==0x1e02 else 0
                bits=int.from_bytes(q[2:8],"little")
                for i in range(16):
                    px=x*4+i%4;py=y*4+i//4
                    if px<w and py<h:values[(py*w+px)*2+c]=pal[(bits>>(3*i))&7]
    require(all(math.isfinite(v) and -1<=v<=1 for v in values),"decoded value range")
    return values,bytes(raw_blocks),{"level":level,"width":w,"height":h,"block_height":bh,
        "block_count":len(seen),"mip_offset":start,"mip_span":end-start,"negative_128_endpoints":negative128}
def normal_xyz(values,signed):
    result=bytearray();outside=0
    for i in range(0,len(values),2):
        x,y=values[i],values[i+1]
        if not signed:x,y=2*x-1,2*y-1
        z2=1-x*x-y*y
        if z2<0:
            outside+=1;length=math.hypot(x,y);x,y=x/length,y/length
        result.extend(max(0,min(255,round((v+1)*127.5))) for v in (x,y,math.sqrt(max(0,z2))))
    return bytes(result),outside
