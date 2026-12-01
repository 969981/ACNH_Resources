#!/usr/bin/env python3
"""META-093/094: scoped native ID projection and raw calendar structure evidence."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from acnh303_calendar_dispatch import EXPECTED

def project_id(item, table17, table4, runtime_subtypes=None):
    """Static model of 0277D6C4; None denotes unresolved runtime state."""
    if len(item)!=8 or len(table17)!=17 or len(table4)!=4:
        raise ValueError("invalid native input")
    ident=int.from_bytes(item[:2],"little")
    if ident in (0x16a1,0x3100):
        return ident
    mode=item[3]&3
    sub=(item[3]>>2)&15
    if mode==0:
        return ident
    if mode==1:
        return table17[sub]
    if mode==2:
        return 0x1180
    if sub==15:
        return table17[16]
    if runtime_subtypes is None:
        return None
    if len(runtime_subtypes)!=3:
        raise ValueError("expected three runtime subtype values")
    # 01B03610 compares globals in order, including duplicate values.
    k=next((i+1 for i,v in enumerate(runtime_subtypes) if sub==v),0)
    if k:
        return table4[k]
    return {10:0x306,11:0x3a19}.get(sub,0x1225)

def compare_projected(left,right,left_id,right_id,valid_catalog=None,predicate_left=None,predicate_right=None):
    """0277D7B4 conditional result. Explicit evidence inputs, not a catalog oracle."""
    if len(left)!=8 or len(right)!=8:
        raise ValueError("expected eight-byte items")
    if left_id is None or right_id is None:
        return None
    if left_id!=right_id:
        return False
    if left[3]==right[3] or not (left[3]&3) or not (right[3]&3):
        return True
    if valid_catalog is False or predicate_left is False or predicate_right is False:
        return True
    if valid_catalog is True and predicate_left is True and predicate_right is True:
        return False
    return None

def calendar_profile(blob):
    count,size,n=struct.unpack_from("<IIH",blob)
    assert (count,size,n)==(53,24,20) and blob[12:16]==b"VSCB"
    fields={f"{k:08X}":v for k,v in struct.iter_unpack("<II",blob[28:28+n*8])}
    assert set(fields)=={"287DB05D","D5692BFF",*(x for row in EXPECTED for x in row)}
    rows=[blob[28+n*8+i*size:28+n*8+(i+1)*size] for i in range(count)]
    dates=[(r[fields["287DB05D"]],r[fields["D5692BFF"]]) for r in rows]
    assert all(a<b for a,b in zip(dates[:42],dates[1:43]))
    assert dates[42]==(12,31) and dates[43:]==[(1,1)]*10
    assert all(r[fields[k]]==0 for r in rows[43:] for group in EXPECTED for k in group)
    return dict(row_count=count,row_width=size,field_offsets=fields,
                ordered_prefix_rows=43,trailing_zero_output_rows=10,
                dates=dates,mode_domains=[dict(mode=m,hemisphere=h,crc32=k,values=sorted({r[fields[k]] for r in rows})) for h,g in enumerate(EXPECTED) for m,k in enumerate(g)],
                runtime_active_rows_verified=False)

def self_test():
    t17=list(range(100,117));t4=list(range(200,204))
    def item(id,flag):return struct.pack("<HBBI",id,0,flag,0)
    assert project_id(item(0x16a1,255),t17,t4)==0x16a1
    assert project_id(item(0x3100,255),t17,t4)==0x3100
    for s in range(16):
        assert project_id(item(123,4*s),t17,t4)==123
        assert project_id(item(123,4*s+1),t17,t4)==t17[s]
        assert project_id(item(123,4*s+2),t17,t4)==0x1180
    assert project_id(item(123,63),t17,t4)==116
    assert project_id(item(123,43),t17,t4)==None
    assert project_id(item(123,43),t17,t4,(1,2,3))==0x306
    assert project_id(item(123,47),t17,t4,(1,2,3))==0x3a19
    assert project_id(item(123,7),t17,t4,(1,1,1))==201
    assert project_id(item(123,11),t17,t4,(1,2,3))==202
    assert project_id(item(123,15),t17,t4,(1,2,3))==203
    a,b=item(1,1),item(1,5)
    assert compare_projected(a,b,1,2)==False
    assert compare_projected(a,b,1,1)==None
    assert compare_projected(a,b,1,1,True,True,True)==False
    assert compare_projected(a,b,1,1,True,True,False)==True
    assert compare_projected(a,a,1,1)==True

def build(root,out):
    from acnh303_r100_nso_decode import decode
    root=root.resolve();out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):
        raise ValueError("output overlaps source")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    anchors={
      "d6/0277d6c4.c":("bVar1 & 3","bVar1 >> 2 & 0xf","DAT_04177938","DAT_04101d00","FUN_01b03610"),
      "36/01b03610.c":("DAT_0532a75c","DAT_0532a760","DAT_0532a764"),
      "d7/0277d7b4.c":("FUN_0277d6c4(param_2)","FUN_01b032d0","0x3000000"),
      "ca/01afca60.c":("-0x6f43f7ab","FUN_01ae7a70","& 0xf7 | bVar1"),
      "00/01af0020.c":("0x4c9ba961","< 2","FUN_01b032d0"),
      "32/01b032d0.c":("0x6012035","FUN_01afd600","0x49"),
      "a5/01aea570.c":("-0x6f43f7ab","& 0xfffc | param_2 & 3"),
      "58/01b058c8.c":("0xb1","0x16a2","0xe98e0"),
      "f2/0277f248.c":("FUN_01af0020","param_1[2] = (ushort)*(byte *)((long)param_1 + 5) << 8")
    }
    hashes={}
    for name,terms in anchors.items():
        data=(croot/name).read_bytes()
        assert all(s.encode() in data for s in terms),name
        hashes[name]=hashlib.sha256(data).hexdigest()
    dictionary=json.loads((root/"metadata/item-field-dictionary.json").read_text())
    fields={f["crc32"]:f["original_name"] for f in dictionary["fields"] if f["source_table"]=="ItemKind"}
    assert {k:fields[k] for k in ("90BC0855","4C9BA961","06012035")}=={"90BC0855":"CanFtr","4C9BA961":"MultiHoldMaxNum","06012035":"CanGift"}
    elf,nso,mapped,_,raw,_,_=decode(root)
    t17=list(struct.unpack("<17I",raw(0x04177938-0x100000,68)))
    t4=list(struct.unpack("<4I",raw(0x04101d00-0x100000,16)))
    cal=(rom/"Bcsv/SeasonCalendar.bcsv").read_bytes()
    result=dict(schema="acnh-reference-instance-evidence-v1",id_table17=t17,id_table4=t4,
                runtime_subtype_globals=["0532A75C","0532A760","0532A764"],runtime_subtypes_verified=False,
                calendar=calendar_profile(cal),item_kind_fields={k:fields[k] for k in ("90BC0855","4C9BA961","06012035")},
                source_sha256={**hashes,"ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest(),"SeasonCalendar":hashlib.sha256(cal).hexdigest()},
                normalization_complete=False,runtime_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    (out/"instance_calendar_evidence.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("INSTANCE_CALENDAR_EVIDENCE",json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    self_test()
    if a.root is not None and a.out is not None:
        build(a.root,a.out)
    elif a.root is not None or a.out is not None:
        p.error("--root and --out must be supplied together")
    else:
        print("synthetic projection checks passed")
