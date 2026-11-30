#!/usr/bin/env python3
"""Read-only local ItemVariantCore candidate API. Not a production HTTP server."""
import argparse, hashlib, json, re, sqlite3
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
LOCALES=("CNzh","TWzh","JPja","USen","EUen","KRko","EUde","EUfr","EUes","EUit","EUnl","EUru","USes","USfr")
class ApiError(Exception):
    def __init__(self,status,message):self.status=status;super().__init__(message)
def query(db,sql,args=()):
    return [dict(r) for r in db.execute(sql,args)]
def integer(s,lo,hi):
    if not re.fullmatch(r"[0-9]{1,10}",s) or not lo<=int(s)<=hi:raise ApiError(400,"invalid integer")
    return int(s)
def placeholders(values):
    return ",".join("?" for _ in values)
def load_items(db,ids,loc):
    marks=placeholders(ids)
    parents=query(db,"SELECT item_id,internal_name,model_name,kind_label,remake_id,body_count,fabric_count,ability_index FROM variant_parent WHERE item_id IN ("+marks+")",ids)
    items={p["item_id"]:{"parent":p,"locale":loc,"selectors":[],"custom_design":None,"runtime_verified":False,"sku_enabled":False} for p in parents}
    ordinary=[p["item_id"] for p in parents if p["kind_label"]!="Bromide"]
    photo=[p["item_id"] for p in parents if p["kind_label"]=="Bromide"]
    for keys,view,cols,order in (
        (ordinary,"selector_display_candidate","selector,selector_index,label,display_text,display_status","selector,selector_index"),
        (photo,"photo_selector_display_candidate","'body' AS selector,body_index AS selector_index,label,display_text,display_status","body_index")):
        if keys:
            for row in query(db,"SELECT item_id,"+cols+" FROM "+view+" WHERE item_id IN ("+placeholders(keys)+") AND locale=? ORDER BY item_id,"+order,(*keys,loc)):
                items[row.pop("item_id")]["selectors"].append(row)
    for row in query(db,"SELECT item_id,normal_index_limit_exclusive,conditional_index_limit_exclusive FROM design_selector_candidate WHERE item_id IN ("+marks+")",ids):
        items[row.pop("item_id")]["custom_design"]=row
    return items
