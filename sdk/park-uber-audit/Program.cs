using System.Text.Json;
using System.Security.Cryptography;
using ShaderLibrary;

if (args.Length != 3) throw new ArgumentException("bfsha material-manifest output-directory");
var bytes=File.ReadAllBytes(args[0]);
var digest=Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
if(digest!="912fea96a6671db31f2cee83d72e8754af1851247c5f3742f21b715b174b1049") throw new InvalidDataException("unexpected native BFSHA SHA256");
var archive=new BfshaFile(new MemoryStream(bytes));
var models=Enumerable.Range(0,archive.ShaderModels.Count).Select(i=>archive.ShaderModels.GetKey(i)).ToArray();
if (!models.Contains("park_uber")) throw new InvalidDataException("park_uber not present");
var model=archive.ShaderModels["park_uber"];
int stride=model.StaticKeyLength+model.DynamicKeyLength;
if (stride<=0 || model.KeyTable.Length!=stride*model.Programs.Count) throw new InvalidDataException("key table shape");
var descriptors=new List<(ShaderOption option,bool dynamic,int index)>();
for(int i=0;i<model.StaticOptions.Count;i++){
    var o=model.StaticOptions[i];descriptors.Add((o,false,o.Bit32Index));
}
for(int i=0;i<model.DynamicOptions.Count;i++){
    var o=model.DynamicOptions[i];descriptors.Add((o,true,model.StaticKeyLength+o.Bit32Index-o.KeyOffset));
}
if (descriptors.Any(d=>d.index<0||d.index>=stride))throw new InvalidDataException("key index range");
if (descriptors.Select(d=>d.option.Name).Distinct().Count()!=descriptors.Count)throw new InvalidDataException("duplicate option name");
var dictionary=descriptors.Select(d=>new {
    name=d.option.Name,dynamic_option=d.dynamic,key_word=d.index,mask=d.option.Bit32Mask,shift=d.option.Bit32Shift,
    default_index=d.option.DefaultChoiceIdx,
    raw_value_array_present=d.option.ChoiceValues is not null,
    raw_value_array_length=d.option.ChoiceValues?.Length ?? 0,
    choices=Enumerable.Range(0,d.option.Choices.Count).Select(i=>new {index=i,name=d.option.Choices.GetKey(i),raw_value=d.option.ChoiceValues is { } values && i<values.Length?(uint?)values[i]:null}).ToArray()
}).ToArray();
Directory.CreateDirectory(args[2]);
var json=new JsonSerializerOptions{WriteIndented=true};
File.WriteAllText(Path.Combine(args[2],"option-dictionary.json"),JsonSerializer.Serialize(dictionary,json));
Console.WriteLine($"PARK_UBER_DICTIONARY static={model.StaticOptions.Count} dynamic={model.DynamicOptions.Count} programs={model.Programs.Count} variations={model.BnshFile.Variations.Count} key_words={stride} missing_choice_value_arrays={dictionary.Count(d=>!d.raw_value_array_present)}");
using var doc=JsonDocument.Parse(File.ReadAllText(args[1]));
var reports=new List<object>();
foreach(var mat in doc.RootElement.GetProperty("materials").EnumerateArray()){
    var name=mat.GetProperty("name").GetString()!;
    var opts=mat.GetProperty("sections").GetProperty("shader_assign").GetProperty("options").EnumerateArray()
        .ToDictionary(x=>x.GetProperty("key").GetString()!,x=>x.GetProperty("value").GetString()!);
    var known=descriptors.Where(d=>opts.ContainsKey(d.option.Name)).ToArray();
    var unknown=opts.Keys.Except(known.Select(d=>d.option.Name)).OrderBy(x=>x).ToArray();
    var invalid=known.Where(d=>d.option.Choices.GetIndex(opts[d.option.Name])<0).Select(d=>new {name=d.option.Name,value=opts[d.option.Name]}).ToArray();
    var missing=descriptors.Where(d=>!opts.ContainsKey(d.option.Name)).Select(d=>new {name=d.option.Name,dynamic_option=d.dynamic}).ToArray();
    var staticMatches=new List<int>();var providedMatches=new List<int>();
    if(invalid.Length==0){
        var constraints=known.Select(d=>(d.dynamic,d.index,d.option,choice:d.option.Choices.GetIndex(opts[d.option.Name]))).ToArray();
        for(int p=0;p<model.Programs.Count;p++){
            int start=p*stride;
            if(constraints.Where(c=>!c.dynamic).All(c=>c.option.GetChoiceIndex(model.KeyTable[start+c.index])==c.choice)){
                staticMatches.Add(p);
                if(constraints.All(c=>c.option.GetChoiceIndex(model.KeyTable[start+c.index])==c.choice))providedMatches.Add(p);
            }
        }
    }
    // Record reference renderer context separately; never use defaults or choose a first match.
    var context=new Dictionary<string,string>{{"gsys_assign_type","gsys_assign_material"},{"gsys_index_stream_format","0"},{"system_id","0"}};
    var ctx=descriptors.Where(d=>context.ContainsKey(d.option.Name)&&!opts.ContainsKey(d.option.Name)).ToArray();
    var contextInvalid=ctx.Where(d=>d.option.Choices.GetIndex(context[d.option.Name])<0).Select(d=>d.option.Name).ToArray();
    var contextMatches=contextInvalid.Length>0?Array.Empty<int>():providedMatches.Where(p=>ctx.All(d=>d.option.GetChoiceIndex(model.KeyTable[p*stride+d.index])==d.option.Choices.GetIndex(context[d.option.Name]))).ToArray();
    var matches=contextMatches.Select(p=>{
        var prog=model.Programs[p];
        return new {program_index=p,variation_index=prog.VariationIndex,variation_in_bounds=prog.VariationIndex>=0&&prog.VariationIndex<model.BnshFile.Variations.Count,
            key_words=model.KeyTable.Skip(p*stride).Take(stride).Select(x=>unchecked((uint)x).ToString("x8")).ToArray(),
            unresolved_options=descriptors.Where(d=>!opts.ContainsKey(d.option.Name)&&!ctx.Any(c=>c.option.Name==d.option.Name)).Select(d=>{
                int i=d.option.GetChoiceIndex(model.KeyTable[p*stride+d.index]);
                return new {name=d.option.Name,choice_index=i,value=i>=0&&i<d.option.Choices.Count?d.option.Choices.GetKey(i):null};
            }).ToArray()};
    }).ToArray();
    reports.Add(new {material=name,provided_count=opts.Count,recognized_count=known.Length,unknown_options=unknown,invalid_choices=invalid,missing_options=missing,
        static_match_count=staticMatches.Count,provided_match_count=providedMatches.Count,provided_program_indices=providedMatches,
        reference_context=context,context_invalid=contextInvalid,context_match_count=matches.Length,context_candidates=matches});
    Console.WriteLine("PARK_UBER_MATCH "+JsonSerializer.Serialize(new {material=name,recognized=known.Length,unknown=unknown.Length,invalid=invalid.Length,missing=missing.Length,static_matches=staticMatches.Count,provided_matches=providedMatches.Count,context_matches=matches.Length,program_sample=matches.Take(8).Select(x=>new {x.program_index,x.variation_index,x.variation_in_bounds})}));
}
File.WriteAllText(Path.Combine(args[2],"manifest.json"),JsonSerializer.Serialize(new {schema="acnh303-park-uber-key-table-v1",library_commit="2e4bcd1a8ad902b42f2136c2bc26609fa4a3be68",archive_sha256=digest,archive_name=archive.Name,models,static_options=model.StaticOptions.Count,dynamic_options=model.DynamicOptions.Count,programs=model.Programs.Count,variations=model.BnshFile.Variations.Count,static_key_words=model.StaticKeyLength,dynamic_key_words=model.DynamicKeyLength,missing_choice_value_arrays=dictionary.Count(d=>!d.raw_value_array_present),materials=reports,native_runtime_verified=false,channel_semantics_verified=false},json));
Console.WriteLine($"PARK_UBER_DICTIONARY static={model.StaticOptions.Count} dynamic={model.DynamicOptions.Count} programs={model.Programs.Count} variations={model.BnshFile.Variations.Count} key_words={stride}");
