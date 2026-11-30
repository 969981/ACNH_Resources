#!/usr/bin/env python3
"""Measure actual query counts and same-run elapsed time; no absolute latency threshold."""
import argparse,collections,json,sqlite3,time
from pathlib import Path
from server import dispatch,query
def run(src,out):
    uri=(src/"item_variant_v113_candidate.sqlite3").resolve().as_uri()+"?mode=ro&immutable=1"
    with sqlite3.connect(uri,uri=True) as db:
        db.row_factory=sqlite3.Row
        ids=[r[0] for r in db.execute("SELECT item_id FROM variant_parent WHERE ordinary_candidate=1 ORDER BY item_id LIMIT 25")]+[r[0] for r in db.execute("SELECT item_id FROM variant_parent WHERE kind_label='Bromide' ORDER BY item_id LIMIT 25")]
        assert len(set(ids))==50
        def measure(fn):
            q=[];db.set_trace_callback(q.append)
            begin=time.perf_counter()
            try:r=fn()
            finally:db.set_trace_callback(None)
            return r,{"query_count":len(q),"elapsed_ms":round((time.perf_counter()-begin)*1000,3)}
        def single():return [dispatch(db,"/v1/variants/items/"+str(i),{"locale":["CNzh"]}) for i in ids]
        def batch():return dispatch(db,"/v1/variants/items",{"ids":[",".join(map(str,ids))],"locale":["CNzh"]})["items"]
        single();batch()
        a,one=measure(single);b,many=measure(batch)
        assert a==b and many["query_count"]==4 and many["query_count"]<one["query_count"]
        page,ordinary=measure(lambda:dispatch(db,"/v1/variants/items/79/combinations",{"limit":["200"]}))
        assert page["total"]==56 and len(page["items"])==56 and ordinary["query_count"]<=4
        common=db.execute("SELECT item_id FROM common_pattern_variant_candidate ORDER BY item_id LIMIT 1").fetchone()[0]
        cp,common_stats=measure(lambda:dispatch(db,"/v1/variants/items/"+str(common)+"/combinations",{"mode":["common"],"limit":["200"]}))
        assert len(cp["items"])==200 and all(x["resources"] for x in cp["items"]) and common_stats["query_count"]<=4
        photo,photo_stats=measure(lambda:dispatch(db,"/v1/variants/items/370/combinations",{"mode":["photo"],"limit":["200"]}))
        assert len(photo["items"])==16 and all(x["resources"] for x in photo["items"]) and photo_stats["query_count"]<=4
        plans={}
        for name,sql,args in (
            ("ordinary_page","SELECT variant_key FROM variant_candidate WHERE item_id=? ORDER BY body_index,fabric_index LIMIT 200",(79,)),
            ("common_page","SELECT pattern_id FROM common_pattern_variant_candidate WHERE item_id=? ORDER BY body_index,pattern_id LIMIT 200",(common,)),
            ("locale","SELECT display_text FROM locale_display_candidate WHERE locale=? AND member=? AND label=?",("JPja","Remake/STR_Remake_FabricColor.msbt","Ftr_00079_0")),
            ("resources","SELECT role,path FROM variant_resource WHERE variant_key=? ORDER BY role,path",("79:0:0",))):
            plans[name]=[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+sql,args)]
        report={"schema":"variant-api-query-perf-v1","batch_size":50,"single_requests":one,"batch_request":many,"ordinary_page":ordinary,"common_page":common_stats,"photo_page":photo_stats,"query_plans":plans,"runtime_verified":False}
        out.mkdir(parents=True,exist_ok=True)
        (out/"query-perf.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")
        print("ADB_VARIANT_API_PERF",json.dumps(report,separators=(",",":")))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--src",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    v=a.parse_args();run(v.src,v.out)
