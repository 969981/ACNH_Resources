#!/usr/bin/env python3
"""Audit shape-selected Maxwell fragment texture sampling; no shader equivalence claim."""
import argparse,hashlib,json,struct
from pathlib import Path
from acnh303_park_uber_maxwell_disassembly import texture_sites,decode_selected_float

def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def layout(data):
    require(len(data)>=0x100 and len(data)%8==0 and struct.unpack_from("<I",data)[0]==0x12345678,"NVN header")
    start=0x80
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(start,len(data),8) if (p-start)%32]
    ends=[(a,b) for (a,x),(b,y) in zip(words,words[1:]) if x==0xe30000000007000f and y==0xe2400fffff87000f]
    require(len(ends)==1,"unique EXIT / terminal loop "+str(ends))
    stop=ends[0][1]+8
    require(all(struct.unpack_from("<Q",data,p)[0]>>63==0 for p in range(start,stop,32)),"scheduling words")
    return {"instruction_offset":start,"end_exclusive":stop,"exit_offset":ends[0][0],"terminal_loop_offset":ends[0][1],"trailing_bytes":len(data)-stop}
def classify(p,w):
    d=decode_selected_float(p,w)
    if d:return {"kind":"decoded","writes":[d["destination"]],"instruction":d}
    if w&0xf600000000000000==0xd000000000000000:
        return {"kind":"texs","writes":sorted({r for b in (w&255,(w>>28)&255) if b!=255 for r in (b,b+1) if r<255})}
    if w&0xff0000400000ff00==0xe00000000000ff00 or w&0xff00004000000000==0xe000004000000000:
        return {"kind":"ipa","writes":[w&255],"attribute_raw":{"bits20_27":(w>>20)&255,"bits28_37":(w>>28)&1023},"guard_raw":(w>>16)&15}
    if w&0xfff0000000000000 in (0xe240000000000000,0xe290000000000000,0xe300000000000000,0xe330000000000000):
        return {"kind":"control","writes":[]}
    return {"kind":"unknown","writes":[],"opcode_high16":hex(w>>48)}
def run(native,evidence,out):
    out.mkdir(parents=True,exist_ok=False)
    m=json.loads(evidence.read_text());require(m["schema"]=="acnh303-babybed-fragment-targets-v1","schema")
    results=[]
    for t in m["targets"]:
        data=(native/t["file"]).read_bytes()
        require(sha(data)==t["shader"]["fragment"]["bytecode_sha256"],"fragment hash")
        info=layout(data);sites=texture_sites(data,info)
        words={p:classify(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8) if (p-info["instruction_offset"])%32}
        archive={x["fragment"]:x["name"] for x in t["shader"]["sampler_locations"] if x["fragment"]>=0}
        reflected={}
        for x in t["shader"]["fragment_reflection"]["samplers"]:
            reflected.setdefault(x["slot"],[]).append(x["name"])
        bindings=[]
        for s in sites:
            h=s["texture_handle_immediate"];slot=(h-8)//2 if h>=8 and (h-8)%2==0 else None
            s.update(reference_slot=slot,archive_sampler=archive.get(slot),reflection_names=reflected.get(slot,[]))
            bindings.append(s)
        mix2=[s for s in bindings if s["archive_sampler"]=="_ex0" and s["reference_slot"]==5]
        traces=[]
        for s in mix2:
            offset=s["byte_offset"];coords=[]
            for reg in (s["source0_raw"],s["source1_raw"]):
                prior=[(p,x) for p,x in words.items() if p<offset and reg in x["writes"]]
                last=prior[-1] if prior else None
                coords.append({"register":reg,"latest_classified_writer":last,
                    "intervening_unknown_or_control":[p for p,x in words.items() if last and last[0]<p<offset and x["kind"] in ("unknown","control")]})
            consumers=[]
            for c in s["candidate_component_registers"]:
                reg=c["register"];barriers=[];reads=[];overwrite=None
                if reg is None:continue
                for p,x in words.items():
                    if p<=offset:continue
                    d=x.get("instruction")
                    if d and any(v["kind"]=="register" and v["register"]==reg for v in d["operands"]):
                        reads.append({"instruction":d,"local_no_unknown_or_control":not barriers,"barriers":barriers.copy()})
                    if reg in x["writes"]:
                        overwrite={"offset":p,**x};break
                    if x["kind"] in ("unknown","control"):barriers.append(p)
                consumers.append({"component":c["component"],"register":reg,"reads":reads,"first_classified_overwrite":overwrite})
            traces.append({"sample":s,"coordinate_candidates":coords,"consumer_candidates":consumers})
        row={"program":t["program_index"],"variation":t["variation_index"],"materials":t["materials"],"fragment_sha256":sha(data),"layout":info,
             "texture_sites":bindings,"mix2_traces":traces,"native_runtime_verified":False}
        results.append(row)
        print("BABYBED_FRAGMENT_SITES "+json.dumps({"program":row["program"],"sites":[{"offset":s["byte_offset"],"mask":s["component_mask"],"slot":s["reference_slot"],"sampler":s["archive_sampler"],"reflection":s["reflection_names"]} for s in bindings]},separators=(",",":")))
        for trace in traces:print("BABYBED_MIX2_TRACE "+json.dumps(trace,separators=(",",":")))
    require({r["program"] for r in results}=={2976,5712},"program coverage")
    report={"schema":"acnh303-babybed-mix2-evidence-v1","programs":results,"native_runtime_verified":False,"production_render_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    require(any(r["program"]==5712 and r["mix2_traces"] for r in results),"no direct TEXS Mix2 candidate")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("native","evidence","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();run(a.native,a.evidence,a.out)
