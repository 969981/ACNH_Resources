using Acnh.Variants;
using var http=new HttpClient();
var api=new VariantClient(http,args[0]);
static void Check(bool condition){if(!condition)throw new Exception("Variant contract failed");}
var baby=await api.ItemAsync(79,"JPja");
Check(baby.parent.remake_id==1216 && baby.selectors.Length==15 && baby.selectors.Single(x=>x.selector=="fabric"&&x.selector_index==0).display_text=="無地ホワイト");
var page=await api.CombinationsAsync(79,"ordinary",5);
Check(page.total==56 && page.items.Length==5 && !page.sku_enabled && !page.runtime_verified && page.items[0].resources.Length>0);
Check((await api.CombinationsAsync(79,"ordinary",5,55)).items.Length==1);
Check((await api.ItemAsync(370)).selectors.Length==8);
Check((await api.CombinationsAsync(370,"photo",200)).total==16);
Check((await api.CategoriesAsync()).items.Length==11);
try {await api.CombinationsAsync(79,"ordinary",201);throw new Exception("Invalid limit accepted");}catch(HttpRequestException){}
Console.WriteLine("ADB_VARIANT_CS_API PASS");
