#!/usr/bin/env python3
"""Readable ACNH native and NHSE resource exports. Python 3.10+, stdlib only."""
import argparse
import csv
import re
import zlib
from pathlib import Path

FLAGS = ["CanPut","CanSetItem","CanFtr","CanBury","CanPlant","CanEat","CanSell","CanSellSimple","CanGift","CanSetChest","CanSetCloset","CanSetInTrashBox","CanPutWallAndFloor","CanNpcPresent","CanNpcBirthdayPresent","CanUsePhotoStudio","CantTakeOver","IsCollectAchievement"]
SKIP = set(["TopsDefault","Tops","OnePiece","MarineSuit","BottomsDefault","Bottoms","Shoes","None"])
def read_csv(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))
def write_csv(p, rows):
    with p.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
def crc(n):
    return "hash_%08X" % (zlib.crc32((n+" u8").encode()) & 0xffffffff)
def signed(n):
    return n-65536 if n>=32768 else n
def enum_map(p):
    s=p.read_text(encoding="utf-8-sig")
    s=re.search(r"public enum \w+\s*:\s*\w+\s*\{([\s\S]*?)\}",s)[1]
    s=re.sub(r"//[^\n]*","",s)
    out={}; i=0
    for token in s.split(","):
        token=token.strip()
        if not token: continue
        m=re.fullmatch(r"(\w+)(?:\s*=\s*(byte\.MaxValue|ushort\.MaxValue|\d+))?",token)
        if not m: raise ValueError(token)
        if m[2]: i={"byte.MaxValue":255,"ushort.MaxValue":65535}.get(m[2], int(m[2]) if m[2].isdigit() else 0)
        out[i]=m[1]; i+=1
    return out
def dims(k):
    m=re.fullmatch(r"S_(\d+)_(\d+)x(\d+)_(\d+)(?:_(Wall|Rug))?",k or "")
    if not m: return ("","","")
    return ("%g"%(int(m[1])+int(m[2])/10), "%g"%(int(m[3])+int(m[4])/10),m[5] or "Floor")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,default=Path("."))
    ap.add_argument("--nhse",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--itemparam-named",action="store_true")
    a=ap.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    native=a.root/"UnPack/1/Bcsv"; src=a.nhse/"NHSE.Core/Structures/Item"; byte=a.nhse/"NHSE.Core/Resources/byte"
    h,*rows=read_csv(native/"ItemKind.csv")
    rename={"hash_54706054":"kind_id","hash_87BF00E8":"label","hash_036E8EBE":"label_jp","hash_4C9BA961":"MultiHoldMaxNum_raw_u16",**{crc(n):n for n in FLAGS}}
    for n in FLAGS:
        i=h.index(crc(n))
        if any(r[i] not in ("0","1") for r in rows): raise ValueError(n)
    si=h.index("hash_4C9BA961"); li=h.index("hash_87BF00E8"); ki=h.index("hash_54706054")
    write_csv(a.out/"ItemKind.named.csv",[[rename.get(v,v) for v in h]+["MultiHoldMaxNum_s16"]]+[r+[signed(int(r[si]))] for r in rows])
    maps=[enum_map(src/(n+".cs")) for n in ("ItemKind","ItemSizeType","ItemMenuIconType")]
    code={v:k for k,v in maps[0].items()}
    text=(src/"ItemInfo.cs").read_text(encoding="utf-8-sig")
    block=re.search(r"MaxCountByKind\s*=\s*new\(\)\s*\{([\s\S]*?)\};",text)[1]
    entries=[(k,int(v)) for k,v in re.findall(r"\{(\w+),\s*(\d+)\}",block)]
    runtime=dict(entries)
    write_csv(a.out/"ItemStack.nhse.csv",[["nhse_kind_code","nhse_kind","max_stack_count"]]+[[code[k],k,v] for k,v in entries])
    stack=[["kind_id","native_label","raw_u16","raw_s16","nhse_dumper_candidate","nhse_runtime_value","status"]]
    for r in rows:
        s=signed(int(r[si])); label=r[li]; k="Kind_"+label
        stack.append([r[ki],label,r[si],s,"" if label in SKIP else 10 if s==-1 else 1 if s==0 else s,runtime.get(k,""),"skip" if label in SKIP else "unmapped" if k not in code else "mapped"])
    write_csv(a.out/"ItemStack.native.csv",stack)
    counts=[]
    for j,n in enumerate(("item_kind","item_size","item_menuicon","item_sort_order")):
        b=(byte/(n+".bin")).read_bytes(); width=2 if j==2 else 1
        if len(b)%width: raise ValueError(n)
        counts.append(len(b)//width)
        head=["item_id","raw_value"]+(["enum_name"] if j<3 else [])+(["width_tiles","height_tiles","surface"] if j==1 else [])
        result=[head]
        for i in range(counts[-1]):
            val=int.from_bytes(b[i*width:(i+1)*width],"little"); row=[i,val]
            if j<3: row.append(maps[j].get(val,""))
            if j==1: row.extend(dims(row[-1]))
            result.append(row)
        write_csv(a.out/(n+".csv"),result)
    if len(set(counts))!=1: raise ValueError("NHSE arrays disagree in length")
    if a.itemparam_named:
        h,*rows=read_csv(native/"ItemParam.csv")
        rename={"hash_54706054":"item_id","hash_FC275E86":"kind_label","hash_3FEBC642":"internal_name","hash_5270EB75":"kind_label_crc32","hash_E06FB090":"size","hash_348D7B06":"menu_icon","hash_690E3379":"cloth_group","hash_A6B1A7FD":"color1","hash_B7CCCD84":"color2","hash_02169DC7":"color_group_sort_id"}
        write_csv(a.out/"ItemParam.named.csv",[[rename.get(k,k) for k in h]]+rows)
    print("NHSE slots:",counts,"native kinds:",len(stack)-1,"runtime stack entries:",len(entries))
if __name__=="__main__":
    main()
