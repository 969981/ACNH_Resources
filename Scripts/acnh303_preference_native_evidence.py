#!/usr/bin/env python3
"""Authenticated NSO/ELF leads for unknown fields, NPC colors, and remake counts."""
import argparse,hashlib,json,re,sqlite3,zlib,bisect,subprocess
from collections import defaultdict,Counter
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG
from acnh303_itemparam_field_recovery import candidates,BASE
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from acnh303_item_resource_v12 import table,field as native_field,text
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256

def build(root,out):
    root,out=root.resolve(),out.resolve()
    if out==root or root.is_relative_to(out):raise ValueError("output overlaps repository")
    cfgs=[json.loads((root/"metadata"/p).read_text("utf-8")) for p in ("item-field-dictionary.json","villager-field-dictionary.json")]
    fs=[f for conf in cfgs for f in conf["fields"] if f["source_table"] in ("ItemParam","NmlNpcParam") and not f.get("original_name")]
    keys={int(f["crc32"],16) for f in fs}|{0x34EB5DC3,0x265EF22D,0xB0304B0D,0x0CB402A3,0xCB5EB33F,0xFD9AF1E1}
    elf,nso,mapped,segments,raw,tags,rel=decode(root)
    es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~0xfff
    start,code=mapped[0];ex=[s for s in es if s["flags"]&1]
    for i in range(0,len(code),4096):
        b=code[i:i+4096]
        if get_bytes_va(elf,ex,base+start+i,len(b))!=b:raise ValueError("NSO/ELF text mismatch")
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    hits=[];counts=Counter()
    for h,reg,a,b in candidates(code,keys):
        lo=max(0,a-16);hi=min(len(code),b+112)
        ins=list(cs.disasm(code[lo:hi],BASE+start+lo))
        regnames={f"w{reg}",f"x{reg}"};clobber=False;cmp=[];calls=[];context=[];alive=True
        for i in ins:
            pc=i.address-BASE-start
            context.append(dict(va=hex(i.address),bytes=bytes(i.bytes).hex(),instruction=i.mnemonic+" "+i.op_str))
            try:writes={i.reg_name(r) for r in i.regs_access()[1]}
            except Exception:writes=regnames
            if a<pc<b and regnames&writes:clobber=True
            if pc>b:
                if alive and i.mnemonic=="cmp" and any(o.type==ARM64_OP_REG and i.reg_name(o.reg) in regnames for o in i.operands):cmp.append(hex(i.address))
                if i.mnemonic in ("bl","blr"):calls.append(hex(i.address));alive=False
                if regnames&writes or i.mnemonic in ("b","br","ret"):alive=False
        hits.append(dict(field_crc32=f"{h:08X}",movz_va=hex(BASE+start+a),movk_va=hex(BASE+start+b),register=reg,intervening_write=int(clobber),nearby_cmp_json=compact(cmp),nearby_call_json=compact(calls),instruction_context_json=compact(context),status="materialization_candidate_not_consumer_proof"))
        counts[f"{h:08X}"]+=1
    # Recover candidate original field names from exact NUL-terminated ASCII identifiers.
    names=[];seen=set()
    types=("u8","s8","u16","s16","u32","s32","f32","string8","string16","string32","string64","hshCstringRef")
    unknown={int(f["crc32"],16) for f in fs}
    for seg,data in mapped[1:]:
        for m in re.finditer(rb"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]{0,95}\x00",data):
            s=m.group()[:-1].decode("ascii")
            for typ in types:
                hashed=s+("." if typ=="hshCstringRef" else " ")+typ
                h=zlib.crc32(hashed.encode("ascii"))&0xffffffff
                if h not in unknown:continue
                key=(h,hashed)
                if key in seen:continue
                seen.add(key);names.append(dict(field_crc32=f"{h:08X}",name_candidate=s,declared_type_candidate=typ,hashed_string=hashed,string_va=hex(seg+m.start()+BASE),status="native_string_crc_candidate_not_binding"))
    # Relocation-backed color label tables. Compare row order AND UniqueID order, separately.
    _,cols,rows,_=table(root,"ItemColor")
    colors=[dict(id=int.from_bytes(native_field(b,cols,"54706054"),"little"),english=text(native_field(b,cols,"87BF00E8")),japanese=text(native_field(b,cols,"977ADFCE"))) for b in rows]
    color_tables=[]
    for language in ("english","japanese"):
        wanted={r[language] for r in colors};locations={}
        for label in wanted:
            needle=label.encode("utf-8")+b"\0"
            for seg,data in mapped[1:]:
                off=-1
                while True:
                    off=data.find(needle,off+1)
                    if off<0:break
                    if off==0 or data[off-1]==0:locations[seg+off]=label
        slots={slot:locations[r["addend"]] for slot,r in rel.items() if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and r.get("addend") in locations}
        for slot in sorted(slots):
            labels=[slots.get(slot+i*8) for i in range(len(colors))]
            if set(labels)!=wanted:continue
            color_tables.append(dict(language=language,table_va=hex(slot+BASE),labels_json=compact(labels),matches_bcsv_row_order=int(labels==[r[language] for r in colors]),matches_bcsv_id_order=int(labels==[r[language] for r in sorted(colors,key=lambda x:x["id"])]),npc_consumer_binding_verified=0))
    # Resolve nearest preceding Ghidra function export from the Git tree. Verify
    # exact signed/unsigned hash tokens in that C export independently of the hit.
    # Nearest-start ownership remains a candidate, not a proven function extent.
    paths=subprocess.check_output(["git","-C",str(root),"ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c/"],text=True).splitlines()
    byaddr={int(Path(p).stem,16):p for p in paths if re.fullmatch(r"[0-9a-fA-F]{8}\.c",Path(p).name)}
    starts=sorted(byaddr)
    focus=[];ccache={}
    for hit in hits:
        if hit["field_crc32"] not in {"5EF86F1F","195815CF","34EB5DC3","265EF22D","FD9AF1E1"}:continue
        addr=int(hit["movk_va"],16);pos=bisect.bisect_right(starts,addr)-1
        if pos<0:continue
        entry=starts[pos];path=byaddr[entry]
        if path not in ccache:
            result=subprocess.run(["git","-C",str(root),"show","HEAD:"+path],capture_output=True,check=True)
            ccache[path]=result.stdout
        b=ccache[path];lines=b.decode("utf-8",errors="replace").splitlines()
        val=int(hit["field_crc32"],16)
        tokens={f"0x{val:x}"}
        if val>=2**31:tokens.add(f"-0x{2**32-val:x}")
        matched=[]
        for j,line in enumerate(lines):
            if any(re.search(r"(?<![0-9a-fA-F])"+re.escape(t)+r"(?![0-9a-fA-F])",line,re.I) for t in tokens):
                matched.append(dict(line=j+1,context="\n".join(lines[max(0,j-3):j+5])))
        focus.append(dict(field_crc32=hit["field_crc32"],movk_va=hit["movk_va"],nearest_entry_va=hex(entry),next_entry_va=hex(starts[pos+1]) if pos+1<len(starts) else None,source_path=path,decompile_sha256=hashlib.sha256(b).hexdigest(),exact_literal_lines=len(matched),literal_context_json=compact(matched),ownership_status="nearest_start_candidate"))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*pairs):return [field(k,z) for k,z in pairs]
    with sqlite3.connect(out/"native_field_evidence.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        export(db,out,"field_hash_materializations",defs(("field_crc32","原版字段 CRC32"),("movz_va","MOVZ 地址"),("movk_va","MOVK 地址"),("register","寄存器编号"),("intervening_write","中间寄存器写入标记"),("nearby_cmp_json","未发现写入前的附近比较指令"),("nearby_call_json","附近调用地址"),("instruction_context_json","原版指令字节与反汇编"),("status","证据状态")),hits,["field_crc32","movz_va","movk_va"])
        export(db,out,"native_name_candidates",defs(("field_crc32","原版字段 CRC32"),("name_candidate","原版字符串名称候选"),("declared_type_candidate","声明类型候选"),("hashed_string","CRC 输入"),("string_va","原版字符串地址"),("status","候选证据")),names,["field_crc32","hashed_string"])
        export(db,out,"native_color_tables",defs(("language","原版标签语言"),("table_va","重定位指针表地址"),("labels_json","原版标签顺序"),("matches_bcsv_row_order","是否匹配 BCSV 行序"),("matches_bcsv_id_order","是否匹配 UniqueID 顺序"),("npc_consumer_binding_verified","NPC 消费者绑定是否证明")),color_tables,["language","table_va"])
        export(db,out,"focused_consumer_candidates",defs(("field_crc32","字段 CRC32"),("movk_va","常量形成指令地址"),("nearest_entry_va","最近前置函数入口候选"),("next_entry_va","下一已导出入口"),("source_path","历史反编译文件"),("decompile_sha256","反编译文件 SHA-256"),("exact_literal_lines","精确常量匹配行数"),("literal_context_json","反编译常量上下文"),("ownership_status","函数归属证据状态")),focus,["field_crc32","movk_va"])
        system=defs(("table_name","数据表名称"),("ordinal","字段顺序"),("column_name","字段名称"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(system)))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("integrity")
    report=dict(schema="acnh-native-preference-field-evidence-v1",elf_sha256=hashlib.sha256(elf).hexdigest(),nso_sha256=hashlib.sha256(nso).hexdigest(),field_hit_counts={f"{k:08X}":counts[f"{k:08X}"] for k in sorted(keys)},name_candidates=names,color_tables=color_tables,npc_consumer_binding_verified=False,limits="Bounded MOVZ/MOVK candidates and nearby comparisons/calls, not complete control flow; relocated label order is not proof of NPC indexing.",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(compact({k:v for k,v in report.items() if k!="artifacts"}))
    print("FOCUS_CONSUMERS",compact([{k:v for k,v in x.items() if k!="literal_context_json"} for x in focus]))
    print("FOCUS_SIX_VALUE_CONTEXT",compact([x for x in focus if x["field_crc32"] in ("5EF86F1F","195815CF")]))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
if __name__=="__main__":main()
