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
var materialLinks=new List<object>();
var materialBlocks=Enumerable.Range(0,model.UniformBlocks.Count).Select(i=>(name:model.UniformBlocks.GetKey(i),block:model.UniformBlocks[i])).Where(x=>x.block.Type==BfshaUniformBlock.BlockType.Material).ToArray();
if(materialBlocks.Length!=1)throw new InvalidDataException("expected one material block");
var materialBlock=materialBlocks[0];
string? Hash(byte[]? value)=>value is null?null:Convert.ToHexString(SHA256.HashData(value)).ToLowerInvariant();
object? Code(BnshFile.ShaderCode? code)=>code is null?null:new {bytecode_bytes=code.ByteCode?.Length,bytecode_sha256=Hash(code.ByteCode),control_bytes=code.ControlCode?.Length,control_sha256=Hash(code.ControlCode)};
object? Reflection(BnshFile.ShaderReflectionData? r)=>r is null?null:new {
    inputs=Enumerable.Range(0,r.Inputs.Count).Select(i=>new {name=r.Inputs.GetKey(i),slot=r.Inputs[i]?.Value}).ToArray(),
    outputs=Enumerable.Range(0,r.Outputs.Count).Select(i=>new {name=r.Outputs.GetKey(i),slot=r.Outputs[i]?.Value}).ToArray(),
    samplers=Enumerable.Range(0,r.Samplers.Count).Select(i=>new {name=r.Samplers.GetKey(i),slot=r.Samplers[i]?.Value}).ToArray(),
    uniform_buffers=Enumerable.Range(0,r.UniformBuffers.Count).Select(i=>new {name=r.UniformBuffers.GetKey(i),slot=r.UniformBuffers[i]?.Value}).ToArray()
};
var programDetails=new Dictionary<int,object>();
object InspectProgram(int p){
    var prog=model.Programs[p];
    if(prog.VariationIndex<0||prog.VariationIndex>=model.BnshFile.Variations.Count)throw new InvalidDataException("variation out of range");
    var native=model.BnshFile.Variations[prog.VariationIndex].BinaryProgram;
    return new {
        program_index=p,variation_index=prog.VariationIndex,used_attribute_flags=prog.UsedAttributeFlags,
        sampler_locations=prog.SamplerIndices.Select((loc,i)=>new {index=i,name=i<model.Samplers.Count?model.Samplers.GetKey(i):null,vertex=loc.VertexLocation,fragment=loc.FragmentLocation}).ToArray(),
        uniform_locations=prog.UniformBlockIndices.Select((loc,i)=>new {index=i,name=i<model.UniformBlocks.Count?model.UniformBlocks.GetKey(i):null,vertex=loc.VertexLocation,fragment=loc.FragmentLocation}).ToArray(),
        vertex=Code(native.VertexShader),fragment=Code(native.FragmentShader),
        vertex_reflection=Reflection(native.VertexShaderReflection),fragment_reflection=Reflection(native.FragmentShaderReflection)
    };
}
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
    // Audit exact mismatches by option, not bit distance. Never promote nearest programs.
    var staticConstraints=known.Where(d=>!d.dynamic && d.option.Choices.GetIndex(opts[d.option.Name])>=0)
        .Select(d=>(d.index,d.option,choice:d.option.Choices.GetIndex(opts[d.option.Name]))).ToArray();
    var distances=Enumerable.Range(0,model.Programs.Count).Select(p=>(p,distance:staticConstraints.Count(c=>c.option.GetChoiceIndex(model.KeyTable[p*stride+c.index])!=c.choice))).ToArray();
    int minDistance=distances.Min(x=>x.distance);
    var nearest=distances.Where(x=>x.distance==minDistance).Select(x=>x.p).ToArray();
    var mismatchGroups=nearest.Select(p=>new {program_index=p, differences=staticConstraints.Select(c=>{
        int actual=c.option.GetChoiceIndex(model.KeyTable[p*stride+c.index]);
        return new {name=c.option.Name,expected=opts[c.option.Name],actual_index=actual,actual=actual>=0&&actual<c.option.Choices.Count?c.option.Choices.GetKey(actual):null,mismatch=actual!=c.choice};
    }).Where(x=>x.mismatch).ToArray()}).ToArray();
    var patterns=mismatchGroups.GroupBy(x=>string.Join("|",x.differences.OrderBy(d=>d.name).Select(d=>$"{d.name}:{d.expected}->{d.actual}")))
        .Select(g=>new {signature=g.Key,count=g.Count(),program_indices=g.Select(x=>x.program_index).ToArray()}).OrderByDescending(x=>x.count).ThenBy(x=>x.signature).ToArray();
    Console.WriteLine("PARK_UBER_MISMATCH_GROUPS "+JsonSerializer.Serialize(new {material=name,groups=patterns.Select(x=>new {x.signature,x.count})}));
    var sections=mat.GetProperty("sections");
    var resourceSamplers=mat.GetProperty("sampler_texture_order_candidates").EnumerateArray().ToDictionary(x=>x.GetProperty("sampler").GetString()!,x=>x.GetProperty("texture").GetString()!);
    var assignments=sections.GetProperty("shader_assign").GetProperty("sampler_assignments").EnumerateArray().Select(x=>new {shader_sampler=x.GetProperty("key").GetString()!,resource_sampler=x.GetProperty("value").GetString()!}).ToArray();
    var samplerLinks=assignments.Select(a=>new {a.shader_sampler,a.resource_sampler,texture=resourceSamplers.TryGetValue(a.resource_sampler,out var t)?t:null,archive_sampler_index=model.Samplers.GetIndex(a.shader_sampler)}).ToArray();
    var paramLinks=sections.GetProperty("shader_params").EnumerateArray().Select(p=>{
        string n=p.GetProperty("name").GetString()!;
        int idx=materialBlock.block.Uniforms.GetIndex(n);
        int width=p.GetProperty("size").GetInt32(),type=p.GetProperty("type_raw").GetInt32();
        int? offset=idx<0?null:materialBlock.block.Uniforms[idx].DataOffset;
        int? candidate=offset-1;
        bool scalarVector=type>=12&&type<=15&&width==4*(type-11);
        return new {name=n,source_offset=p.GetProperty("data_offset").GetInt32(),source_size=width,type_raw=type,raw_hex=p.GetProperty("raw_hex").GetString(),uniform_index=idx,uniform_offset_raw=offset,reference_renderer_offset_candidate=candidate,
            direct_float_copy_candidate=scalarVector&&candidate.HasValue&&candidate.Value>=0&&candidate.Value+width<=materialBlock.block.Size};
    }).ToArray();
    var linkedPrograms=contextMatches.Select(p=>new {program_index=p,samplers=samplerLinks.Select(a=>{
        var locs=model.Programs[p].SamplerIndices;
        bool bounded=a.archive_sampler_index>=0&&a.archive_sampler_index<locs.Count;
        return new {a.shader_sampler,a.resource_sampler,a.texture,a.archive_sampler_index,vertex=bounded?(int?)locs[a.archive_sampler_index].VertexLocation:null,fragment=bounded?(int?)locs[a.archive_sampler_index].FragmentLocation:null};
    }).ToArray()}).ToArray();
    materialLinks.Add(new {material=name,material_block=materialBlock.name,material_block_size=materialBlock.block.Size,sampler_links=samplerLinks,parameter_links=paramLinks,program_sampler_links=linkedPrograms,reference_offset_rule="DataOffset - 1 (Cafe-Shader-Studio reference renderer; not runtime proof)",native_runtime_verified=false});
    Console.WriteLine("PARK_UBER_MATERIAL_LINKS "+JsonSerializer.Serialize(new {material=name,block=materialBlock.name,size=materialBlock.block.Size,params_matched=paramLinks.Count(x=>x.uniform_index>=0),float_copy_candidates=paramLinks.Count(x=>x.direct_float_copy_candidate),samplers=samplerLinks,programs=linkedPrograms}));
    foreach(int p in contextMatches)if(!programDetails.ContainsKey(p))programDetails[p]=InspectProgram(p);
    Console.WriteLine("PARK_UBER_DISTANCE "+JsonSerializer.Serialize(new {material=name,min_distance=minDistance,nearest_count=nearest.Length,nearest_sample=mismatchGroups.Take(4)}));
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
        reference_context=context,context_invalid=contextInvalid,context_match_count=matches.Length,context_candidates=matches,minimum_static_option_distance=minDistance,nearest_programs_diagnostic=mismatchGroups,mismatch_groups=patterns});
    Console.WriteLine("PARK_UBER_MATCH "+JsonSerializer.Serialize(new {material=name,recognized=known.Length,unknown=unknown.Length,invalid=invalid.Length,missing=missing.Length,static_matches=staticMatches.Count,provided_matches=providedMatches.Count,context_matches=matches.Length,program_sample=matches.Take(8).Select(x=>new {x.program_index,x.variation_index,x.variation_in_bounds})}));
}

 // Exact reference-context targets, established by FSHP + RenderInfo (run 46337522354).
 // Raw NVN payloads remain on the runner, outside the uploaded artifact.
 var targets=new[]{(material:"mReBody",program:1312,variation:480),(material:"mLight",program:3568,variation:1784)};
 var nativeDir=Path.Combine(Path.GetDirectoryName(Path.GetFullPath(args[2]))!,"park-uber-native-local");
 Directory.CreateDirectory(nativeDir);
 var targeted=new List<object>();
 foreach(var t in targets){
     var prog=model.Programs[t.program];
     if(prog.VariationIndex!=t.variation || prog.UsedAttributeFlags!=295)throw new InvalidDataException("target identity mismatch");
     var native=model.BnshFile.Variations[t.variation].BinaryProgram;
     var fragment=native.FragmentShader;
     if(fragment is null || fragment.ByteCode is null || fragment.ByteCode.Length==0 || native.FragmentShaderReflection is null)throw new InvalidDataException("missing fragment code/reflection");
     var stem=$"program-{t.program}-variation-{t.variation}";
     File.WriteAllBytes(Path.Combine(nativeDir,stem+".fragment.nvn"),fragment.ByteCode);
     if(fragment.ControlCode is not null)File.WriteAllBytes(Path.Combine(nativeDir,stem+".fragment.control"),fragment.ControlCode);
     var mat=doc.RootElement.GetProperty("materials").EnumerateArray().Single(x=>x.GetProperty("name").GetString()==t.material);
     var sections=mat.GetProperty("sections");
     var opts=sections.GetProperty("shader_assign").GetProperty("options").EnumerateArray().ToDictionary(x=>x.GetProperty("key").GetString()!,x=>x.GetProperty("value").GetString()!);
     bool Relevant(string n)=>new[]{"normal","roughness","metal","occlusion","emission","alpha","opacity","texcoord","specular","ao_"}.Any(s=>n.Contains(s,StringComparison.Ordinal));
     var selected=descriptors.Where(d=>Relevant(d.option.Name)).Select(d=>{
         int idx=d.option.GetChoiceIndex(model.KeyTable[t.program*stride+d.index]);
         if(idx<0||idx>=d.option.Choices.Count)throw new InvalidDataException("target key index");
         return new {name=d.option.Name,material_value=opts.TryGetValue(d.option.Name,out var value)?value:null,choice_index=idx,program_choice=d.option.Choices.GetKey(idx)};
     }).ToArray();
     var samplerPairs=mat.GetProperty("sampler_texture_order_candidates").EnumerateArray().ToDictionary(x=>x.GetProperty("sampler").GetString()!,x=>x.GetProperty("texture").GetString()!);
     var linked=sections.GetProperty("shader_assign").GetProperty("sampler_assignments").EnumerateArray().Select(a=>{
         var n=a.GetProperty("key").GetString()!;
         var resource=a.GetProperty("value").GetString()!;
         int idx=model.Samplers.GetIndex(n);
         if(idx<0 || idx>=prog.SamplerIndices.Count || !samplerPairs.ContainsKey(resource))throw new InvalidDataException("missing sampler binding");
         var loc=prog.SamplerIndices[idx];
         return new {shader_sampler=n,resource_sampler=resource,texture=samplerPairs[resource],archive_sampler_index=idx,vertex=loc.VertexLocation,fragment=loc.FragmentLocation};
     }).ToArray();
     if(linked.Length!=4)throw new InvalidDataException("unexpected material sampler count");
     var row=new {material=t.material,program_index=t.program,variation_index=t.variation,
         shader=InspectProgram(t.program),material_sampler_links=linked,selected_options=selected,
         material_parameters=sections.GetProperty("shader_params").EnumerateArray().Where(x=>Relevant(x.GetProperty("name").GetString()!)).ToArray(),
         raw_payload_exported_to_runner=true,native_runtime_verified=false,channel_semantics_verified=false};
     targeted.Add(row);
     Console.WriteLine("PARK_UBER_TARGET_FRAGMENT "+JsonSerializer.Serialize(new {material=t.material,program_index=t.program,variation_index=t.variation,fragment=Code(fragment),samplers=linked,selected_options=selected.Where(x=>x.name.StartsWith("material_select_")||x.name.StartsWith("material_emission")||x.name=="material_alpha"||x.name=="material_alpha_channel")}));
 }
 File.WriteAllText(Path.Combine(args[2],"target-fragment-evidence.json"),JsonSerializer.Serialize(new {schema="acnh303-park-uber-target-fragment-v1",archive_sha256=digest,shape_evidence_run=46337522354L,targets=targeted,raw_payloads_uploaded=false,native_runtime_verified=false,channel_semantics_verified=false},json));

