#!/usr/bin/env python3
"""Read-only ResourceCore catalog API reference, not a production order server."""
import argparse, hashlib, json, sqlite3
from contextlib import closing
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
SCHEMA='acnh-resource-core-catalog-api-v1'
BASE_SHA='7e123dfb12a82d0f60923912856299e66efa7ee0c3d1eafcf72926491c52ad76'
COLLAB_SOURCES={'sanrio':tuple('SanrioCollabo'+(str(i) if i>1 else '') for i in range(1,7)),'mario':('MarioCollabo',),'lego':('NESTCollabo',),'zelda':('ZeldaCollabo',),'splatoon':('SplatoonCollabo',),'pocket_camp':('DeliveryPocketCamp',)}
COLLAB_BY_SOURCE={s:k for k,v in COLLAB_SOURCES.items() for s in v}
LOCALES='CNzh TWzh JPja USen EUen KRko EUde EUfr EUes EUit EUnl EUru USes USfr'.split()
class BadRequest(ValueError): pass
def connect(path):
 db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');return db
def rows(db,sql,args=()):return [dict(r) for r in db.execute(sql,args)]
def one(db,sql,args=()):
 r=db.execute(sql,args).fetchone();return dict(r) if r else None
def integer(s,name,lo,hi):
 try:v=int(s)
 except (ValueError,TypeError):raise BadRequest(name+' must be integer')
 if not lo<=v<=hi:raise BadRequest(name+' out of range')
 return v
def like(s):return '%'+s.replace('!','!!').replace('%','!%').replace('_','!_')+'%'
ITEM="""SELECT i.id,i.resource_name,c.native_kind,c.raw_kind,c.web_category_candidate,c.ui_category,c.ui_group_crc,c.acquisition_source,c.static_unlock_flag,c.remake_id,g.original_enum_name AS furniture_group_candidate,
 l.name,l.status AS name_status,m.item_image_path AS img,m.closet_image_path AS closet_img,q.mode AS quantity_mode,q.raw_limit AS raw_stack_limit,q.nominal_amount,q.nominal_unit,t.max_stack_candidate,t.max_stack_verified,i.raw_can_set_item,i.raw_can_put,i.raw_cant_take_over,i.can_inventory,i.can_pickup,i.can_drop,i.can_cross_island,i.can_auto_deliver,
 CASE WHEN d.item_id IS NULL THEN 0 ELSE 1 END AS dlc_acquisition_route_candidate
 FROM item i JOIN item_catalog c ON c.id=i.id JOIN item_locale l ON l.item_id=i.id AND l.locale=? JOIN item_image_catalog m ON m.id=i.id JOIN quantity_decode_candidate q ON q.item_id=i.id JOIN item_quantity_rule t ON t.item_id=i.id LEFT JOIN furniture_group_candidate g ON g.group_crc=i.group_crc_candidate LEFT JOIN dlc_acquisition_candidate d ON d.item_id=i.id"""
VILLAGER="""SELECT v.id,v.res_name,l.name,v.collaboration_group,v.birthday,v.hobby_candidate,v.photo_item_id,v.poster_item_id,v.can_adopt,v.can_invite,v.can_amiibo_invite FROM villager v JOIN villager_locale l ON l.villager_id=v.id AND l.locale=?"""
def enrich_item(r):
 # No generic legacy type/count: quantity is a definition, not an order request.
 r['collaboration_source_group']=COLLAB_BY_SOURCE.get(r['acquisition_source'])
 r['delivery_status']='review' if r['can_auto_deliver'] is None else 'verified_allowed' if r['can_auto_deliver']==1 else 'verified_denied'
 return r
def page(db,sql,params,alias,opts,transform=lambda x:x):
 after=integer(opts.get('after_id','-1'),'after_id',-1,65535)
 limit=integer(opts.get('limit','50'),'limit',1,100)
 data=rows(db,sql+' AND '+alias+'.id>? ORDER BY '+alias+'.id LIMIT ?',(*params,after,limit+1))
 return {'items':[transform(r) for r in data[:limit]],'next_after_id':data[limit-1]['id'] if len(data)>limit else None,'limit':limit}
