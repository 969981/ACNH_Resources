export const locales = ['CNzh','TWzh','JPja','USen','EUen','KRko','EUde','EUfr','EUes','EUit','EUnl','EUru','USes','USfr'] as const;
export type Locale = typeof locales[number];
export type Flag = 0 | 1;
export type VerifiedFlag = Flag | null;
export type Collaboration = 'sanrio'|'mario'|'lego'|'zelda'|'splatoon'|'pocket_camp';
export type VillagerGroup = 'ordinary'|'sanrio'|'splatoon'|'zelda';
export type QuantityMode = 'ordinary_stack_guarded'|'non_stack_guard_returns_one'|'nominal_id';
export interface Page<T> { items: T[]; next_after_id: number|null; limit: number }
export interface Meta { schema: 'acnh-resource-core-catalog-api-v1'; game_version: string; runtime_verified: boolean; locales: Locale[]; counts: {item:number;villager:number;recipe:number;image_asset:number} }
export interface CategoryCount { key: string; item_count: number }
export interface Categories { web:CategoryCount[];native:CategoryCount[];ui:CategoryCount[];sources:CategoryCount[] }
export interface Item {
 id:number; resource_name:string; native_kind:string; raw_kind:string; web_category_candidate:string;
 ui_category:string;ui_group_crc:number;acquisition_source:string;static_unlock_flag:string|null;
 remake_id:number|null;furniture_group_candidate:string|null;name:string|null;name_status:string;
 img:string|null;closet_img:string|null;quantity_mode:QuantityMode;raw_stack_limit:number;
 nominal_amount:number|null;nominal_unit:'bell'|'turnip'|null;max_stack_candidate:number|null;max_stack_verified:number|null;
 raw_can_set_item:Flag;raw_can_put:Flag;raw_cant_take_over:Flag;
 can_inventory:VerifiedFlag;can_pickup:VerifiedFlag;can_drop:VerifiedFlag;can_cross_island:VerifiedFlag;can_auto_deliver:VerifiedFlag;
 dlc_acquisition_route_candidate:Flag;collaboration_source_group:Collaboration|null;
 delivery_status:'review'|'verified_allowed'|'verified_denied';
}
export interface ItemContext {context:string;can_pickup:VerifiedFlag;can_drop:VerifiedFlag;can_carry_across_island:VerifiedFlag;can_save_after_return:VerifiedFlag;can_auto_deliver:VerifiedFlag}
export interface ItemDetail extends Item {contexts:ItemContext[];recipe_ids:number[]}
export interface Villager {id:number;res_name:string;name:string;collaboration_group:VillagerGroup;birthday:string|null;hobby_candidate:string|null;photo_item_id:number|null;poster_item_id:number|null;can_adopt:VerifiedFlag;can_invite:VerifiedFlag;can_amiibo_invite:VerifiedFlag}
export interface VillagerDetail extends Villager {images:{family:string;path:string;mapping_evidence:string}[];moveout_branches:{node:number;valid_actor_case:Flag;target_node:number;graph_reaches_inducement:Flag;eligibility:VerifiedFlag}[];recruitment_contexts:{context:string;eligibility:VerifiedFlag;reason:string}[]}
export interface Recipe {id:number;output_item_id:number;output_name:string|null;semantic_status:string;materials:{slot:number;item_id:number|null;name:string|null;quantity_candidate:number;semantic_status:string}[]}
export interface PageQuery {locale?:Locale;q?:string;after_id?:number;limit?:number}
export interface ItemQuery extends PageQuery {category?:string;kind?:string;ui?:string;source?:string;series?:string;quantity_mode?:QuantityMode;has_image?:Flag;dlc_route?:Flag;collaboration?:Collaboration}
export interface VillagerQuery extends PageQuery {collaboration?:VillagerGroup}
export interface VillagerV2Meta {schema:'acnh-villager-core-v2-preview';runtime_verified:boolean;villagers:number;locales:Locale[];motto_available:boolean;room_items_available:boolean;style_candidates_available:boolean;style_labels_verified:boolean}
export interface VillagerV2 {id:number;res_name:string;label:string;species_code:string;looks_key:string;looks_id:number;gender_group:'boy'|'girl';hobby_candidate:string|null;birthday:string|null;collaboration_group:VillagerGroup;locale:Locale;name:string;default_phrase:string;initial_remake_raw:number;talk_type_raw:number;npc_color_raw:number;wall_type_raw:number;floor_type_raw:number;can_adopt:VerifiedFlag;can_invite:VerifiedFlag;can_amiibo_invite:VerifiedFlag;layout_status:string;music_status:string;music_item_id:number|null;image_candidate:string|null;motto:string|null}
export interface VillagerV2Detail extends VillagerV2 {locales:{locale:Locale;name:string;default_phrase:string;motto:string|null}[];preferences:{role:'color_1'|'color_2'|'style_1'|'style_2'|'tag_1'|'tag_2';raw_value:number;evidence:string;color_key_candidate:string|null;style_key_candidate:string|null}[];style_crosscheck:string;room_items:{role:string;ordinal:number;item_id:number;packed_item_hex:string;raw_coord_a:number|null;raw_coord_b:number|null;raw_coord_c:number|null;source_field:string;evidence:string;resource_name:string;name:string|null;img:string|null}[];default_items:{role:string;item_id:number;resource_name:string;name:string|null;img:string|null}[];amiibo_records:{source_row:number;character_code_raw:number;card_index_raw:number;type_raw:number;evidence:string;can_invite:VerifiedFlag}[];images:VillagerDetail['images'];recruitment_contexts:VillagerDetail['recruitment_contexts'];house:{room_resource_candidate:string;wall_type_raw:number;floor_type_raw:number;layout_status:string;music_item_id:number|null;music_status:string}}
export interface VillagerV2Query extends VillagerQuery {species?:string;looks?:string;hobby?:string;gender?:'boy'|'girl';color_raw?:number;style_raw?:number}
export class CatalogError extends Error {constructor(public readonly status:number,message:string){super(message);this.name='CatalogError'}}
function checkInt(n:number,min:number,max:number,label:string){if(!Number.isSafeInteger(n)||n<min||n>max)throw new RangeError(label)}
export class CatalogClient {
 private readonly base:URL;
 constructor(baseUrl:string,private readonly fetcher:typeof fetch=globalThis.fetch) {
  this.base=new URL(baseUrl);if(!['http:','https:'].includes(this.base.protocol)||this.base.username||this.base.password||this.base.search||this.base.hash)throw new TypeError('Invalid API base URL');
  if(!this.base.pathname.endsWith('/'))this.base.pathname+='/';
 }
 private async get<T>(path:string,query:object={},signal?:AbortSignal):Promise<T>{
  const url=new URL(path,this.base);
  for(const [key,value] of Object.entries(query))if(value!==undefined)url.searchParams.set(key,String(value));
  const response=await this.fetcher(url,{method:'GET',headers:{accept:'application/json'},signal});
  if(!response.ok)throw new CatalogError(response.status,'Catalog request failed: '+response.status);
  return await response.json() as T; // Compile-time DTOs; contract validated in CI against real service.
 }
 private checkPage(q:PageQuery){if(q.limit!==undefined)checkInt(q.limit,1,100,'limit');if(q.after_id!==undefined)checkInt(q.after_id,-1,65535,'after_id');if(q.locale!==undefined&&!locales.includes(q.locale))throw new RangeError('locale');if(q.q!==undefined&&[...q.q].length>120)throw new RangeError('q')}
 meta(signal?:AbortSignal){return this.get<Meta>('v1/meta',{},signal)}
 categories(signal?:AbortSignal){return this.get<Categories>('v1/categories',{},signal)}
 items(q:ItemQuery={},signal?:AbortSignal){this.checkPage(q);return this.get<Page<Item>>('v1/items',q,signal)}
 item(id:number,locale:Locale='CNzh',signal?:AbortSignal){checkInt(id,0,65535,'id');return this.get<ItemDetail>('v1/items/'+id,{locale},signal)}
 villagers(q:VillagerQuery={},signal?:AbortSignal){this.checkPage(q);return this.get<Page<Villager>>('v1/villagers',q,signal)}
 villager(id:number,locale:Locale='CNzh',signal?:AbortSignal){checkInt(id,0,65535,'id');return this.get<VillagerDetail>('v1/villagers/'+id,{locale},signal)}
 recipe(id:number,locale:Locale='CNzh',signal?:AbortSignal){checkInt(id,0,65535,'id');return this.get<Recipe>('v1/recipes/'+id,{locale},signal)}
 villagerV2Meta(signal?:AbortSignal){return this.get<VillagerV2Meta>('v2/villagers/meta',{},signal)}
 villagersV2(q:VillagerV2Query={},signal?:AbortSignal){this.checkPage(q);if(q.color_raw!==undefined)checkInt(q.color_raw,0,14,'color_raw');if(q.style_raw!==undefined)checkInt(q.style_raw,0,6,'style_raw');return this.get<Page<VillagerV2>>('v2/villagers',q,signal)}
 villagerV2(id:number,locale:Locale='CNzh',signal?:AbortSignal){checkInt(id,0,65535,'id');return this.get<VillagerV2Detail>('v2/villagers/'+id,{locale},signal)}
 async *allItems(q:Omit<ItemQuery,'after_id'>={},signal?:AbortSignal):AsyncGenerator<Item>{
  let after=-1;
  do {
   const p=await this.items({...q,after_id:after,limit:q.limit??100},signal);
   let previous=after;
   for(const item of p.items){if(!Number.isSafeInteger(item.id)||item.id<=previous)throw new Error('Invalid catalog item order');previous=item.id;yield item}
   if(p.next_after_id===null)return;
   if(p.next_after_id!==previous||previous<=after)throw new Error('Invalid catalog cursor');
   after=p.next_after_id;
  }while(true)
 }
}
export interface ListingDecision {policy_version:'v1-preview'; encyclopedia_visible:true; catalog_draft_allowed:boolean; review_required:boolean; storefront_publish_allowed:false; order_acceptance_allowed:false; auto_delivery_allowed:false; reasons:string[]}
/** Non-authorizing policy. Server-owned merchant approval, stock, price, runtime
 * proof and version-bound delivery validation must be a separate future gate.
 * Never convert catalog flags or client-provided claims into order permission. */