def dispatch(db,path,params):
    def opt(name,default):
        values=params.get(name,[default])
        if len(values)!=1:raise ApiError(400,"duplicate parameter")
        return values[0]
    def allow(*names):
        if set(params)-set(names):raise ApiError(400,"unknown parameter")
    def locale():
        loc=opt("locale","CNzh")
        if loc not in LOCALES:raise ApiError(400,"unsupported locale")
        return loc
    if path=="/v1/variants/health":
        allow()
        return {"schema":"acnh-variant-query-v1","runtime_verified":False,"sku_enabled":False}
    if path=="/v1/variants/common-categories":
        allow("locale")
        loc=locale()
        return {"locale":loc,"items":query(db,"""SELECT DISTINCT c.category_id,c.category_name,d.label,d.display_text,d.status AS display_status
           FROM common_pattern_source c LEFT JOIN locale_display_candidate d
           ON d.member='Remake/STR_Remake_CmnFabricCategory.msbt' AND d.locale=? AND d.label=printf('Cmn_%04d',c.category_id)
           ORDER BY c.category_id""",(loc,))}
    if path=="/v1/variants/items":
        allow("ids","locale")
        raw=opt("ids","").split(",")
        if not 1<=len(raw)<=50:raise ApiError(400,"batch size must be 1..50")
        ids=[integer(x,0,65535) for x in raw]
        if len(set(ids))!=len(ids):raise ApiError(400,"duplicate item id")
        loc=locale()
        items=load_items(db,ids,loc)
        return {"locale":loc,"items":[items[i] for i in ids if i in items],"missing_item_ids":[i for i in ids if i not in items],"runtime_verified":False,"sku_enabled":False}
    m=re.fullmatch(r"/v1/variants/items/([0-9]+)(/combinations)?",path)
    if not m:raise ApiError(404,"route not found")
    item=integer(m[1],0,65535)
    if not m[2]:
        allow("locale")
        items=load_items(db,[item],locale())
        if item not in items:raise ApiError(404,"variant parent not found")
        return items[item]
    if not db.execute("SELECT 1 FROM variant_parent WHERE item_id=?",(item,)).fetchone():
        raise ApiError(404,"variant parent not found")
    allow("mode","limit","offset")
    mode=opt("mode","ordinary")
    limit=integer(opt("limit","50"),1,200)
    offset=integer(opt("offset","0"),0,1000000)
    options={
      "ordinary":("variant_candidate","body_index,fabric_index","variant_key,body_index,fabric_index,parameter_word_candidate,layout_count,png_count"),
      "common":("common_pattern_catalog_candidate","body_index,pattern_id","body_index,pattern_id,parameter_word_candidate,category_id,resource_name,model_path,pattern_color_a,pattern_color_b"),
      "photo":("photo_variant_candidate","body_index,wall_state","body_index,wall_state,frame_model_name")}
    if mode not in options:raise ApiError(400,"unsupported mode")
    table,order,columns=options[mode]
    total=db.execute("SELECT count(*) FROM "+table+" WHERE item_id=?",(item,)).fetchone()[0]
    rows=query(db,"SELECT "+columns+" FROM "+table+" WHERE item_id=? ORDER BY "+order+" LIMIT ? OFFSET ?",(item,limit,offset))
    # Fetch page resources in one SQL query, not per combination.
    for row in rows:row["resources"]=[]
    if rows and mode=="ordinary":
        bykey={r["variant_key"]:r for r in rows}
        for resource in query(db,"SELECT variant_key,role,path,git_blob_sha1 FROM variant_resource WHERE variant_key IN ("+placeholders(bykey)+") ORDER BY variant_key,role,path",tuple(bykey)):
            bykey[resource.pop("variant_key")]["resources"].append(resource)
    elif rows and mode=="photo":
        frames={(r["wall_state"],r["body_index"]):r for r in query(db,"SELECT wall_state,body_index,'frame_model' AS role,model_path AS path,git_blob_sha1 FROM photo_frame_resource_candidate WHERE model_path IS NOT NULL")}
        for row in rows:
            frame=frames.get((row["wall_state"],row["body_index"]))
            if frame:row["resources"].append({k:frame[k] for k in ("role","path","git_blob_sha1")})
    elif rows and mode=="common":
        patterns={r["pattern_id"]:r for r in query(db,"SELECT pattern_id,model_path,model_blob_sha1 FROM common_pattern_source WHERE pattern_id IN ("+placeholders(rows)+")",tuple(r["pattern_id"] for r in rows))}
        for row in rows:
            p=patterns.get(row["pattern_id"])
            if p and p["model_path"] and p["model_blob_sha1"]:
                row["resources"].append({"role":"common_pattern_model","path":p["model_path"],"git_blob_sha1":p["model_blob_sha1"]})
    return {"item_id":item,"mode":mode,"total":total,"limit":limit,"offset":offset,"items":rows,"runtime_verified":False,"sku_enabled":False}
def main():
    a=argparse.ArgumentParser();a.add_argument("--src",type=Path,required=True);a.add_argument("--port",type=int,default=8765);v=a.parse_args()
    manifest=json.loads((v.src/"manifest.json").read_text("utf-8"))
    schemas={"acnh-item-variant-core-v1.1.3-candidate":"item_variant_v113_candidate.sqlite3",
             "acnh-item-variant-core-v1.1.4-candidate":"item_variant_v114_candidate.sqlite3",
             "acnh-item-variant-release-v1.2.0-rc.1":"item_variant.sqlite3"}
    filename=schemas.get(manifest.get("schema"))
    if filename is None:raise ValueError("unsupported database schema")
    p=v.src/filename
    if manifest.get("runtime_verified") is not False or manifest.get("sku_enabled")!=0:
        raise ValueError("unexpected candidate flags")
    if hashlib.sha256(p.read_bytes()).hexdigest()!=manifest["sqlite_sha256"]:
        raise ValueError("database SHA256 mismatch")
    uri=p.resolve().as_uri()+"?mode=ro&immutable=1"
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                url=urlsplit(self.path)
                with sqlite3.connect(uri,uri=True) as db:
                    db.row_factory=sqlite3.Row
                    db.execute("PRAGMA query_only=ON")
                    payload=dispatch(db,url.path,parse_qs(url.query,keep_blank_values=True));status=200
            except ApiError as e:payload={"error":str(e)};status=e.status
            data=json.dumps(payload,ensure_ascii=False,separators=(",",":")).encode("utf-8")
            self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    ThreadingHTTPServer(("127.0.0.1",v.port),Handler).serve_forever()
if __name__=="__main__":main()