def dispatch(db,path,opts):
 if path.startswith('/v2/'):
  from villager_v2 import dispatch_v2
  return dispatch_v2(db,path,opts)
 locale=opts.get('locale','CNzh')
 if locale not in LOCALES:raise BadRequest('unsupported locale')
 q=opts.get('q','')
 if len(q)>120:raise BadRequest('q too long')
 common={'locale','q','after_id','limit'}
 if path=='/v1/meta':
  return {'schema':SCHEMA,'game_version':'3.0.3','runtime_verified':False,'locales':LOCALES,'counts':{t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('item','villager','recipe','image_asset')}}
 if path=='/v1/categories':
  return {'web':rows(db,'SELECT web_category_candidate AS key,COUNT(*) AS item_count FROM item_catalog GROUP BY 1 ORDER BY 1'),'native':rows(db,'SELECT native_kind AS key,COUNT(*) AS item_count FROM item_catalog GROUP BY 1 ORDER BY 1'),'ui':rows(db,'SELECT ui_category AS key,COUNT(*) AS item_count FROM item_catalog GROUP BY 1 ORDER BY 1'),'sources':rows(db,'SELECT acquisition_source AS key,COUNT(*) AS item_count FROM item_catalog GROUP BY 1 ORDER BY 1')}
 if path=='/v1/items':
  filters={'category':'c.web_category_candidate','kind':'c.native_kind','ui':'c.ui_category','source':'c.acquisition_source','series':'g.original_enum_name','quantity_mode':'q.mode'}
  if set(opts)-common-set(filters)-{'has_image','dlc_route','collaboration'}:raise BadRequest('unknown item filter')
  sql=ITEM+' WHERE 1=1';args=[locale]
  if q:sql+=" AND (l.name LIKE ? ESCAPE '!' OR i.resource_name LIKE ? ESCAPE '!')";args.extend([like(q),like(q)])
  for k,col in filters.items():
   if k in opts:sql+=' AND '+col+'=?';args.append(opts[k])
  if 'collaboration' in opts:
   group=opts['collaboration']
   if group not in COLLAB_SOURCES:raise BadRequest('unsupported collaboration source group')
   sources=COLLAB_SOURCES[group];sql+=' AND c.acquisition_source IN ('+','.join('?' for _ in sources)+')';args.extend(sources)
  for k,col in [('has_image','m.item_image_path'),('dlc_route','d.item_id')]:
   if k in opts:sql+=' AND '+col+(' IS NOT NULL' if integer(opts[k],k,0,1) else ' IS NULL')
  return page(db,sql,args,'i',opts,enrich_item)
 if path.startswith('/v1/items/'):
  i=integer(path.split('/')[-1],'id',0,65535)
  r=one(db,ITEM+' WHERE i.id=?',(locale,i))
  if r is None:return None
  r=enrich_item(r);r['contexts']=rows(db,'SELECT context,can_pickup,can_drop,can_carry_across_island,can_save_after_return,can_auto_deliver FROM capability_context WHERE item_id=? ORDER BY context',(i,))
  r['recipe_ids']=[x['id'] for x in rows(db,'SELECT id FROM recipe WHERE output_item_id=?',(i,))]
  return r
 if path=='/v1/villagers':
  if set(opts)-common-{'collaboration'}:raise BadRequest('unknown villager filter')
  sql=VILLAGER+' WHERE 1=1';args=[locale]
  if q:sql+=" AND (l.name LIKE ? ESCAPE '!' OR v.res_name LIKE ? ESCAPE '!')";args.extend([like(q),like(q)])
  if 'collaboration' in opts:sql+=' AND v.collaboration_group=?';args.append(opts['collaboration'])
  return page(db,sql,args,'v',opts)
 if path.startswith('/v1/villagers/'):
  i=integer(path.split('/')[-1],'id',0,65535);r=one(db,VILLAGER+' WHERE v.id=?',(locale,i))
  if r is None:return None
  r['images']=rows(db,'SELECT family,path,mapping_evidence FROM villager_image WHERE villager_id=? ORDER BY family,path',(i,))
  r['moveout_branches']=rows(db,'SELECT node,valid_actor_case,target_node,graph_reaches_inducement,eligibility FROM villager_moveout_branch WHERE villager_id=? ORDER BY node',(i,))
  r['recruitment_contexts']=rows(db,'SELECT context,eligibility,reason FROM villager_recruitment_context WHERE villager_id=? ORDER BY context',(i,))
  return r
 if path.startswith('/v1/recipes/'):
  i=integer(path.split('/')[-1],'id',0,65535)
  r=one(db,'SELECT r.id,r.output_item_id,l.name AS output_name,r.semantic_status FROM recipe r JOIN item_locale l ON l.item_id=r.output_item_id AND l.locale=? WHERE r.id=?',(locale,i))
  if r is None:return None
  r['materials']=rows(db,'SELECT m.slot,m.item_id,l.name,m.quantity_candidate,m.semantic_status FROM recipe_material m LEFT JOIN item_locale l ON l.item_id=m.item_id AND l.locale=? WHERE m.recipe_id=? ORDER BY slot',(locale,i))
  return r
 return None
