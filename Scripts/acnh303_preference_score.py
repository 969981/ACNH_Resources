#!/usr/bin/env python3
"""3.0.3 bounded static reconstruction of two-pair scoring and runtime enum-array leads."""
import argparse,csv,hashlib,json,sqlite3,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from resource_upgrade_full_metadata import export,field,compact

def pair_score(x,y,a,b):
    # x,y: preference pair; a,b: candidate pair. Preserve order and duplicates.
    if a==b:
        if x==a:return 6.0 if x==y else 4.0
        return 3.0 if y==a else 0.0
    if a!=x:
        if a==y:return 5.0 if b==x else 2.5
        if b==x:return 3.0 if b==y else 2.5
        return 2.0 if b==y else 0.0
    if a!=y:return 5.5 if b==y else 3.5
    return 4.0

def appearance(color,style,other,gender):
    return min(8.0,max(0.0,(color+2*max(style,other)+3*gender)/3-4))

def final_score(weight_a,weight_b,weight_c,exponent,a,b,c):
    return (weight_a*a+weight_b*b+weight_c*c)**exponent

def build(root,out):
    root,out=root.resolve(),out.resolve()
    assert [pair_score(*x) for x in ((1,1,1,1),(1,2,1,1),(2,1,1,1),(2,2,1,1),(1,2,1,2),(2,1,1,2),(1,1,1,2),(2,2,1,2),(3,2,1,2),(3,4,1,2))]==[6,4,3,0,5.5,5,4,3,2,0]
    assert appearance(6,6,0,6)==8 and appearance(0,0,0,0)==0
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    # Addresses are Ghidra image VAs, not NSO-relative offsets.
    float_va=0x04179cb8
    weights=list(struct.unpack("<3f",raw(float_va-BASE,12)))
    start,code=mapped[0]
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    pages={0x05326000,0x04179000}
    hits=[]
    for i,(word,) in enumerate(struct.iter_unpack("<I",code)):
        if word&0x9f000000!=0x90000000:continue
        pc=BASE+start+i*4
        imm=((word>>5)&0x7ffff)<<2|((word>>29)&3)
        if imm&(1<<20):imm-=1<<21
        page=(pc&~0xfff)+(imm<<12)
        if page not in pages:continue
        rd=word&31
        lo=i*4;hi=min(len(code),lo+64)
        ins=list(cs.disasm(code[lo:hi],pc))
        # Exact offset token in bounded neighborhood, not register def-use proof.
        targets={0x05326000:("0xc78","0xc80"),0x04179000:("0xcb8",)}[page]
        matches=[t for t in targets if any(t in x.op_str for x in ins[1:])]
        if not matches:continue
        hits.append(dict(adrp_va=hex(pc),page_va=hex(page),register=rd,target_offsets_json=compact(matches),instructions_json=compact([dict(va=hex(x.address),bytes=bytes(x.bytes).hex(),text=x.mnemonic+" "+x.op_str) for x in ins]),status="bounded_page_offset_candidate"))
    # Style labels are hypotheses: only exact original strings and relocation
    # groups are emitted. A table match is NOT the runtime BSS array binding.
    expected={"Active","Cute","Cool","Elegant","Gorgeous","Simple"}
    locations={}
    for seg,data in mapped[1:]:
        for label in sorted(expected|{"None"}):
            needle=label.encode()+b"\0";off=-1
            while True:
                off=data.find(needle,off+1)
                if off<0:break
                if off==0 or data[off-1]==0:locations[seg+off]=label
    slots={slot:locations[r["addend"]] for slot,r in rel.items() if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in locations}
    style=[]
    for slot in sorted(slots):
        for n in (6,7):
            labels=[slots.get(slot+i*8) for i in range(n)]
            if set(labels)!=(expected if n==6 else expected|{"None"}):continue
            style.append(dict(table_va=hex(slot+BASE),entries=n,labels_json=compact(labels),runtime_binding_verified=0))
    storage=[]
    for va,size in ((0x05326c78,4),(0x05326c80,8)):
        try:b=raw(va-BASE,size);status="file_backed";v=b.hex()
        except ValueError:status="not_in_file_backed_nso_segments";v=None
        storage.append(dict(va=hex(va),width=size,raw_hex=v,status=status))
    out.mkdir(parents=True,exist_ok=False)
    pairs=[dict(preference1=x,preference2=y,item1=a,item2=b,score=pair_score(x,y,a,b)) for x in range(7) for y in range(7) for a in range(7) for b in range(7)]
    def defs(*args):return [field(k,z) for k,z in args]
    with sqlite3.connect(out/"preference_score_evidence.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        export(db,out,"pair_score_matrix",defs(("preference1","偏好一数值"),("preference2","偏好二数值"),("item1","道具属性一数值"),("item2","道具属性二数值"),("score","原版静态配对分数")),pairs,["preference1","preference2","item1","item2"])
        export(db,out,"runtime_array_xrefs",defs(("adrp_va","ADRP 指令地址"),("page_va","目标页地址"),("register","目的寄存器"),("target_offsets_json","附近目标偏移候选"),("instructions_json","原版指令上下文"),("status","证据等级")),hits,["adrp_va"])
        export(db,out,"style_label_tables",defs(("table_va","原版标签指针表地址"),("entries","标签数量"),("labels_json","原版标签顺序"),("runtime_binding_verified","运行时数组绑定是否证明")),style,["table_va","entries"])
        export(db,out,"runtime_array_storage",defs(("va","原版地址"),("width","读取宽度"),("raw_hex","文件映射原始字节"),("status","文件映射状态")),storage,["va"])
        sys=defs(("table_name","表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    report=dict(schema="acnh-preference-score-evidence-v1",elf_sha256=hashlib.sha256(elf).hexdigest(),nso_sha256=hashlib.sha256(nso).hexdigest(),pair_cases=len(pairs),score_values=sorted({r["score"] for r in pairs}),native_weight_table_va=hex(float_va),native_weight_values=weights,array_storage=storage,array_xref_candidates=len(hits),style_label_tables=style,runtime_binding_verified=False,notes_zh="配对分数与普通外观组合公式来自历史 C；未恢复全部过滤、随机分支、运行时数组内容及六值域实名。ADRP 附近偏移仅候选。")
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
