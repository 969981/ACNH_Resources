#!/usr/bin/env python3
"""Bounded direct/relocation-backed accesses to native style-array globals."""
import argparse,bisect,hashlib,json,re,sqlite3,struct,subprocess
from pathlib import Path
from collections import Counter
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_AC_READ,CS_AC_WRITE
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from acnh303_round11_elf_xref import parse_elf,get_bytes_va
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256

TARGETS={0x05326c78:"style_count",0x05326c80:"style_array_pointer",0x04bc0428:"item_record_root_pointer",0x04a26c10:"style_label_table"}
def reg(i,r):
    n=i.reg_name(r)
    return int(n[1:]) if n.startswith(("x","w")) and n[1:].isdigit() else None
def stop(i):
    return i.mnemonic in ("b","bl","br","blr","ret","cbz","cbnz","tbz","tbnz","brk") or i.mnemonic.startswith(("b.","bra","blra"))
def trace(cs,code,off,pc,rel_alias):
    instructions=list(cs.disasm(code[off:off+128],pc))
    if not instructions:return []
    first=instructions[0]
    if first.mnemonic!="adrp":return []
    r=reg(first,first.operands[0].reg)
    if r is None:return []
    addr={r:first.operands[1].imm};hits=[]
    context=[]
    for i in instructions:
        context.append(dict(va=hex(i.address),bytes=bytes(i.bytes).hex(),instruction=i.mnemonic+" "+i.op_str))
    for i in instructions[1:]:
        if stop(i):break
        new={};ops=i.operands
        if i.mnemonic in ("add","sub") and len(ops)==3 and ops[0].type==ARM64_OP_REG and ops[1].type==ARM64_OP_REG and ops[2].type==ARM64_OP_IMM:
            d=reg(i,ops[0].reg);s=reg(i,ops[1].reg)
            if d is not None and s in addr and i.reg_name(ops[0].reg).startswith("x"):
                val=ops[2].imm<<ops[2].shift.value
                new[d]=addr[s]+(val if i.mnemonic=="add" else -val)
        if i.mnemonic=="mov" and len(ops)==2 and all(o.type==ARM64_OP_REG for o in ops):
            d=reg(i,ops[0].reg);s=reg(i,ops[1].reg)
            if d is not None and s in addr and i.reg_name(ops[0].reg).startswith("x"):new[d]=addr[s]
        for op in ops:
            if op.type!=ARM64_OP_MEM or op.mem.index or i.writeback:continue
            base=reg(i,op.mem.base)
            if base not in addr:continue
            va=addr[base]+op.mem.disp
            if i.mnemonic.startswith(("ldr","ldur","ldp")):
                access="read"
            elif i.mnemonic.startswith(("str","stur","stp")):
                access="write"
            else:access="other"
            # Paired loads/stores touch two consecutive addresses.
            addresses=[va]
            if i.mnemonic.startswith(("ldp","stp")) and ops[0].type==ARM64_OP_REG:
                rn=i.reg_name(ops[0].reg)
                width=8 if rn.startswith("x") else 4 if rn.startswith("w") else 0
                if width:addresses.append(va+width)
            for a in addresses:
                if a in TARGETS:
                    hits.append(dict(adrp_va=hex(pc),access_va=hex(i.address),target_va=hex(a),target_name=TARGETS[a],access=access,instruction=i.mnemonic+" "+i.op_str,instruction_bytes=bytes(i.bytes).hex(),context_json=compact(context),evidence="bounded_register_address_flow"))
            if access=="read" and i.mnemonic=="ldr" and va in rel_alias and ops[0].type==ARM64_OP_REG and i.reg_name(ops[0].reg).startswith("x"):
                d=reg(i,ops[0].reg)
                if d is not None:new[d]=rel_alias[va]
        try:_,writes=i.regs_access()
        except Exception:break
        for w in writes:addr.pop(reg(i,w),None)
        addr.update(new)
    return hits

