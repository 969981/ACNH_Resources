#!/usr/bin/env python3
"""Native score weights, seasonal matrix, tag-group evidence and exact BL callers."""
import argparse,hashlib,json,re,sqlite3,struct,zlib
from collections import Counter,defaultdict
from pathlib import Path
from acnh303_r100_nso_decode import decode
from acnh303_itemparam_field_recovery import BASE
from resource_upgrade_item_metadata import load
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
from acnh303_preference_score import pair_score,appearance

TARGETS={0x007b0ea4:"tag_rank",0x007b1100:"tag_group",0x021df720:"preference_scorer",0x021e0120:"season_rank"}
C_EVIDENCE={"0e/007b0ea4.c":["uVar2 < 0x33","puVar3 + 7","puVar3 + 0xe","puVar3 + 0x15"],"11/007b1100.c":["DAT_04ca7a18","DAT_04ca7a20","uVar3 < 4"],"f7/021df720.c":["local_bc < 3","DAT_04179cb8","param_2[0x10] != 9","param_2[0x11] != 9","iVar5 == 1","uVar4 != 0x33","fVar16 <= fVar19","fVar16 + fVar16"],"01/021e0120.c":["DAT_053271b0","DAT_053271b8","DAT_04179cc4","DAT_04179cd8","DAT_04179cec","DAT_04130b8c"]}
def crc(s):return zlib.crc32(s.encode("utf-8"))&0xffffffff
def build(root,out):
    root,out=root.resolve(),out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):raise ValueError("overlap")
    elf,nso,mapped,_,raw,_,rel=decode(root)
    floats=struct.unpack("<3f",raw(0x04179cb8-BASE,12))
    assert floats==(6.,3.,2.)
    weights=[dict(rank_index=i,rank_label=n,score=floats[i] if i<3 else 0.,evidence="native_float_table" if i<3 else "scorer_rank_lt_3_guard") for i,n in enumerate(("S","A","B","C","unmatched"))]
    season=[]
    for i,va in enumerate((0x04179cc4,0x04179cd8,0x04179cec,0x04130b8c)):
        a=struct.unpack("<5I",raw(va-BASE,20))
        assert all(x<=4 for x in a)
        for j,v in enumerate(a):
            season.append(dict(season_parameter=i,converted_item_season=j,rank_index=v,score=weights[v]["score"],source_va=hex(va+j*4),raw_hex=raw(va+j*4-BASE,4).hex()))
    ev=[]
    for p,anchors in C_EVIDENCE.items():
        f=root/"derived/3.0.3/ghidra12.2/c"/p;b=f.read_bytes()
        assert all(x.encode() in b for x in anchors),p
        ev.append(dict(path=f.relative_to(root).as_posix(),sha256=hashlib.sha256(b).hexdigest(),anchors_json=compact(anchors)))
    _,tags,tb=load(rom,rom,"AITag");groups=defaultdict(list)
    for r in tags:groups[int(r["hash_A8EACF70"])].append(r["hash_87BF00E8"])
    assert sorted(map(len,groups.values()))==[1,2,4,44]
    # Search native string candidates, restricted to exact CRC and short ASCII identifiers.
    candidates=defaultdict(set)
    for seg,b in mapped[1:]:
        for m in re.finditer(rb"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]{0,63}\x00",b):
            s=m.group()[:-1].decode("ascii");k=crc(s)
            if k in groups:candidates[k].add((s,hex(BASE+seg+m.start())))
    group_rows=[]
    for k,labels in sorted(groups.items()):
        names=sorted({s for s,a in candidates[k]})
        group_rows.append(dict(group_crc32=f"{k:08X}",tag_count=len(labels),tag_labels_json=compact(labels),name_candidates_json=compact(names),native_string_hits_json=compact(sorted(candidates[k])),runtime_group_index=None,status="native_string_crc_candidate"))
    start,code=mapped[0];calls=[]
    for i,(w,) in enumerate(struct.iter_unpack("<I",memoryview(code)[:len(code)//4*4])):
        if w&0xfc000000!=0x94000000:continue
        disp=w&0x3ffffff
        if disp&(1<<25):disp-=1<<26
        pc=BASE+start+4*i;target=pc+disp*4
        if target in TARGETS:calls.append(dict(call_va=hex(pc),target_va=hex(target),target_name=TARGETS[target],instruction_hex=struct.pack("<I",w).hex(),evidence="exact_bl_target"))
    # A complete ordinary-branch appearance kernel, not an actual outfit/gift predictor.
    cases=[]
    for c in (0.,2.,2.5,3.,3.5,4.,5.,5.5,6.):
        for s in (0.,3.,4.,6.):
            for t in (0.,2.,3.,6.):
                for g in (0.,3.,4.,6.):
                    v=appearance(c,s,t,g)
                    cases.append(dict(color_score=c,style_score=s,tag_score=t,gender_score=g,appearance_score=v))
    assert len(cases)==576 and all(0<=r["appearance_score"]<=8 for r in cases)
    out.mkdir(parents=True,exist_ok=False)
    def defs(*p):return [field(k,z) for k,z in p]
    with sqlite3.connect(out/"preference_weights.sqlite3") as db:
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("rank_weights",defs(("rank_index","原版等级编号"),("rank_label","等级标签"),("score","评分函数静态权重"),("evidence","原版证据")),weights,["rank_index"]),
        ("season_rank_matrix",defs(("season_parameter","评分函数季节参数"),("converted_item_season","道具转换后季节编码"),("rank_index","原版季节等级"),("score","原版等级权重"),("source_va","原版常量地址"),("raw_hex","原版字节")),season,["season_parameter","converted_item_season"]),
        ("tag_group_candidates",defs(("group_crc32","原版分组 CRC32"),("tag_count","标签数量"),("tag_labels_json","原版标签列表"),("name_candidates_json","名称候选"),("native_string_hits_json","原版字符串地址证据"),("runtime_group_index","运行时分组编号（未恢复）"),("status","关联状态")),group_rows,["group_crc32"]),
        ("native_direct_calls",defs(("call_va","原版调用指令地址"),("target_va","原版目标地址"),("target_name","研究用途"),("instruction_hex","原版指令字节"),("evidence","证据状态")),calls,["call_va"]),
        ("appearance_kernel",defs(("color_score","颜色子评分"),("style_score","风格子评分"),("tag_score","标签子评分"),("gender_score","服装性别子评分"),("appearance_score","普通分支综合评分")),cases,["color_score","style_score","tag_score","gender_score"]),
        ("native_c_evidence",defs(("path","反编译路径"),("sha256","来源 SHA-256"),("anchors_json","原版逻辑锚点")),ev,["path"])]
        for n,d,r,k in specs:export(db,out,n,d,r,k)
        sys=defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义"))
        db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",(("column_dictionary",i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(sys)))
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-preference-weights-v1",weights=weights,season_matrix=season,tag_groups=group_rows,direct_call_counts=dict(Counter(r["target_name"] for r in calls)),appearance_cases=len(cases),source_sha256={"ELF":hashlib.sha256(elf).hexdigest(),"NSO":hashlib.sha256(nso).hexdigest(),"AITag":hashlib.sha256(tb).hexdigest()},runtime_verified=False,notes_zh="007B1100 是运行时分组 getter，不是 rank。021DF720 只在 group==1 且参考道具命中时纳入标签权重，None索引9跳过直接偏好。分组编号与实例颜色、季节转换仍未证，不输出实际喜爱或好感。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");print(compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.out)
