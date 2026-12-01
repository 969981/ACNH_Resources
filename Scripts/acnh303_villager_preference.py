#!/usr/bin/env python3
"""VillagerPreferenceCore V1: integrate reproducible static preference components."""
import argparse,hashlib,itertools,json,sqlite3
from pathlib import Path
from collections import Counter
from contextlib import ExitStack
from acnh303_preference_score import pair_score
from resource_upgrade_full_metadata import export,field,compact
from resource_upgrade_inventory import sha256
SPECS={
"style":("style_metadata.sqlite3","acnh-style-metadata-v1"),
"aitag":("aitag_metadata.sqlite3","acnh-aitag-metadata-v1"),
"season-gender":("season_gender_metadata.sqlite3","acnh-season-gender-v1"),
"instance-color":("instance_color_metadata.sqlite3","acnh-instance-color-v1"),
"resolver":("instance_color_resolver.sqlite3","acnh-instance-color-resolver-v1")}
def build(root,inputs,out):
    root,inputs,out=(p.resolve() for p in (root,inputs,out))
    if out.is_relative_to(inputs) or inputs.is_relative_to(out):raise ValueError("overlap")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    evidence={
      "07/021e0730.c":["0x34eb5dc3","0x265ef22d","local_d0 = CONCAT44(uVar9,uVar13)","FUN_021e2300(&local_140,&local_100"],
      "23/021e2300.c":["FUN_021df720(","param_2"],
      "f7/021df720.c":["uVar4 = param_2[0xc]","uVar8 = param_2[0xd]","FUN_01ae3210(&local_a8)","FUN_01ae3bc0(&local_a8)","(char)param_2[0xb]","param_2[9] != 1","param_2[9] != 0","param_2[0x10] != 9","param_2[0x11] != 9","iVar5 == 1"]}
    ev=[]
    for p,tokens in evidence.items():
        b=(croot/p).read_bytes();assert all(x.encode() in b for x in tokens),p
        ev.append(dict(path=p,source_sha256=hashlib.sha256(b).hexdigest(),anchors_json=compact(tokens)))
    out.mkdir(parents=True,exist_ok=False)
    def defs(*pairs):return [field(k,z) for k,z in pairs]
    reports={};provenance={}
    with ExitStack() as stack:
        con={}
        for name,(filename,schema) in SPECS.items():
            p=inputs/name/filename;m=json.loads((p.parent/"manifest.json").read_text("utf-8"))
            assert m["schema"]==schema and m["artifacts"][filename]==sha256(p)
            c=stack.enter_context(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True));c.row_factory=sqlite3.Row
            assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            con[name]=c;provenance[name]={"schema":schema,"database_sha256":sha256(p),"source_sha256":m["source_sha256"]}
        for k in ("ItemParam","NmlNpcParam","NSO","ELF"):
            values={x["source_sha256"][k] for x in provenance.values() if k in x["source_sha256"]}
            assert len(values)==1,(k,values)
        def keyed(domain,table,key):return {r[key]:dict(r) for r in con[domain].execute("SELECT * FROM "+table)}
        st=keyed("style","item_style","item_id");sg=keyed("season-gender","item_season_gender","item_id");co=keyed("resolver","item_default_color_candidates","item_id")
        base=keyed("instance-color","item_base_colors","item_id")
        assert set(st)==set(sg)==set(co)==set(base) and len(st)==11178
        items=[]
        for i in sorted(st):
            a,b,c,d=st[i],sg[i],co[i],base[i]
            assert len({v["source_row_sha256"] for v in (a,b,c,d)})==1
            items.append(dict(item_id=i,source_index=a["source_index"],style1_raw=a["style1_raw"],style2_index=a["style2_index"],style2_label=a["style2_label"],season_index=b["season_index"],season_label=b["season_label"],effective_gender_index=b["effective_gender_index"],effective_gender_label=b["effective_gender_label"],effective_gender_source=b["effective_gender_source"],base_color1_crc32=d["color1_crc32"],base_color2_crc32=d["color2_crc32"],color1=c["color1"],color2=c["color2"],color1_label_candidate=c["color1_label_candidate"],color2_label_candidate=c["color2_label_candidate"],color1_source=c["color1_source"],color2_source=c["color2_source"],parameter_word=c["parameter_word"],source_row_sha256=a["source_row_sha256"],runtime_verified=0))
        cs=keyed("instance-color","npc_colors","source_index");ns=keyed("style","npc_style","source_index");nt=keyed("aitag","npc_aitag_candidates","source_index")
        assert set(cs)==set(ns)==set(nt) and len(cs)==417
        npcs=[]
        for i in sorted(cs):
            a,b,c=cs[i],ns[i],nt[i]
            assert a["res_name"]==b["res_name"]==c["res_name"] and len({v["source_row_sha256"] for v in (a,b,c)})==1
            npcs.append(dict(source_index=i,npc_id=c["npc_id"],res_name=c["res_name"],color1_raw=a["color1_raw"],color2_raw=a["color2_raw"],color1_label_candidate=a["color1_row_label_candidate"],color2_label_candidate=a["color2_row_label_candidate"],style1_raw=b["style1_raw"],style2_raw=b["style2_raw"],tag1_raw=c["tag1_raw"],tag2_raw=c["tag2_raw"],source_row_sha256=a["source_row_sha256"],runtime_verified=0))
        pairs=[dict(preference_color1=x,preference_color2=y,item_color1=a,item_color2=b,color_score=pair_score(x,y,a,b)) for x,y,a,b in itertools.product(range(15),repeat=4)]
        assert len(pairs)==50625
        # Gender gate consumes context parameters, NOT a guessed villager sex.
        gender=[]
        for flag,ctx,g in itertools.product(range(2),range(3),range(3)):
            reject=(flag==0 and g==1) or (flag==1 and g==2)
            score=None if reject else 4. if g==0 else 6. if ctx==0 else 3. if ctx==1 else 0.
            gender.append(dict(context_flag=flag,context_gender_parameter=ctx,item_gender=g,rejected=int(reject),gender_score=score))
        assert len(gender)==18
        weights=[dict(rank_index=i,score=w) for i,w in enumerate((6.,3.,2.,0.,0.))]
        db=stack.enter_context(sqlite3.connect(out/"villager_preference.sqlite3"))
        db.execute("CREATE TABLE column_dictionary(table_name TEXT,ordinal INTEGER,column_name TEXT,description_zh TEXT NOT NULL,definition_json TEXT NOT NULL,PRIMARY KEY(table_name,column_name))")
        specs=[
        ("item_preference_profile",defs(("item_id","道具ID"),("source_index","道具原版行"),("style1_raw","第一风格原值"),("style2_index","第二风格编号"),("style2_label","第二风格原版标签"),("season_index","季节编号"),("season_label","季节原版标签"),("effective_gender_index","静态最终性别编号"),("effective_gender_label","原版性别标签"),("effective_gender_source","性别来源"),("base_color1_crc32","基础颜色一CRC"),("base_color2_crc32","基础颜色二CRC"),("color1","默认参数静态实例颜色一"),("color2","默认参数静态实例颜色二"),("color1_label_candidate","颜色名称候选"),("color2_label_candidate","颜色名称候选"),("color1_source","颜色一来源"),("color2_source","颜色二来源"),("parameter_word","实例参数字"),("source_row_sha256","原版行SHA-256"),("runtime_verified","实机验证状态")),items,["item_id"]),
        ("villager_preference_profile",defs(("source_index","村民原版行"),("npc_id","原版村民ID"),("res_name","原版资源名"),("color1_raw","原版Color1"),("color2_raw","原版Color2"),("color1_label_candidate","颜色名称行序候选"),("color2_label_candidate","颜色名称行序候选"),("style1_raw","第一风格原始值"),("style2_raw","第二风格原始值"),("tag1_raw","第一标签候选参数"),("tag2_raw","第二标签候选参数"),("source_row_sha256","原版行SHA-256"),("runtime_verified","实机验证状态")),npcs,["source_index"]),
        ("color_pair_score",defs(("preference_color1","村民颜色参数一"),("preference_color2","村民颜色参数二"),("item_color1","道具实例颜色一"),("item_color2","道具实例颜色二"),("color_score","原版有序配对子评分")),pairs,["preference_color1","preference_color2","item_color1","item_color2"]),
        ("gender_context_cases",defs(("context_flag","param_2[0xb]低字节布尔条件"),("context_gender_parameter","param_2[9]候选类别"),("item_gender","道具性别转换值"),("rejected","静态提前过滤"),("gender_score","性别子评分；过滤为NULL")),gender,["context_flag","context_gender_parameter","item_gender"]),
        ("rank_weight",defs(("rank_index","原版标签等级"),("score","原版等级权重")),weights,["rank_index"]),
        ("native_preference_evidence",defs(("path","原版反编译路径"),("source_sha256","原版证据SHA-256"),("anchors_json","原版数据流锚点")),ev,["path"])]
        for name,ds,rows,pk in specs:
            v=export(db,out,name,ds,rows,pk);reports[name]={"rows":v["rows"],"columns":v["columns"]}
        for domain,table,pk in [
            ("style","style_enum",["style_index"]),("style","npc_style_score",["source_index","style2_index"]),
            ("aitag","aitag_domain",["tag_bit"]),("aitag","item_aitag_rank",["item_id","tag_bit"]),
            ("season-gender","native_enum_labels",["domain","enum_index"]),("season-gender","season_score_matrix",["season_parameter","item_season_index"]),
            ("instance-color","color_domain",["color_row_index"])]:
            c=con[domain]
            ds=[json.loads(r[0]) for r in c.execute("SELECT definition_json FROM column_dictionary WHERE table_name=? ORDER BY ordinal",(table,))]
            rows=(dict(r) for r in c.execute("SELECT * FROM "+table))
            v=export(db,out,table,ds,rows,pk);reports[table]={"rows":v["rows"],"columns":v["columns"]}
        # Static scores are deliberately separate: context flags/season/target tag
        # and reference item are not supplied by the villager row alone.
        db.execute("""CREATE VIEW villager_item_static_components AS
        SELECT n.source_index,n.res_name,i.item_id,i.parameter_word,c.color_score,
        s.static_pair_score AS style_score,i.season_index,i.effective_gender_index,
        CASE WHEN n.tag1_raw=9 THEN 0.0 ELSE w1.score END AS direct_tag1_score_candidate,
        CASE WHEN n.tag2_raw=9 THEN 0.0 ELSE w2.score END AS direct_tag2_score_candidate,
        NULL AS actual_preference,0 AS runtime_verified
        FROM villager_preference_profile n CROSS JOIN item_preference_profile i
        JOIN color_pair_score c ON c.preference_color1=n.color1_raw AND c.preference_color2=n.color2_raw AND c.item_color1=i.color1 AND c.item_color2=i.color2
        JOIN npc_style_score s ON s.source_index=n.source_index AND s.style2_index=i.style2_index
        LEFT JOIN item_aitag_rank a ON a.item_id=i.item_id AND a.tag_bit=n.tag1_raw
        LEFT JOIN rank_weight w1 ON w1.rank_index=a.rank_index
        LEFT JOIN item_aitag_rank b ON b.item_id=i.item_id AND b.tag_bit=n.tag2_raw
        LEFT JOIN rank_weight w2 ON w2.rank_index=b.rank_index""")
        view_defs=defs(("source_index","村民原版行"),("res_name","村民资源名"),("item_id","道具ID"),("parameter_word","道具实例参数"),("color_score","静态颜色子评分"),("style_score","静态风格子评分"),("season_index","道具季节编号"),("effective_gender_index","道具性别编号"),("direct_tag1_score_candidate","直接标签一评分候选"),("direct_tag2_score_candidate","直接标签二评分候选"),("actual_preference","实际完整偏好未知"),("runtime_verified","实机验证状态"))
        for name,ds in (("villager_item_static_components",view_defs),("column_dictionary",defs(("table_name","表名"),("ordinal","字段顺序"),("column_name","字段名"),("description_zh","中文说明"),("definition_json","字段定义")))):
            db.executemany("INSERT INTO column_dictionary VALUES(?,?,?,?,?)",((name,i,d["column"],d["description_zh"],compact(d)) for i,d in enumerate(ds)))
        assert db.execute("SELECT count(*) FROM villager_item_static_components WHERE source_index=0").fetchone()[0]==11178
        assert db.execute("SELECT count(*) FROM villager_item_static_components WHERE source_index=416").fetchone()[0]==11178
        assert db.execute("SELECT count(*) FROM item_aitag_rank").fetchone()[0]==570078
        db.commit();assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        schema=[dict(table_name=t,ordinal=i,column_name=k,description_zh=z,definition=json.loads(d)) for t,i,k,z,d in db.execute("SELECT * FROM column_dictionary ORDER BY table_name,ordinal")]
    (out/"schema_zh.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report=dict(schema="acnh-villager-preference-v1",tables=reports,logical_pairs=11178*417,source_databases=provenance,source_evidence=ev,runtime_verified=False,notes_zh="正常记录静态组件，不是完整偏好推荐。村民颜色原值直接参与比较；名称仍标候选。季节、性别上下文、参考道具、随机、过滤等未统一为单个喜爱度。实际评分 NULL。",artifacts={p.name:sha256(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");print("VILLAGER_PREFERENCE_CORE",compact(report))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--inputs",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();build(a.root,a.inputs,a.out)