def build(root,out):
    root,out=root.resolve(),out.resolve()
    elf,nso,mapped,_,raw,_,rel=decode(root)
    start,code=mapped[0];es=parse_elf(elf);base=min(s["vaddr"] for s in es)&~4095;ex=[s for s in es if s["flags"]&1]
    for i in range(0,len(code),4096):
        b=code[i:i+4096]
        assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    aliases={p+BASE:r["addend"]+BASE for p,r in rel.items() if r.get("symbol")==0 and r.get("type") in ("RELR",1027) and isinstance(r.get("addend"),int) and (r["addend"]+BASE in TARGETS or (r["addend"]+BASE)&~4095 in {x&~4095 for x in TARGETS})}
    pages={x&~4095 for x in (*TARGETS,*aliases)}
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    hits={}
    for i,(word,) in enumerate(struct.iter_unpack("<I",code)):
        if word&0x9f000000!=0x90000000:continue
        pc=BASE+start+i*4;imm=((word>>5)&0x7ffff)<<2|((word>>29)&3)
        if imm&(1<<20):imm-=1<<21
        pg=(pc&~4095)+(imm<<12)
        if pg not in pages:continue
        for r in trace(cs,code,i*4,pc,aliases):hits[(r["access_va"],r["target_va"],r["access"])]=r
    paths=subprocess.check_output(["git","-C",str(root),"ls-tree","-r","--name-only","HEAD","derived/3.0.3/ghidra12.2/c/"],text=True).splitlines()
    byaddr={int(Path(p).stem,16):p for p in paths if re.fullmatch(r"[0-9a-fA-F]{8}\.c",Path(p).name)}
    starts=sorted(byaddr);focus=[];cache={}
    for r in hits.values():
        a=int(r["access_va"],16);pos=bisect.bisect_right(starts,a)-1
        if pos<0:continue
        entry=starts[pos];path=byaddr[entry]
        if path not in cache:cache[path]=subprocess.check_output(["git","-C",str(root),"show","HEAD:"+path])
        b=cache[path];lines=b.decode("utf-8",errors="replace").splitlines();needle="DAT_"+r["target_va"][2:].zfill(8)
        matches=[dict(line=i+1,context="\n".join(lines[max(0,i-2):i+3])) for i,s in enumerate(lines) if needle.lower() in s.lower()]
        focus.append(dict(access_va=r["access_va"],target_va=r["target_va"],access=r["access"],nearest_entry_va=hex(entry),source_path=path,decompile_sha256=hashlib.sha256(b).hexdigest(),literal_lines=len(matches),literal_context_json=compact(matches),ownership_status="nearest_start_candidate"))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    with sqlite3.connect(out/"style_array_evidence.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        export(db,out,"global_accesses",defs(("adrp_va","地址形成指令"),("access_va","访问指令地址"),("target_va","原版目标地址"),("target_name","研究用途名称"),("access","读取或写入"),("instruction","原版反汇编"),("instruction_bytes","原版指令字节"),("context_json","附近指令上下文"),("evidence","证据等级")),hits.values(),["access_va","target_va","access"])
        export(db,out,"function_candidates",defs(("access_va","访问地址"),("target_va","目标地址"),("access","读写类型"),("nearest_entry_va","最近函数入口候选"),("source_path","原版反编译路径"),("decompile_sha256","文件 SHA-256"),("literal_lines","目标常量匹配行数"),("literal_context_json","常量上下文"),("ownership_status","函数归属证据")),focus,["access_va","target_va","access"])
        system=defs(("table_name","表名"),("ordinal","列顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(system)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    counts=Counter((r["target_name"]+"_"+r["access"]) for r in hits.values())
    report=dict(schema="acnh-style-array-writer-evidence-v1",elf_sha256=hashlib.sha256(elf).hexdigest(),counts=dict(counts),relocation_aliases=len(aliases),runtime_binding_verified=False,artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("STYLE_ARRAY_REPORT",compact(report))
    print("STYLE_ARRAY_ACCESS",compact([{k:v for k,v in r.items() if k!="context_json"} for r in hits.values()]))
    print("STYLE_ARRAY_WRITERS",compact([r for r in focus if r["access"]=="write"]))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
