#!/usr/bin/env python3
"""Rebuild original AITag category conversion and audit season/gender cache leads."""
import argparse,hashlib,json,re,sqlite3,struct,zlib
from pathlib import Path
from collections import Counter,defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE,candidates
from acnh303_round11_elf_xref import adrp_target,add_imm,ldr_uimm
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
GROUPS=("Season","MinorSeries","Purpose","None")
ZH=("季节","地域风格","用途","无")
FIELDS={"0E6CA0D4":"Seasonality","F80E9FEE":"ItemGender","8392798C":"NpcGender","05639AB0":"ItemHHASeason"}
TARGETS={0x04ca7a18:"tag_group",0x053271b0:"season",0x05326d28:"gender"}
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    path=croot/"aa/01acaac0.c";b=path.read_bytes();s=b.decode()
    regs={}
    for dst,src,v in re.findall(r"(uVar\d+) = crc32b\((0xffffffff|uVar\d+),0x([0-9a-f]+),0x4c11db7\);",s.split("do {",1)[0]):
        regs[dst]=(b"" if src=="0xffffffff" else regs[src])+bytes([int(v,16)])
    assert tuple(regs[x].decode() for x in ("uVar9","uVar10","uVar8","uVar12"))==GROUPS
    for needle in ("0xa8eacf70","_DAT_05325c84 = (ulong)~uVar9","DAT_05325c8c = CONCAT44(1,~uVar10)","DAT_05325c94 = CONCAT44(2,~uVar8)","DAT_05325c9c = CONCAT44(3,~uVar12)","PTR_DAT_04bb43b8 + 8","uVar25 < DAT_04ca7a18"):
        assert needle in s,needle
    elf,nso,mapped,_,raw,_,rel=decode(root)
    def ptr(va):
        r=rel.get(va-BASE,{})
        return r["addend"]+BASE if r.get("type") in ("RELR",1027) and r.get("symbol")==0 else None
    assert ptr(0x04bb43b8)==0x04ca7a18
    # Getter has two independent fallback caches. Preserve both addresses.
    primary_gender_descriptor=ptr(0x04bc0198)
    assert primary_gender_descriptor is not None
    targets=dict(TARGETS)
    targets[primary_gender_descriptor]="gender_primary"
    print("GENDER_PRIMARY_DESCRIPTOR",hex(primary_gender_descriptor), "fallback",hex(0x05326d28))
    _,tags,tb=load(rom,rom,"AITag");im,items,ib=load(rom,rom,"ItemParam")
    sm,season,sb=load(rom,rom,"ItemSeasonalityParam")
    assert len(tags)==51 and len(items)==11178 and len(season)==5
    group_crc={crc(n):i for i,n in enumerate(GROUPS)}
    assert crc("AITagCategory.hshCstringRef")==0xa8eacf70
    group_rows=[];tag_rows=[]
    for r in tags:
        k=int(r["hash_A8EACF70"]);i=group_crc[k]
        tag_rows.append(dict(tag_row=int(r["_row_index"]),tag_id=int(r["hash_54706054"]),tag_label=r["hash_87BF00E8"],group_crc32=f"{k:08X}",group_index=i,group_label=GROUPS[i],group_zh=ZH[i],reference_tag_eligible=int(i==1),source_row_sha256=r["_row_sha256"]))
    counts=Counter(r["group_index"] for r in tag_rows)
    assert [counts[i] for i in range(4)]==[4,2,44,1]
    for i,n in enumerate(GROUPS):
        group_rows.append(dict(group_index=i,label=n,description_zh=ZH[i],crc32=f"{crc(n):08X}",tag_count=counts[i],initializer_va="0x01ACAAC0",runtime_verified=0))
    # Four known ItemParam fields remain distinct: no assumption about which
    # one initializes either cache until writer flow has been established.
    values={h:Counter(int(r["hash_"+h]) for r in items) for h in FIELDS}
    wanted=set().union(*(set(c) for c in values.values()))
    names=defaultdict(set)
    for seg,d in mapped[1:]:
        for m in re.finditer(rb"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]{0,63}\x00",d):
            n=m.group()[:-1].decode("ascii");k=crc(n)
            if k in wanted:names[k].add((n,hex(BASE+seg+m.start())))
    domain=[]
    for h,n in FIELDS.items():
        for k,count in sorted(values[h].items()):
            hits=sorted(names[k]);labels=sorted({a for a,_ in hits})
            domain.append(dict(field_crc32=h,field_name=n,raw_crc32=f"{k:08X}",count=count,original_string_candidates_json=compact(labels),native_string_hits_json=compact(hits),cache_binding_verified=0))
    item_rows=[dict(item_id=int(r["hash_54706054"]),source_index=int(r["_row_index"]),seasonality_crc32=f'{int(r["hash_0E6CA0D4"]):08X}',item_gender_crc32=f'{int(r["hash_F80E9FEE"]):08X}',npc_gender_crc32=f'{int(r["hash_8392798C"]):08X}',hha_season_crc32=f'{int(r["hash_05639AB0"]):08X}',season_cache_index=None,gender_cache_index=None,source_row_sha256=r["_row_sha256"]) for r in items]
    calendar=[dict(source_index=int(r["_row_index"]),unique_id=int(r["hash_54706054"]),raw_values_json=compact(r),source_row_sha256=r["_row_sha256"]) for r in season]
    # All exact relocation aliases to the three descriptor roots, then
    # bounded ADRP+ADD/LDR access to those slots in native initialization range.
    slots={a+BASE:(r["addend"]+BASE,targets[r["addend"]+BASE]) for a,r in rel.items() if r.get("type") in ("RELR",1027) and r.get("symbol")==0 and isinstance(r.get("addend"),int) and r["addend"]+BASE in targets}
    # A cache may be addressed directly, with no relocation alias.
    for target,name in targets.items():
        slots.setdefault(target,(target,name+"_direct"))
        slots.setdefault(target+8,(target,name+"_pointer_direct"))
    aliases=[dict(slot_va=hex(a),descriptor_va=hex(t),cache=n) for a,(t,n) in sorted(slots.items())]
    start,code=mapped[0];end=start+len(code);pages={a&~4095 for a in slots};pages|={a-4096 for a in pages}
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);refs={}
    for a in range(max(start,0x01a50000-BASE),min(end,0x01ad0000-BASE),4):
        w=struct.unpack_from("<I",code,a-start)[0];pg=adrp_target(w,a)
        if pg is None or pg+BASE not in pages:continue
        for q in range(a+4,min(a+64,end),4):
            v=struct.unpack_from("<I",code,q-start)[0];op=add_imm(v) or ldr_uimm(v)
            if not op or op["rn"]!=w&31:continue
            slot=pg+op["imm"]+BASE
            if slot not in slots:continue
            t,n=slots[slot]
            lo=max(start,q-16);hi=min(end,q+80)
            ins=[dict(va=hex(i.address+BASE),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str) for i in cs.disasm(code[lo-start:hi-start],lo)]
            refs[(q,slot)]=dict(access_va=hex(q+BASE),adrp_va=hex(a+BASE),slot_va=hex(slot),descriptor_va=hex(t),cache=n,context_json=compact(ins),evidence="bounded_address_pair_candidate")
    # Narrow windows around the three independent element-initializer GOT references.
    # The nearest hash materialization is not automatically the field used by the store.
    focus={0x01a6feb4:("gender_fallback",0x04bc0080),0x01a808d4:("gender_primary",0x04bc0198),0x01a81b14:("season",0x04bc01b0)}
    focus_rows=[];hash_rows=[];writer_rows=[]
    keys={int(k,16) for k in FIELDS}|{0x164a5f24,0x9ba040c2}
    for va,(name,slot) in focus.items():
        assert (va-BASE,slot) in refs,(hex(va),hex(slot))
        # Verify nearby instructions, retain all STRH candidates instead of
        # presuming the first store writes the target descriptor.
        lo=va-BASE-0x100;hi=va-BASE+0x180
        ins=list(cs.disasm(raw(lo,hi-lo),lo))
        focus_rows.append(dict(cache=name,slot_va=hex(slot),descriptor_va=hex(ptr(slot)),access_va=hex(va),instructions_json=compact([dict(va=hex(i.address+BASE),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str) for i in ins]),status="original_opcode_window"))
        for i in ins:
            if i.address+BASE>=va and i.mnemonic=="strh":
                writer_rows.append(dict(cache=name,got_access_va=hex(va),store_va=hex(i.address+BASE),instruction=i.mnemonic+" "+i.op_str,raw_hex=bytes(i.bytes).hex(),status="nearby_element_store_candidate"))
        low=va-BASE-0x1800;high=va-BASE+0x100
        for key,reg,a,b in candidates(raw(low,high-low),keys):
            hash_rows.append(dict(cache=name,field_crc32=f"{key:08X}",field_name=FIELDS.get(f"{key:08X}","style_candidate"),movz_va=hex(low+a+BASE),movk_va=hex(low+b+BASE),distance_to_got=va-(low+b+BASE),register=reg,status="nearby_hash_materialization_candidate"))
    # Inspect UTF-8 NUL-terminated strings too: ASCII-only scanning misses
    # Japanese labels. Exact CRC matches remain candidates, not enum proof.
    gender_hashes=set(values["F80E9FEE"])|set(values["8392798C"])
    utf8_hits=defaultdict(set)
    for seg,data in mapped[1:]:
        for m in re.finditer(rb"(?<![\x80-\xff])[^\x00-\x1f\x7f]{1,96}\x00",data):
            try:label=m.group()[:-1].decode("utf-8")
            except UnicodeDecodeError:continue
            if not label or not label.isprintable():continue
            key=crc(label)
            if key in gender_hashes:utf8_hits[key].add((label,hex(BASE+seg+m.start())))
    unicode_rows=[dict(raw_crc32=f"{k:08X}",label=label,string_va=va,status="exact_crc_string_candidate") for k,entries in sorted(utf8_hits.items()) for label,va in sorted(entries)]
    # Pin the three independently observed element stores, and capture the
    # full field-hash -> cache-write interval rather than merely nearby hashes.
    chains=[]
    chain_specs=[
        ("gender_fallback","F80E9FEE",0x01a6fd14,0x01a6fed4,0x04bc0080),
        ("gender_primary","8392798C",0x01a80734,0x01a808f4,0x04bc0198),
        ("season","0E6CA0D4",0x01a81974,0x01a81b34,0x04bc01b0)]
    for cache,key,start_va,store_va,slot in chain_specs:
        assert any(x["cache"]==cache and x["field_crc32"]==key and int(x["movz_va"],16)==start_va for x in hash_rows)
        assert raw(store_va-BASE,4).hex()=="48d92978"
        assert any(x["cache"]==cache and int(x["store_va"],16)==store_va for x in writer_rows)
        ins=list(cs.disasm(raw(start_va-BASE,store_va-start_va+4),start_va))
        assert ins[-1].address==store_va
        chains.append(dict(cache=cache,field_crc32=key,field_name=FIELDS[key],field_hash_va=hex(start_va),store_va=hex(store_va),descriptor_va=hex(ptr(slot)),opcode_sha256=hashlib.sha256(raw(start_va-BASE,store_va-start_va+4)).hexdigest(),instructions_json=compact([dict(va=hex(i.address),bytes=i.bytes.hex(),instruction=i.mnemonic+" "+i.op_str) for i in ins]),status="verified_opcode_interval_not_full_dataflow"))
        print("ENUM_CHAIN",cache,compact([[hex(i.address),i.mnemonic+" "+i.op_str] for i in ins]))
    # Recover literal CRC32B byte-construction candidates. Track only known
    # constants and explicit CRC seed through a straight-line instruction
    # interval; invalidate on writes/calls/branches to avoid stale registers.
    cs.detail=True
    crc_rows={}
    wanted_crc={k for f in ("F80E9FEE","8392798C","0E6CA0D4") for k in values[f] if k}
    for cache,key,start_va,store_va,slot in chain_specs:
        ints={};seqs={}
        ins=cs.disasm(raw(start_va-BASE-0x2400,0x2400),start_va-0x2400)
        for i in ins:
            mn=i.mnemonic
            if mn in ("b","bl","br","blr","ret","cbz","cbnz","tbz","tbnz") or mn.startswith("b."):
                ints.clear();seqs.clear();continue
            op=i.operands
            nxt={};seqnext={}
            if mn=="mov" and len(op)==2 and op[0].type==1:
                d=i.reg_name(op[0].reg)
                if op[1].type==2:nxt[d]=op[1].imm&0xffffffff
                elif op[1].type==1:
                    src=i.reg_name(op[1].reg)
                    if src in ints:nxt[d]=ints[src]
                    if src in seqs:seqnext[d]=seqs[src]
            if mn=="crc32b" and len(op)==3 and all(o.type==1 for o in op):
                d,a,b=(i.reg_name(o.reg) for o in op)
                if b in ints and (a in seqs or ints.get(a)==0xffffffff):
                    seq=(seqs.get(a,b"")+bytes([ints[b]&255]))
                    if len(seq)<=64:
                        seqnext[d]=seq
                        digest=zlib.crc32(seq)&0xffffffff
                        if digest in wanted_crc:
                            try:label=seq.decode("utf-8")
                            except UnicodeDecodeError:label=None
                            if label is not None and label.isprintable():
                                row=dict(cache=cache,raw_crc32=f"{digest:08X}",label=label,crc_instruction_va=hex(i.address),source_bytes_hex=seq.hex(),status="native_crc_byte_chain_candidate")
                                crc_rows[(cache,digest,i.address)]=row
            try:_,writes=i.regs_access()
            except Exception:ints.clear();seqs.clear();continue
            for r in writes:
                n=i.reg_name(r);ints.pop(n,None);seqs.pop(n,None)
                if n.startswith("x"):ints.pop("w"+n[1:],None);seqs.pop("w"+n[1:],None)
                if n.startswith("w"):ints.pop("x"+n[1:],None);seqs.pop("x"+n[1:],None)
            ints.update(nxt);seqs.update(seqnext)
    print("ENUM_CRC_CHAIN_LABELS",compact(list(crc_rows.values())))
    paths={"aa/01acaac0.c":("0xa8eacf70","PTR_DAT_04bb43b8 + 8"),"11/007b1100.c":("DAT_04ca7a20","uVar3 < 4"),"01/021e0120.c":("DAT_053271b8","uVar2 < 5"),"58/01ae58b0.c":("DAT_05326d30","uVar4 < 3"),"39/01a63910.c":("PTR_DAT_04bc0198","malloc(uVar25 << 1)"),"7d/01a67df8.c":("PTR_DAT_04bc0198","free(pvVar4)")}
    ev=[]
    for p,need in paths.items():
        f=croot/p;data=f.read_bytes();assert all(x.encode() in data for x in need),p
        ev.append(dict(path=f.relative_to(root).as_posix(),sha256=hashlib.sha256(data).hexdigest(),anchors_json=compact(need)))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    with sqlite3.connect(out/"enum_conversion.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("aitag_group_enum",defs(("group_index","原版分组编号"),("label","原版英文名称"),("description_zh","中文说明"),("crc32","标签 CRC32"),("tag_count","所属标签数量"),("initializer_va","原版初始化函数"),("runtime_verified","实机验证状态")),group_rows,["group_index"]),
        ("aitag_group_links",defs(("tag_row","原版行索引"),("tag_id","原版标签 ID"),("tag_label","原版标签"),("group_crc32","分组原始 CRC32"),("group_index","原版转换编号"),("group_label","原版分组名称"),("group_zh","中文说明"),("reference_tag_eligible","是否通过参考道具分组条件（不等同完整资格）"),("source_row_sha256","原版行 SHA-256")),tag_rows,["tag_row"]),
        ("item_enum_value_domains",defs(("field_crc32","原版字段 CRC32"),("field_name","原版字段名称"),("raw_crc32","原始枚举 CRC32"),("count","道具记录数量"),("original_string_candidates_json","原版字符串候选"),("native_string_hits_json","原版字符串地址"),("cache_binding_verified","是否证明转换缓存绑定")),domain,["field_crc32","raw_crc32"]),
        ("item_season_gender_candidates",defs(("item_id","道具 ID"),("source_index","原版行索引"),("seasonality_crc32","季节属性原值"),("item_gender_crc32","道具性别原值"),("npc_gender_crc32","NPC 性别原值"),("hha_season_crc32","HHA 季节原值"),("season_cache_index","运行时季节编号（未知）"),("gender_cache_index","运行时性别编号（未知）"),("source_row_sha256","原版行 SHA-256")),item_rows,["item_id"]),
        ("season_calendar_raw",defs(("source_index","原版行索引"),("unique_id","原版季节参数 ID"),("raw_values_json","原版完整字段值"),("source_row_sha256","原版行 SHA-256")),calendar,["source_index"]),
        ("descriptor_aliases",defs(("slot_va","GOT 重定位槽"),("descriptor_va","转换描述符地址"),("cache","研究用途")),aliases,["slot_va"]),
        ("initializer_reference_candidates",defs(("access_va","地址访问候选"),("adrp_va","ADRP 地址"),("slot_va","GOT 槽"),("descriptor_va","目标描述符"),("cache","研究用途"),("context_json","附近原版指令"),("evidence","证据等级")),list(refs.values()),["access_va","slot_va"]),
        ("focused_initializer_windows",defs(("cache","缓存名称"),("slot_va","GOT 槽"),("descriptor_va","描述符地址"),("access_va","原版访问地址"),("instructions_json","原版指令窗口"),("status","证据状态")),focus_rows,["cache"]),
        ("focused_store_candidates",defs(("cache","缓存名称"),("got_access_va","GOT 访问地址"),("store_va","STRH 地址"),("instruction","原版指令"),("raw_hex","原版指令字节"),("status","候选状态")),writer_rows,["cache","store_va"]),
        ("focused_field_hash_candidates",defs(("cache","缓存名称"),("field_crc32","原版字段 CRC32"),("field_name","字段名称"),("movz_va","MOVZ 地址"),("movk_va","MOVK 地址"),("distance_to_got","距离 GOT 访问的字节数"),("register","寄存器"),("status","候选状态")),hash_rows,["cache","field_crc32","movz_va","movk_va"]),
        ("gender_native_string_candidates",defs(("raw_crc32","原版枚举 CRC32"),("label","原版字符串候选"),("string_va","原版地址"),("status","证据状态")),unicode_rows,["raw_crc32","string_va"]),
        ("verified_writer_intervals",defs(("cache","缓存名称"),("field_crc32","字段 CRC32"),("field_name","原版字段名"),("field_hash_va","字段哈希指令地址"),("store_va","写入指令地址"),("descriptor_va","原版描述符"),("opcode_sha256","原版指令区段 SHA-256"),("instructions_json","完整区段反汇编"),("status","静态证据状态")),chains,["cache"]),
        ("native_crc_chain_labels",defs(("cache","附近缓存"),("raw_crc32","枚举 CRC32"),("label","原版字节链字符串候选"),("crc_instruction_va","CRC32B 指令地址"),("source_bytes_hex","原版字节序列"),("status","证据状态")),list(crc_rows.values()),["cache","raw_crc32","crc_instruction_va"]),
        ("native_source_evidence",defs(("path","历史反编译路径"),("sha256","原版证据 SHA-256"),("anchors_json","逻辑锚点")),ev,["path"])]
        for n,d,r,k in specs:export(db,out,n,d,r,k)
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-enum-conversion-v1",groups=group_rows,tag_rows=len(tag_rows),item_rows=len(item_rows),calendar_rows=len(calendar),field_domain_counts={FIELDS[h]:len(v) for h,v in values.items()},field_domains=[{k:v for k,v in x.items() if k!="native_string_hits_json"} for x in domain],aliases=aliases,primary_gender_descriptor=hex(primary_gender_descriptor),reference_counts=dict(Counter(r["cache"] for r in refs.values())),source_sha256={"ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest(),"AITag":hashlib.sha256(tb).hexdigest(),"ItemParam":hashlib.sha256(ib).hexdigest(),"ItemSeasonalityParam":hashlib.sha256(sb).hexdigest()},runtime_verified=False,notes_zh="AITag 分组由原版 CRC 字节链及写入静态复验。AITagCategory 字段名为 CRC 候选。季节/性别原始枚举与候选字符串单独保留，缓存写入语义未确认。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("ENUM_CONVERSION",compact(report))
    print("FOCUSED_INITIALIZER_HASHES",compact(hash_rows))
    print("FOCUSED_INITIALIZER_STORES",compact(writer_rows))
    print("GENDER_UTF8_LABELS",compact(unicode_rows))
    print("CACHE_REFERENCE_SITES",compact([{k:v for k,v in r.items() if k!="context_json"} for r in refs.values()]))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
