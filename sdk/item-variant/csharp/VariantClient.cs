using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
namespace Acnh.Variants;
public sealed record Parent(int item_id,string internal_name,string model_name,string kind_label,int remake_id,int body_count,int fabric_count,int ability_index);
public sealed record Selector(string selector,int selector_index,string label,string? display_text,string display_status);
public sealed record Design(int normal_index_limit_exclusive,int conditional_index_limit_exclusive);
public sealed record Item(Parent parent,string locale,Selector[] selectors,Design? custom_design,bool runtime_verified,bool sku_enabled);
public sealed record Resource(string role,string path,string git_blob_sha1);
public sealed record Combination(int body_index,int? fabric_index,int? pattern_id,int? wall_state,string? variant_key,int? parameter_word_candidate,int? layout_count,int? png_count,string? frame_model_name,int? category_id,string? resource_name,string? model_path,string? pattern_color_a,string? pattern_color_b,Resource[] resources);
public sealed record Batch(string locale,Item[] items,int[] missing_item_ids,bool runtime_verified,bool sku_enabled);
public sealed record Page(int item_id,string mode,int total,int limit,int offset,Combination[] items,bool runtime_verified,bool sku_enabled);
public sealed record Category(int category_id,string category_name,string? label,string? display_text,string? display_status);
public sealed record Categories(string locale,Category[] items);
public sealed class VariantClient(HttpClient http, string baseUrl) {
  private async Task<T> Get<T>(string path,CancellationToken ct) where T : class =>
    await http.GetFromJsonAsync<T>(baseUrl.TrimEnd('/')+"/v1/variants/"+path,ct) ?? throw new JsonException("Empty response");
  public Task<Item> ItemAsync(int id,string locale="CNzh",CancellationToken ct=default)=>Get<Item>($"items/{id}?locale={Uri.EscapeDataString(locale)}",ct);
  public Task<Batch> BatchAsync(IEnumerable<int> ids,string locale="CNzh",CancellationToken ct=default)=>Get<Batch>($"items?ids={Uri.EscapeDataString(string.Join(",",ids))}&locale={Uri.EscapeDataString(locale)}",ct);
  public Task<Page> CombinationsAsync(int id,string mode="ordinary",int limit=50,int offset=0,CancellationToken ct=default)=>Get<Page>($"items/{id}/combinations?mode={Uri.EscapeDataString(mode)}&limit={limit}&offset={offset}",ct);
  public Task<Categories> CategoriesAsync(string locale="CNzh",CancellationToken ct=default)=>Get<Categories>($"common-categories?locale={Uri.EscapeDataString(locale)}",ct);
}