export function assessItemListing(item:Item):ListingDecision {
 const reasons:string[]=['merchant_approval_missing','fulfillment_proof_missing'];
 const blocked=item.web_category_candidate==='internal';
 if(blocked)reasons.push('internal_native_category');
 if(['quest','special','event'].includes(item.web_category_candidate))reasons.push('special_category_manual_review');
 if(item.raw_can_set_item!==1)reasons.push('raw_inventory_flag_not_allowed');
 if(!item.img)reasons.push('no_main_image');
 if(!item.name)reasons.push('unresolved_localized_name');
 if(item.quantity_mode==='nominal_id')reasons.push('special_quantity_model');
 if(item.dlc_acquisition_route_candidate===1||item.collaboration_source_group!==null)reasons.push('acquisition_restriction_review');
 if(item.can_auto_deliver!==1)reasons.push('auto_delivery_not_verified');
 return {policy_version:'v1-preview',encyclopedia_visible:true,catalog_draft_allowed:!blocked,review_required:true,storefront_publish_allowed:false,order_acceptance_allowed:false,auto_delivery_allowed:false,reasons};
}
export function assessVillagerListing(v:Villager):ListingDecision {
 const reasons=['merchant_approval_missing','fulfillment_proof_missing'];
 if(v.collaboration_group!=='ordinary')reasons.push('collaboration_moveout_restriction');
 if(v.can_adopt!==1)reasons.push('online_adoption_not_verified');
 return {policy_version:'v1-preview',encyclopedia_visible:true,catalog_draft_allowed:v.collaboration_group==='ordinary',review_required:true,storefront_publish_allowed:false,order_acceptance_allowed:false,auto_delivery_allowed:false,reasons};
}
