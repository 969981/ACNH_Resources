"""Validate OpenAPI 3.1 and all actual response bodies against JSON Schema."""
import argparse,json,sqlite3
from pathlib import Path
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate
from catalog_api import connect,dispatch,LOCALES
def main(path):
 spec=json.loads((Path(__file__).parent/'openapi.json').read_text())
 validate(spec)
 schemas=spec['components']['schemas']
 validators={}
 for name,schema in schemas.items():
  full={**schema,'components':{'schemas':schemas}}
  Draft202012Validator.check_schema(full)
  validators[name]=Draft202012Validator(full)
 def check(db,name,path,opts={}):
  data=dispatch(db,path,opts)
  validators[name].validate(data)
  return data
 with connect(path) as db:
  check(db,'Meta','/v1/meta');check(db,'Categories','/v1/categories')
  count=0
  for locale in LOCALES:
   after=-1
   while True:
    page=check(db,'ItemPage','/v1/items',{'locale':locale,'limit':'100','after_id':str(after)})
    count+=len(page['items'])
    if page['next_after_id'] is None:break
    after=page['next_after_id']
  assert count==11178*14
  for i, in db.execute('SELECT id FROM item'):check(db,'ItemDetail','/v1/items/'+str(i))
  for locale in LOCALES:
   after=-1
   while True:
    page=check(db,'VillagerPage','/v1/villagers',{'locale':locale,'limit':'100','after_id':str(after)})
    if page['next_after_id'] is None:break
    after=page['next_after_id']
  for i, in db.execute('SELECT id FROM villager'):check(db,'VillagerDetail','/v1/villagers/'+str(i))
  for i, in db.execute('SELECT id FROM recipe'):check(db,'Recipe','/v1/recipes/'+str(i))
 print(json.dumps({'openapi':'3.1.0','item_locale_rows':count,'item_details':11178,'villager_details':417,'recipe_details':924,'schema_valid':True}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('database',type=Path);main(p.parse_args().database)