def selftest(path):
 assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==BASE_SHA
 with closing(connect(path)) as db:
  assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
  meta=dispatch(db,'/v1/meta',{});assert meta['counts']=={'item':11178,'villager':417,'recipe':924,'image_asset':17495}
  after=-1;seen=set()
  while True:
   p=dispatch(db,'/v1/items',{'limit':'100','after_id':str(after)})
   for x in p['items']:
    assert x['id'] not in seen and x['delivery_status']=='review' and x['can_auto_deliver'] is None;seen.add(x['id'])
   if p['next_after_id'] is None:break
   assert p['next_after_id']>after;after=p['next_after_id']
  assert len(seen)==11178
  assert sum(x['item_count'] for x in dispatch(db,'/v1/categories',{})['web'])==11178
  assert len(dispatch(db,'/v1/villagers',{'collaboration':'sanrio'})['items'])==6
  for group,n in {'sanrio':79,'mario':33,'lego':20,'zelda':28,'splatoon':28,'pocket_camp':11}.items():
   p=dispatch(db,'/v1/items',{'collaboration':group,'limit':'100'});assert len(p['items'])==n and p['next_after_id'] is None and all(x['collaboration_source_group']==group for x in p['items'])
  for loc in LOCALES:assert dispatch(db,'/v1/items',{'locale':loc,'limit':'1'})['items']
  i=min(seen);assert len(dispatch(db,'/v1/items/'+str(i),{})['contexts'])==6
  for r, in db.execute('SELECT id FROM recipe'):
   p=dispatch(db,'/v1/recipes/'+str(r),{});assert 1<=len(p['materials'])<=6
  for i, in db.execute('SELECT id FROM villager'):
   p=dispatch(db,'/v1/villagers/'+str(i),{});assert len(p['images'])==4 and len(p['moveout_branches'])==3 and len(p['recruitment_contexts'])==5
  assert dispatch(db,'/v1/items',{'q':"' OR 1=1 --"})['items']==[]
  try:dispatch(db,'/v1/items',{'limit':'101'});raise AssertionError('limit bypass')
  except BadRequest:pass
  try:db.execute('DELETE FROM item');raise AssertionError('write bypass')
  except sqlite3.OperationalError:pass
 print(json.dumps({'schema':SCHEMA,'items_paginated':11178,'recipes_checked':924,'villagers_checked':417,'locales_checked':14,'read_only':True,'runtime_verified':False}))
def serve(path,port):
 class Handler(BaseHTTPRequestHandler):
  def do_GET(self):
   try:
    u=urlsplit(self.path);p=parse_qs(u.query,keep_blank_values=True,max_num_fields=20)
    if any(len(v)!=1 for v in p.values()):raise BadRequest('duplicate parameter')
    with closing(connect(path)) as db:r=dispatch(db,u.path,{k:v[0] for k,v in p.items()})
    status=200 if r is not None else 404;body=r if r is not None else {'error':'not_found'}
   except (BadRequest,ValueError) as e:status=400;body={'error':str(e)}
   except sqlite3.Error:status=500;body={'error':'database_error'}
   b=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('database',type=Path);p.add_argument('--selftest',action='store_true');p.add_argument('--port',type=int,default=8765);a=p.parse_args();selftest(a.database) if a.selftest else serve(a.database,a.port)
