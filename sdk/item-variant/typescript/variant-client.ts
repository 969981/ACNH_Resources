export type Locale = "CNzh"|"TWzh"|"JPja"|"USen"|"EUen"|"KRko"|"EUde"|"EUfr"|"EUes"|"EUit"|"EUnl"|"EUru"|"USes"|"USfr";
export type Mode = "ordinary"|"common"|"photo";
export type Selector = {selector:"body"|"fabric";selector_index:number;label:string;display_text:string|null;display_status:string};
export type Parent = {item_id:number;internal_name:string;model_name:string;kind_label:string;remake_id:number;body_count:number;fabric_count:number;ability_index:number};
export type Flags = {runtime_verified:false;sku_enabled:false};
export type Item = Flags & {parent:Parent;locale:Locale;selectors:Selector[];custom_design:{normal_index_limit_exclusive:number;conditional_index_limit_exclusive:number}|null};
export type Resource = {role:string;path:string;git_blob_sha1:string};
export type Combination = {body_index:number;fabric_index?:number;pattern_id?:number;wall_state?:number;variant_key?:string;parameter_word_candidate?:number;layout_count?:number;png_count?:number;frame_model_name?:string;category_id?:number;resource_name?:string;model_path?:string|null;pattern_color_a?:string;pattern_color_b?:string;resources:Resource[]};
export type Page = Flags & {item_id:number;mode:Mode;total:number;limit:number;offset:number;items:Combination[]};
export type Category = {category_id:number;category_name:string;label:string|null;display_text:string|null;display_status:string|null};
export class VariantClient {
 readonly baseUrl: string;
 constructor(baseUrl:string){this.baseUrl=baseUrl;}
 private async get<T>(path:string):Promise<T>{
  const r=await fetch(this.baseUrl.replace(/\/$/,"")+"/v1/variants/"+path);
  if(!r.ok)throw new Error("Variant API "+r.status);
  return await r.json() as T;
 }
 item(id:number,locale:Locale="CNzh"){return this.get<Item>("items/"+id+"?locale="+encodeURIComponent(locale))}
 batch(ids:number[],locale:Locale="CNzh"){return this.get<Flags & {locale:Locale;items:Item[];missing_item_ids:number[]}>("items?"+new URLSearchParams({ids:ids.join(","),locale}))}
 combinations(id:number,mode:Mode="ordinary",limit=50,offset=0){return this.get<Page>("items/"+id+"/combinations?"+new URLSearchParams({mode,limit:String(limit),offset:String(offset)}))}
 categories(locale:Locale="CNzh"){return this.get<{locale:Locale;items:Category[]}>("common-categories?locale="+encodeURIComponent(locale))}
}