File.WriteAllText(Path.Combine(args[2],"material-links.json"),JsonSerializer.Serialize(materialLinks,json));
// Portable raw KeyTable and program-to-variation mapping; no GPU bytecode is redistributed.
var keyBytes=new byte[model.KeyTable.Length*4];
for(int i=0;i<model.KeyTable.Length;i++)System.Buffers.Binary.BinaryPrimitives.WriteInt32LittleEndian(keyBytes.AsSpan(i*4,4),model.KeyTable[i]);
File.WriteAllBytes(Path.Combine(args[2],"key-table.le32"),keyBytes);
var programMap=Enumerable.Range(0,model.Programs.Count).Select(i=>new {program_index=i,variation_index=model.Programs[i].VariationIndex,used_attribute_flags=model.Programs[i].UsedAttributeFlags}).ToArray();
if(programMap.Any(p=>p.variation_index<0||p.variation_index>=model.BnshFile.Variations.Count))throw new InvalidDataException("program variation out of range");
File.WriteAllText(Path.Combine(args[2],"program-map.json"),JsonSerializer.Serialize(programMap,json));
Console.WriteLine("PARK_UBER_KEYS "+JsonSerializer.Serialize(new {bytes=keyBytes.Length,sha256=Hash(keyBytes),program_count=programMap.Length,distinct_variations=programMap.Select(p=>p.variation_index).Distinct().Count()}));
File.WriteAllText(Path.Combine(args[2],"program-bindings.json"),JsonSerializer.Serialize(programDetails.Values,json));
File.WriteAllText(Path.Combine(args[2],"uniform-blocks.json"),JsonSerializer.Serialize(Enumerable.Range(0,model.UniformBlocks.Count).Select(i=>{
    var block=model.UniformBlocks[i];return new {name=model.UniformBlocks.GetKey(i),index=block.Index,size=block.Size,type=block.Type.ToString(),
        uniforms=Enumerable.Range(0,block.Uniforms.Count).Select(j=>new {name=block.Uniforms.GetKey(j),index=block.Uniforms[j].Index,data_offset=block.Uniforms[j].DataOffset,block_index=block.Uniforms[j].BlockIndex}).ToArray()};
}),json));
Console.WriteLine("PARK_UBER_BINDINGS "+JsonSerializer.Serialize(new {program_count=programDetails.Count,uniform_blocks=model.UniformBlocks.Count,samplers=model.Samplers.Count,attributes=model.Attributes.Count}));
File.WriteAllText(Path.Combine(args[2],"manifest.json"),JsonSerializer.Serialize(new {schema="acnh303-park-uber-key-table-v1",library_commit="2e4bcd1a8ad902b42f2136c2bc26609fa4a3be68",archive_sha256=digest,archive_name=archive.Name,models,static_options=model.StaticOptions.Count,dynamic_options=model.DynamicOptions.Count,programs=model.Programs.Count,variations=model.BnshFile.Variations.Count,static_key_words=model.StaticKeyLength,dynamic_key_words=model.DynamicKeyLength,missing_choice_value_arrays=dictionary.Count(d=>!d.raw_value_array_present),materials=reports,native_runtime_verified=false,channel_semantics_verified=false},json));
Console.WriteLine($"PARK_UBER_DICTIONARY static={model.StaticOptions.Count} dynamic={model.DynamicOptions.Count} programs={model.Programs.Count} variations={model.BnshFile.Variations.Count} key_words={stride}");
