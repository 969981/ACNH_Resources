import argparse,json,sys
from pathlib import Path
from contextlib import closing
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate
from catalog_api import connect,dispatch,BadRequest,LOCALES
def run(path):
 spec=json.loads((Path(__file__).parent/'openapi.json').read_text());validate(spec)
 schemas=spec['components']['schemas']
 validators={n:Draft202012Validator({**schemas[n],'components':{'schemas':schemas}}) for n in ('VillagerV2Meta','VillagerV2Page','VillagerV2Detail','VillagerPage','VillagerDetail','ItemPage')}
 with closing(connect(path)) as db:
  def check(n,p,opts={}):
   v=dispatch(db,p,opts);validators[n].validate(v);return v
  meta=check('VillagerV2Meta','/v2/villagers/meta');assert meta['villagers']==417
  count=0
  for locale in LOCALES:
   seen=set();after=-1
   while True:
    page=check('VillagerV2Page','/v2/villagers',{'locale':locale,'after_id':str(after),'limit':'100'})
    for row in page['items']:
     assert row['id'] not in seen and row['locale']==locale and row['can_adopt'] is None and row['default_phrase'];seen.add(row['id'])
    if page['next_after_id'] is None:break
    assert page['next_after_id']>after;after=page['next_after_id']
   assert len(seen)==417;count+=len(seen)
  details=0;links=0
  for i, in db.execute('SELECT id FROM villager'):
   for loc in ('CNzh','USen'):
    d=check('VillagerV2Detail','/v2/villagers/'+str(i),{'locale':loc})
    assert len(d['locales'])==14 and len(d['preferences'])==6 and len(d['default_items'])==6 and len(d['images'])==4 and len(d['recruitment_contexts'])==5
    if meta['room_items_available']:
     assert d['house']['music_item_id'] is not None and len(d['room_items'])>=5
     assert any(x['role']=='room_music' and x['item_id']==d['house']['music_item_id'] for x in d['room_items'])
    else:assert d['house']['music_item_id'] is None and not d['room_items']
    if meta['style_candidates_available']:assert all(x['style_key_candidate'] is not None for x in d['preferences'] if x['role'].startswith('style'))
    if meta['room_items_available'] and meta['motto_available']:assert d['motto'] and all(x['motto'] for x in d['locales'])
    assert all(x['can_invite'] is None for x in d['amiibo_records'])
    if loc=='CNzh':links+=len(d['amiibo_records'])
    details+=1
   check('VillagerDetail','/v1/villagers/'+str(i))
  assert links==473
  for key,col in [('species','species_code'),('looks','looks_key'),('hobby','hobby_candidate'),('collaboration','collaboration_group'),('gender','gender_group')]:
   for val,n in db.execute('SELECT '+col+',count(*) FROM villager_catalog_v2 WHERE locale="CNzh" GROUP BY '+col):
    after=-1;ids=[]
    while True:
     p=check('VillagerV2Page','/v2/villagers',{key:val,'limit':'100','after_id':str(after)})
     ids.extend(x['id'] for x in p['items']);assert all(x[col]==val for x in p['items'])
     if p['next_after_id'] is None:break
     after=p['next_after_id']
    assert len(ids)==len(set(ids))==n
  for key,role,hi in [('color_raw','color',14),('style_raw','style',6)]:
   for value in range(hi+1):
    expected={r[0] for r in db.execute('SELECT DISTINCT villager_id FROM villager_preference WHERE role IN (?,?) AND raw_value=?',(role+'_1',role+'_2',value))}
    after=-1;actual=set()
    while True:
     p=check('VillagerV2Page','/v2/villagers',{key:str(value),'after_id':str(after),'limit':'100'})
     actual.update(x['id'] for x in p['items'])
     if p['next_after_id'] is None:break
     after=p['next_after_id']
    assert expected==actual
  assert check('VillagerV2Page','/v2/villagers',{'q':"' OR 1=1 --"})['items']==[]
  for opt in ({'color_raw':'15'},{'style_raw':'7'},{'limit':'101'},{'unknown':'x'}):
   try:dispatch(db,'/v2/villagers',opt);raise AssertionError(opt)
   except BadRequest:pass
  check('ItemPage','/v1/items',{'limit':'1'})
  assert count==5838 and details==834
 print(json.dumps({'locale_rows':count,'details_checked':details,'amiibo_links':links,'all_filters_checked':True,'v1_compatibility':True,'motto_available':meta['motto_available'],'room_items_available':meta['room_items_available'],'style_candidates_available':meta['style_candidates_available'],'runtime_verified':False}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('db',type=Path);run(p.parse_args().db)
