#!/usr/bin/env python3
"""Read native FMAT RenderInfo and compare raw vs reference-renderer key selection."""
import argparse,collections,hashlib,json,math,struct
from pathlib import Path
import acnh_formats as af
from acnh303_parasol_model_evidence import NCA,SOURCES,gitsha
from probe_acnh_babybed_textures import nested_files
from acnh303_parasol_material_preview import native_materials
from acnh303_parasol_shader_evidence import check,unpack,u16,u64,name,keys
KEY_SHA="8a3e50ebfea20b2adea655b89ab91ce7e52f225dd65bb46bfd2b5a9b805868be"
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text("utf-8"))
def unique(root,filename):
    a=list(root.rglob(filename));assert len(a)==1,(filename,a);return a[0]
def render_infos(b,m):
    base=m["offset"]+8
    vals,dic=unpack(b,base+8,"QQ");n=u16(b,base+0x92)
    assert n<=512
    names=keys(b,dic,n);check(b,vals,24*n);rows=[]
    for i,k in enumerate(names):
        p=vals+i*24
        stored=name(b,u64(b,p));ptr=u64(b,p+8);count,typ=unpack(b,p+16,"HB")
        assert stored==k and count<=4096 and typ in (0,1,2),(k,stored,count,typ)
        if count:assert ptr>0
        if typ==2:
            data=[name(b,u64(b,ptr+8*j)) for j in range(count)]
            assert all(v is not None for v in data)
        else:
            data=list(unpack(b,ptr,("i" if typ==0 else "f")*count))
            if typ==1:assert all(math.isfinite(v) for v in data)
        rows.append({"name":k,"type_raw":typ,"count":count,"record_offset":p,"data_offset":ptr,"values":data})
    return rows
def reference_overrides(rows):
    # Reproduce only the explicit mappings in Cafe-Shader-Studio GXConverter
    # and ShaderOptionHelper. Do not infer tree-wave, alpha source or skin count.
    ri={r["name"]:r["values"] for r in rows}
    def one(k):
        v=ri.get(k,[])
        return v[0] if len(v)==1 else None
    modes={"opaque":"0","mask":"1","translucent":"2","custom":"3"}
    funcs={"never":"0","less":"1","lequal":"3","greater":"4","nequal":"5","gequal":"6","equal":"7"}
    o={}
    mode=one("gsys_render_state_mode")
    if mode in modes:o["gsys_renderstate"]=modes[mode]
    func=one("gsys_alpha_test_func")
    if func in funcs:o["gsys_alpha_test_func"]=funcs[func]
    # Reference helper sets 1 when enabled; otherwise preserves existing shader option.
    if one("gsys_alpha_test_enable")=="true":o["gsys_alpha_test_enable"]="1"
    return o
def run(root,shader,table,out):
    out.mkdir(parents=True,exist_ok=False)
    md=read(unique(shader,"manifest.json"))
    tm=read(unique(table,"manifest.json"))
    ds=read(unique(table,"option-dictionary.json"));pm=read(unique(table,"program-map.json"))
    kb=unique(table,"key-table.le32").read_bytes()
    assert sha(kb)==KEY_SHA and tm["programs"]==len(pm)==6496
    assert tm["archive_sha256"]=="912fea96a6671db31f2cee83d72e8754af1851247c5f3742f21b715b174b1049"
    assert len(ds)==383 and len({d["name"] for d in ds})==383
    stride=tm["static_key_words"]+tm["dynamic_key_words"]
    assert stride==40 and len(kb)==len(pm)*stride*4
    words=struct.unpack("<"+"I"*(len(kb)//4),kb)
    byname={d["name"]:d for d in ds}
    assert [p["program_index"] for p in pm]==list(range(len(pm)))
    def decode(p,d):
        return (words[p*stride+d["key_word"]]&d["mask"])>>d["shift"]
    def matching(opts):
        cons=[]
        for k,v in opts.items():
            d=byname[k]
            a=[c["index"] for c in d["choices"] if c["name"]==v]
            assert len(a)==1,(k,v)
            cons.append((d,a[0]))
        return [p for p in range(len(pm)) if all(decode(p,d)==v for d,v in cons)]
    def detail(p,opts):
        missing=[]
        for d in ds:
            if d["name"] not in opts:
                i=decode(p,d)
                choices={c["index"]:c["name"] for c in d["choices"]}
                missing.append({"name":d["name"],"choice_index":i,"value":choices.get(i)})
        return {**pm[p],"unresolved_options":missing}
    src=root/NCA/"1"/"Model/FtrWherearenParasol.Nin_NX_NVN.zs"
    raw=src.read_bytes();assert gitsha(raw)==SOURCES["FtrWherearenParasol"]
    b=next(v for _,v in nested_files(raw,str(src),af) if v[:4]==b"FRES")
    assert sha(b)==md["bfres_sha256"]=="b59a21b66d8bb526ab2c79cd5c96552b14d16365cf340395773877f1c0fa1acd"
    native={m["name"]:m for m in native_materials(b)}
    reports=[]
    for m in md["materials"]:
        mat=m["name"];rows=render_infos(b,native[mat]);overrides=reference_overrides(rows)
        opts={o["key"]:o["value"] for o in m["sections"]["shader_assign"]["options"]}
        assert len(opts)==379 and all(k in byname for k in opts)
        raw_matches=matching(opts)
        assert len(raw_matches)==(32 if mat=="mLight" else 0)
        adjusted={**opts,**overrides}
        adjusted_matches=matching(adjusted)
        ctx={"gsys_assign_type":"gsys_assign_material","gsys_index_stream_format":"0","system_id":"0"}
        assert not set(ctx)&set(adjusted)
        contextual={**adjusted,**ctx};context_matches=matching(contextual)
        changed=[{"name":k,"original":opts.get(k),"reference_value":v} for k,v in overrides.items() if opts.get(k)!=v]
        row={"material":mat,"render_infos":rows,"reference_overrides":overrides,"changed_options":changed,
             "raw_match_count":len(raw_matches),"adjusted_match_count":len(adjusted_matches),
             "reference_context":ctx,"context_match_count":len(context_matches),
             "context_candidates":[detail(p,contextual) for p in context_matches]}
        reports.append(row)
        print("PARK_UBER_RENDERINFO "+json.dumps({"material":mat,"render_info_count":len(rows),
            "render_state":{r["name"]:r["values"] for r in rows if r["name"].startswith(("gsys_render_state","gsys_alpha_test","gsys_depth_test"))},
            "changed_options":changed,"raw_matches":len(raw_matches),"adjusted_matches":len(adjusted_matches),
            "context_matches":len(context_matches),"context_candidates":row["context_candidates"][:16]},ensure_ascii=False,separators=(",",":")))
    report={"schema":"acnh303-park-uber-renderinfo-v1","bfres_sha256":sha(b),"key_table_sha256":KEY_SHA,
            "materials":reports,"native_runtime_verified":False,"channel_semantics_verified":False,
            "limits":["Reference renderer overrides are not proven native runtime operations","gsys_weight not inferred","no nearest-match promotion"]}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("PARK_UBER_RENDERINFO_SUMMARY "+json.dumps({"materials":len(reports),"render_infos":sum(len(r["render_infos"]) for r in reports),
        "reference_context_candidates":sum(r["context_match_count"] for r in reports)},separators=(",",":")))
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("root","shader","table","out"):a.add_argument("--"+n,type=Path,required=True)
    v=a.parse_args();run(v.root,v.shader,v.table,v.out)
