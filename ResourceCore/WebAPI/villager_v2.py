"""Read-only V2 villager catalog. Existing V1 routes remain unchanged."""
def dispatch_v2(db,path,opts):
 from catalog_api import BadRequest,LOCALES,rows,one,integer,like,page
 locale=opts.get('locale','CNzh')
 if locale not in LOCALES:raise BadRequest('unsupported locale')
 def has(name):return db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(name,)).fetchone() is not None
 has_motto=has('villager_motto_catalog');has_room=has('villager_room_item');has_style=has('villager_style_enum_candidate')
 if path=='/v2/villagers/meta':
  if opts:raise BadRequest('unknown meta filter')
  return {'schema':'acnh-villager-core-v2-preview','runtime_verified':False,'villagers':417,'locales':LOCALES,'motto_available':has_motto,'room_items_available':has_room,'style_candidates_available':has_style,'style_labels_verified':False}
 if path not in ('/v2/villagers',) and not path.startswith('/v2/villagers/'):return None
 select="SELECT v.*, (SELECT path FROM villager_image im WHERE im.villager_id=v.id ORDER BY family,path LIMIT 1) AS image_candidate FROM villager_catalog_v2 v"
 def add_motto(r):
  m=one(db,'SELECT motto FROM villager_motto_catalog WHERE villager_id=? AND locale=?',(r['id'],locale)) if has_motto else None
  r['motto']=m['motto'] if m else None
  return r
 if path=='/v2/villagers':
  filters={'species':'species_code','looks':'looks_key','hobby':'hobby_candidate','collaboration':'collaboration_group','gender':'gender_group'}
  if set(opts)-{'locale','q','limit','after_id','color_raw','style_raw'}-set(filters):raise BadRequest('unknown villager filter')
  q=opts.get('q','')
  if len(q)>120:raise BadRequest('q too long')
  sql=select+' WHERE v.locale=?';args=[locale]
  if q:sql+=" AND (v.name LIKE ? ESCAPE '!' OR v.label LIKE ? ESCAPE '!' OR v.default_phrase LIKE ? ESCAPE '!')";args.extend([like(q)]*3)
  for k,col in filters.items():
   if k in opts:sql+=' AND v.'+col+'=?';args.append(opts[k])
  for k,role,hi in [('color_raw','color',14),('style_raw','style',6)]:
   if k in opts:
    sql+=" AND EXISTS (SELECT 1 FROM villager_preference p WHERE p.villager_id=v.id AND p.role IN (?,?) AND p.raw_value=?)";args.extend([role+'_1',role+'_2',integer(opts[k],k,0,hi)])
  return page(db,sql,args,'v',opts,add_motto)
 if set(opts)-{'locale'}:raise BadRequest('unknown detail filter')
 ident=path[len('/v2/villagers/'):]
 i=integer(ident,'id',0,65535)
 r=one(db,select+' WHERE v.locale=? AND v.id=?',(locale,i))
 if r is None:return None
 r=add_motto(r)
 r['locales']=rows(db,'SELECT l.locale,l.name,p.default_phrase FROM villager_locale l JOIN villager_default_phrase p USING(villager_id,locale) WHERE l.villager_id=? ORDER BY l.locale',(i,))
 if has_motto:
  localized={x['locale']:x['motto'] for x in rows(db,'SELECT locale,motto FROM villager_motto_catalog WHERE villager_id=?',(i,))}
 else:localized={}
 for loc in r['locales']:loc['motto']=localized.get(loc['locale'])
 r['preferences']=rows(db,'SELECT p.role,p.raw_value,p.evidence,c.key AS color_key_candidate FROM villager_preference p LEFT JOIN villager_color_enum c ON c.id=p.color_id_candidate WHERE p.villager_id=? ORDER BY p.role',(i,))
 if has_style:
  styles={x['raw_value']:x['key'] for x in rows(db,'SELECT raw_value,key FROM villager_style_enum_candidate')}
  r['style_crosscheck']=one(db,'SELECT status FROM villager_style_crosscheck WHERE villager_id=?',(i,))['status']
 else:styles={};r['style_crosscheck']='unavailable'
 for pref in r['preferences']:pref['style_key_candidate']=styles.get(pref['raw_value']) if pref['role'].startswith('style_') else None
 r['default_items']=rows(db,'SELECT a.role,a.item_id,c.resource_name,l.name,c.item_image_path AS img FROM villager_item_relation a JOIN item_image_catalog c ON c.id=a.item_id JOIN item_locale l ON l.item_id=a.item_id AND l.locale=? WHERE a.villager_id=? ORDER BY a.role',(locale,i))
 r['amiibo_records']=rows(db,'SELECT s.source_row,s.character_code_raw,s.card_index_raw,s.type_raw,l.evidence,l.can_invite FROM villager_amiibo_link l JOIN villager_amiibo_source s USING(source_row) WHERE l.villager_id=? ORDER BY s.source_row',(i,))
 r['images']=rows(db,'SELECT family,path,mapping_evidence FROM villager_image WHERE villager_id=? ORDER BY family,path',(i,))
 r['recruitment_contexts']=rows(db,'SELECT context,eligibility,reason FROM villager_recruitment_context WHERE villager_id=? ORDER BY context',(i,))
 r['house']=one(db,'SELECT room_resource_candidate,wall_type_raw,floor_type_raw,layout_status,music_item_id,music_status FROM villager_house_template WHERE villager_id=?',(i,))
 r['room_items']=rows(db,'SELECT a.role,a.ordinal,a.item_id,a.packed_item_hex,a.raw_coord_a,a.raw_coord_b,a.raw_coord_c,a.source_field,a.evidence,c.resource_name,l.name,c.item_image_path AS img FROM villager_room_item a JOIN item_image_catalog c ON c.id=a.item_id JOIN item_locale l ON l.item_id=a.item_id AND l.locale=? WHERE a.villager_id=? ORDER BY a.role,a.ordinal',(locale,i)) if has_room else []
 return r
