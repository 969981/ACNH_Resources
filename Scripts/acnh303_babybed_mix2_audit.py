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
    exits=[(p,w) for p,w in words if w&0xfff0000000000000==0xe300000000000000]
    branches=[]
    for p,w in words:
        if w&0xfff0000000000020!=0xe240000000000000:continue
        rel=(w>>20)&0xffffff
        if rel&0x800000:rel-=0x1000000
        target=p+8+rel
        if target>=start and (target-start)%32==0:target+=8
        branches.append({"offset":p,"target":target,"guard":(w>>16)&15,"cc":w&31,"raw":f"{w:016x}"})
    print("BABYBED_LAYOUT_DIAGNOSTIC "+json.dumps({"bytes":len(data),"sha256":sha(data),
        "exits":[{"offset":p,"raw":f"{w:016x}","guard":(w>>16)&15,"cc":w&31} for p,w in exits],
        "last_branches":branches[-12:],"tail":[{"offset":p,"raw":f"{w:016x}"} for p,w in words[-20:]]},separators=(",",":")),flush=True)
    unconditional=[p for p,w in exits if (w>>16)&15==7 and w&31==15]
    require(unconditional,"no unconditional EXIT candidate")
    exit_at=unconditional[-1]
    # A terminal loop can be separated from EXIT by scheduling or padding.
    # Only accept a self-loop with unconditional predicate and condition.
    loops=[x for x in branches if x["offset"]>exit_at and x["target"]==x["offset"] and x["guard"]==7 and x["cc"]==15]
    terminal=loops[0]["offset"] if len(loops)==1 else None
    stop=terminal+8 if terminal is not None else exit_at+8
    require(all(struct.unpack_from("<Q",data,p)[0]>>63==0 for p in range(start,stop,32)),"scheduling words")
    addresses={p for p,w in words if p<stop}
    outside=[x for x in branches if x["offset"]<stop and x["target"] not in addresses]
    # If no loop is established, keep an explicitly bounded prefix, not a full CFG.
    info={"instruction_offset":start,"end_exclusive":stop,"exit_offset":exit_at,
        "terminal_loop_offset":terminal,"trailing_bytes":len(data)-stop,
        "terminal_pair_verified":terminal is not None and not outside,"out_of_prefix_branches":outside,
        "complete_cfg_verified":False}
    print("BABYBED_LAYOUT_PREFIX "+json.dumps(info,separators=(",",":")),flush=True)
    return info

def classify(p,w):
    d=decode_selected_float(p,w)
    if d:return {"offset":p,"kind":"decoded_float","instruction":d,"writes":[d["destination"]] if d["destination"]!=255 else []}
    if (w&0xff0000400000ff00==0xe00000000000ff00 or
        w&0xff00004000000000==0xe000004000000000):
        return {"offset":p,"kind":"ipa","writes":[w&255] if w&255!=255 else [],
                "guard_raw":(w>>16)&15,"indexed":bool(w&(1<<38)),
                "attribute_raw_fields":{"bits20_27":(w>>20)&255,"bits28_37":(w>>28)&1023,
                                        "bits39_46":(w>>39)&255}}
    # TEXS has two encoded destinations; conservatively account for both
    # possible adjacent register pairs, without asserting channel ordering.
    if w&0xf600000000000000==0xd000000000000000:
        bases=(w&255,(w>>28)&255)
        return {"offset":p,"kind":"texs","writes":sorted({r for b in bases if b!=255 for r in (b,b+1) if r<255}),
                "destination_bases":list(bases),"guard_raw":(w>>16)&15,"conservative_pair_width":True}
    if w&0xfff0000000000020==0xe290000000000000:
        return {"offset":p,"kind":"ssy","writes":[],"control_flow":True}
    # Conversion and integer multiply-add forms; restrict the classification
    # to the observed opcodes and retain their unverified arithmetic semantics.
    for value,mask,name in ((0x4cb8000000000000,0xfff8000000000000,"i2f"),
                            (0x5cb0000000000000,0xfff8000000000000,"f2i"),
                            (0x4e00000000000000,0xfe00000000000000,"xmad_cbuf"),
                            (0x5b00000000000000,0xffc0000000000000,"xmad_reg")):
        if w&mask==value:
            return {"offset":p,"kind":name,"writes":[w&255] if w&255!=255 else [],"guard_raw":(w>>16)&15}
    # Pinned gm107.c: classify destination width even when full arithmetic
    # semantics are not yet needed. A b64 constant load writes two registers.
    if w&0xfff8000000000000==0xef90000000000000:
        size=(w>>48)&7;dst=w&255
        if size<=5:
            return {"offset":p,"kind":"constant_load","width_raw":size,
                    "writes":[v for v in range(dst,dst+(2 if size==5 else 1)) if v<255]}
    scalar_specs=((0x3820000000000000,0xfef8000000000000,"imnmx_imm"),
                  (0x5c20000000000000,0xfff8000000000000,"imnmx"),
                  (0x3848000000000000,0xfef8000000000000,"shl_imm"),
                  (0x3828000000000000,0xfef8000000000000,"shr_imm"),
                  (0x5c98000000000000,0xfff8000000000000,"mov_reg"),
                  (0x1c00000000000000,0xfe80000000000000,"iadd32i"),
                  (0x5800000000000000,0xff00000000000000,"fset"))
    for value,mask,name in scalar_specs:
        if w&mask==value:
            return {"offset":p,"kind":name,"writes":[w&255] if w&255!=255 else [],
                    "guard_raw":(w>>16)&15}
    if w&0xfff0000000000000==0x5b60000000000000 or w&0xfef0000000000000==0x3660000000000000:
        return {"offset":p,"kind":"isetp","writes":[]}
    if w&0xfff0000000000000 in (0xe330000000000000,0xe300000000000000):
        return {"offset":p,"kind":"kil" if w>>52==0xe33 else "exit","writes":[],
                "guard_raw":(w>>16)&15,"control_flow":True}
    if w&0xfff8000000000000==0xf0f8000000000000:
        return {"offset":p,"kind":"sync","writes":[],"control_flow":True}
    if w&0xfff0000000000020==0xe240000000000000:
        return {"offset":p,"kind":"bra","writes":[],"control_flow":True}
    if w&0xfff8000000000000==0xf0f0000000000000:
        return {"offset":p,"kind":"depbar","writes":[]}
    if (w&0xfff0000000000000 in (0x5bb0000000000000,0x4bb0000000000000) or
        w&0xfef0000000000000==0x36b0000000000000):
        return {"offset":p,"kind":"fsetp","writes":[]}
    return {"offset":p,"kind":"unknown","opcode_high16":f"{w>>48:04x}","low_byte":w&255}

def mix2_lifetime(data,info,words,sample):
    """Separate linear arithmetic from control metadata, retain conservative barriers."""
    addresses=list(words)
    controls=[]
    for p,x in words.items():
        if not x.get("control_flow"):continue
        w=struct.unpack_from("<Q",data,p)[0]
        row={"offset":p,"kind":x["kind"],"raw":f"{w:016x}","guard_raw":(w>>16)&15}
        if x["kind"] in ("bra","ssy"):
            rel=(w>>20)&0xffffff
            if rel&0x800000:rel-=0x1000000
            target=p+8+rel
            if target>=info["instruction_offset"] and (target-info["instruction_offset"])%32==0:target+=8
            row.update(target=target,target_in_instruction_range=target in words)
        controls.append(row)
    def interval(start,end,reg):
        middle=[x for p,x in words.items() if start<p<end]
        writes=[x for x in middle if reg in x.get("writes",[])]
        unknown=[x for x in middle if x["kind"]=="unknown"]
        ctrl=[x for x in controls if start<x["offset"]<end]
        entries=[x for x in controls if x["kind"]=="bra" and not start<=x["offset"]<end and start<x.get("target",-1)<=end]
        # SSY establishes a reconvergence target, not an immediate branch.
        # Do not ignore SYNC or any possible external branch entering this span.
        straight=not writes and not unknown and not entries and all(x["kind"]=="ssy" and x["target_in_instruction_range"] for x in ctrl)
        return {"start":start,"end":end,"register":reg,"writes":writes,"unknown":unknown,"controls":ctrl,
                "external_direct_branch_entries":entries,"linear_no_write":not writes and not unknown,
                "straight_line_candidate":straight,"full_cfg_verified":False}
    def forward(start,reg):
        reads=[];overwrite=None
        for p,x in words.items():
            if p<=start:continue
            d=x.get("instruction")
            if d and any(v["kind"]=="register" and v["register"]==reg for v in d["operands"]):
                reads.append({"instruction":d,"interval":interval(start,p,reg)})
            if reg in x.get("writes",[]):
                overwrite=x;break
        return {"producer":start,"register":reg,"reads":reads,"first_classified_overwrite":overwrite}
    def backward(reg,end,depth=0):
        if reg==255:return {"register":reg,"zero_register":True}
        prev=[x for p,x in words.items() if p<end and reg in x.get("writes",[])]
        if not prev:return {"register":reg,"consumer":end,"writer_found":False}
        x=prev[-1];d=x.get("instruction")
        row={"writer":x,"interval":interval(x["offset"],end,reg)}
        if depth<2 and d:
            row["inputs"]=[backward(v["register"],x["offset"],depth+1) for v in d["operands"] if v["kind"]=="register"]
        return row
    start=sample["byte_offset"]
    r=forward(start,10);g=forward(start,11)
    centered=forward(3408,11)
    products=[]
    for p in (3848,3864,3896):
        d=words[p].get("instruction")
        require(d and d["mnemonic"]=="fmul" and d["saturate"] and d["operands"][0]["register"]==10,"Mix2 product identity")
        products.append({"instruction":d,"other_operand":backward(d["operands"][1]["register"],p),"output":forward(p,d["destination"])})
    require(words[3408]["instruction"]["mnemonic"]=="fadd_imm20","centered identity")
    report={"sample_r":r,"sample_g":g,"centered_g":centered,"products":products,
        "controls":controls,"full_cfg_verified":False,"physical_semantics_verified":False}
    print("BABYBED_MIX2_LIFETIME "+json.dumps({"sample_r":r,"sample_g":g,"centered_g":centered,
        "products":[{"instruction":x["instruction"],"other_operand_writer":x["other_operand"].get("writer"),"output":x["output"]} for x in products]},separators=(",",":")))
    # Check whether the same X value reaches both FADD and final FFMA.
    chains=[]
    for add,mul,final,x,k,dst in ((3752,3848,3976,8,216,9),(3824,3864,3920,5,208,5),(3856,3896,3952,40,212,42)):
        a=words[add]["instruction"];b=words[mul]["instruction"];c=words[final]["instruction"]
        require(a["mnemonic"]=="fadd" and a["operands"]==[{"kind":"register","register":x},{"kind":"constant_buffer","bank":6,"byte_offset":220}],"add identity")
        require(c["mnemonic"]=="ffma" and c["saturate"] and c["destination"]==dst and c["operands"]==[{"kind":"register","register":x},{"kind":"constant_buffer","bank":6,"byte_offset":k},{"kind":"register","register":b["destination"]}],"ffma identity")
        spans=[interval(add,mul,a["destination"]),interval(add,final,x),interval(mul,final,b["destination"]),interval(start,mul,10)]
        chain={"base_register":x,"add":a,"multiply":b,"combine":c,"intervals":spans,"base_origin":backward(x,add),"result_lifetime":forward(final,dst),"local_candidate":all(v["straight_line_candidate"] for v in spans)}
        chains.append(chain)
    gd=words[4104]["instruction"]
    require(gd["mnemonic"]=="ffma_imm20" and gd["destination"]==20 and gd["saturate"] and gd["operands"]==[{"kind":"register","register":11},{"kind":"float_immediate","bits":"40000000","value":2.0},{"kind":"register","register":38}],"G identity")
    gchain={"center":words[3408]["instruction"],"combine":gd,"base_origin":backward(38,4104),"result_lifetime":forward(4104,20),"intervals":[interval(start,3408,11),interval(3408,4104,11)]}
    report.update(rgb_chains=chains,g_chain=gchain)
    print("BABYBED_MIX2_CHAINS "+json.dumps({"rgb":[{"base_register":c["base_register"],"local_candidate":c["local_candidate"],"base_writer":c["base_origin"].get("writer"),"result_reads":c["result_lifetime"]["reads"],"intervals":c["intervals"]} for c in chains],"g":gchain},separators=(",",":")))
    # Resolve the next local RGB polynomial, checking both operands rather than
    # assuming a register name retains its value through an intervening write.
    downstream=[]
    for c,poly,blend,f0,y,delta,out in ((3920,4008,4072,4040,5,8,49),(3952,4024,4088,4360,42,20,50),(3976,4048,4112,4392,9,2,51)):
        d=words[poly]["instruction"];e=words[blend]["instruction"];f=words[f0]["instruction"]
        require(d["mnemonic"]=="ffma" and d["destination"]==delta and d["negate_c"] and not d["negate_b"] and d["operands"]==[{"kind":"register","register":y}]*3,"polynomial identity")
        require(e["mnemonic"]=="ffma" and e["destination"]==out and not e["negate_b"] and not e["negate_c"] and e["operands"]==[{"kind":"register","register":51},{"kind":"register","register":delta},{"kind":"register","register":y}],"blend identity")
        require(f["mnemonic"]=="fadd" and f["negate_b"] and f["operands"]==[{"kind":"register","register":y},{"kind":"constant_buffer","bank":6,"byte_offset":124}],"F0 subtraction")
        checks=[interval(c,poly,y),interval(c,blend,y),interval(poly,blend,delta),interval(c,f0,y)]
        row={"y_producer":c,"polynomial":d,"blend":e,"f0_subtract":f,"intervals":checks,
             "blend_factor_origin":backward(51,blend),"result_lifetime":forward(blend,out)}
        downstream.append(row)
    # R51 is also the destination of the final blend; check the earlier
    # shared multiplier reaching all three operations before that overwrite.
    factor_writers=[r["blend_factor_origin"].get("writer") for r in downstream]
    factor_same=all(x==factor_writers[0] for x in factor_writers)
    factor_spans=[r["blend_factor_origin"].get("interval") for r in downstream]
    # The G exponential's source is traced separately, including the original
    # exponent input R14 before FMUL with the bank-6 coefficient.
    exp=words[3472]["instruction"];rro=words[3688]["instruction"];ex2=words[3704]["instruction"]
    require(exp["mnemonic"]=="fmul" and exp["operands"]==[{"kind":"register","register":14},{"kind":"constant_buffer","bank":6,"byte_offset":144}],"G exponent input")
    require(rro["mnemonic"]=="rro" and rro["function"]=="ex2" and ex2["mnemonic"]=="mufu" and ex2["function"]=="ex2","G exp2")
    exponent={"multiply":exp,"rro":rro,"exp2":ex2,"input_origin":backward(14,3472),
        "intervals":[interval(3472,3688,38),interval(3688,3704,38),interval(3704,4104,38)]}
    report.update(downstream_rgb=downstream,shared_blend_factor_same_writer=factor_same,
        g_exponential=exponent)
    print("BABYBED_MIX2_DOWNSTREAM "+json.dumps({"rgb":[{"polynomial":r["polynomial"],"blend":r["blend"],
        "f0_subtract":r["f0_subtract"],"local_checks":r["intervals"],"blend_factor_origin":r["blend_factor_origin"],
        "result_reads":r["result_lifetime"]["reads"]} for r in downstream],
        "factor_same_writer":factor_same,"factor_spans":factor_spans,"g_exponential":exponent},separators=(",",":")))
    # Recover exact operands of the edge-factor dot candidate and the shared
    # polynomial coefficient. Do not infer vector meaning from register names.
    dot_end=words[1240]["instruction"]
    require(dot_end["mnemonic"]=="ffma" and dot_end["saturate"] and dot_end["negate_b"] and dot_end["destination"]==22,"edge endpoint")
    acc=backward(2,1240)
    edge_inputs=[backward(reg,1240) for reg in (32,23,2)]
    # Extend the earlier bounded slice without assuming specific offsets.
    def deep_slice(reg,end,depth=0):
        if reg==255:return {"register":reg,"zero_register":True}
        prev=[x for p,x in words.items() if p<end and reg in x.get("writes",[])]
        if not prev:return {"register":reg,"consumer":end,"writer_found":False}
        x=prev[-1];d=x.get("instruction")
        row={"register":reg,"writer":x,"interval":interval(x["offset"],end,reg)}
        if depth<4 and d:
            row["inputs"]=[deep_slice(v["register"],x["offset"],depth+1) for v in d["operands"] if v["kind"]=="register"]
        return row
    edge={"endpoint":dot_end,"inputs":[deep_slice(reg,1240) for reg in (32,23,2)],
          "interval_to_complement":interval(1240,3312,22)}
    factor={"multiply":words[3184]["instruction"],"minmax":words[3256]["instruction"],"clamp":words[3384]["instruction"],
            "input_origin":deep_slice(21,3184),"intervals":[interval(3184,3256,29),interval(3256,3384,51)]}
    # Three upstream color expressions: verify common multiplier and trace
    # actual sample-derived values before binding the local material formula.
    bases=[]
    for p,dest,source,k in ((3664,5,2,224),(3792,40,4,228),(3248,8,8,232)):
        d=words[p]["instruction"]
        require(d["mnemonic"]=="ffma" and d["saturate"] and d["destination"]==dest and d["operands"]==[{"kind":"register","register":9},{"kind":"register","register":source},{"kind":"constant_buffer","bank":6,"byte_offset":k}],"base color identity")
        bases.append({"instruction":d,"multiplier":deep_slice(9,p),"source":deep_slice(source,p)})
    report.update(edge_vector_candidate=edge,shared_factor_input=factor,upstream_color_candidates=bases)
    # Compact log: complete recursive intervals remain in the evidence artifact.
    def compact(x):
        if isinstance(x,list):return [compact(v) for v in x]
        if isinstance(x,dict):
            return {k:compact(v) for k,v in x.items() if k not in ("writes","unknown","external_direct_branch_entries","controls")}
        return x
    print("BABYBED_EDGE_VECTOR "+json.dumps(compact(edge),separators=(",",":")))
    print("BABYBED_SHARED_FACTOR "+json.dumps(compact(factor),separators=(",",":")))
    print("BABYBED_UPSTREAM_COLOR "+json.dumps(compact(bases),separators=(",",":")))
    # Trace the six observed R20 consumers separately. Linear lifetime is
    # evidence, not proof that a predicated instruction executes on every path.
    uses=[]
    for pos,dst,other,base in ((6512,50,11,50),(6552,49,27,49),(6680,51,21,51),
                               (9520,11,6,None),(9528,10,10,None),(9544,9,9,None)):
        d=words[pos]["instruction"]
        expected=[{"kind":"register","register":20},{"kind":"register","register":other}]
        if base is not None:expected.append({"kind":"register","register":base})
        require(d["destination"]==dst and d["operands"]==expected and
                d["mnemonic"]==("ffma" if base is not None else "fmul") and
                d["saturate"]==(base is not None),"edge consumer identity")
        row={"instruction":d,"edge_interval":interval(4104,pos,20),
             "other_origin":deep_slice(other,pos),"result_lifetime":forward(pos,dst)}
        if base is not None:row["accumulator_origin"]=deep_slice(base,pos)
        uses.append(row)
    report["edge_downstream_consumers"]=uses
    print("BABYBED_EDGE_DOWNSTREAM "+json.dumps([{
        "instruction":v["instruction"],"edge_interval":v["edge_interval"],
        "other_writer":v["other_origin"].get("writer"),
        "accumulator_writer":v.get("accumulator_origin",{}).get("writer"),
        "result_reads":[{"instruction":z["instruction"],"local_candidate":z["interval"]["straight_line_candidate"]} for z in v["result_lifetime"]["reads"]],
        "next_overwrite":v["result_lifetime"]["first_classified_overwrite"]
        } for v in uses],separators=(",",":")))
    # Follow the second edge-dependent group to its shared material coefficient.
    terminal=[]
    for producer,reg,multiply in ((9520,11,9584),(9528,10,9616),(9544,9,9608)):
        d=words[multiply]["instruction"]
        require(d["mnemonic"]=="fmul" and d["operands"]==[{"kind":"register","register":reg},{"kind":"constant_buffer","bank":6,"byte_offset":164}],"edge terminal multiply")
        terminal.append({"instruction":d,"edge_product_interval":interval(producer,multiply,reg),
                         "result_lifetime":forward(multiply,d["destination"])})
    tail=[{"offset":pos,"kind":x["kind"],"writes":x.get("writes",[]),
           "instruction":x.get("instruction")} for pos,x in words.items() if pos>=9960]
    output_candidates=[{"register":reg,"origin":deep_slice(reg,info["exit_offset"])}
                       for reg in range(4)]
    report["edge_terminal_products"]=terminal
    report["fragment_tail"]={"instructions":tail,"low_register_candidates":output_candidates,
                             "output_abi_verified":False}
    # Verify the three final edge-dependent interpolations against the
    # actual latest definitions of the two base-color inputs. Keep the
    # final post-addition separate; no output ABI is assumed.
    def reg(r):return {"kind":"register","register":r}
    def cb(o):return {"kind":"constant_buffer","bank":6,"byte_offset":o}
    final=[]
    for base,delta,coeffblend,post,br,pr,dr,dst,edgeprod,edgeReg,coff,subtract in (
        (10200,10264,10328,10384,1,8,0,0,9648,13,432,10136),
        (10224,10288,10352,10392,2,11,11,1,9672,11,436,10160),
        (10248,10312,10376,10408,7,10,10,2,9680,10,440,10184)):
        b=words[base]["instruction"];d=words[delta]["instruction"];f=words[coeffblend]["instruction"];z=words[post]["instruction"]
        require(b["mnemonic"]=="ffma" and b["destination"]==br and b["operands"][1]==cb(448),"tail uniform blend")
        require(d["mnemonic"]=="fadd" and d["destination"]==dr and d["negate_a"] and not d["negate_b"] and d["operands"]==[reg(br),reg(pr)],"tail difference")
        require(f["mnemonic"]=="ffma" and f["destination"]==dst and f["operands"]==[reg(dr),reg(13),reg(br)],"tail interpolate")
        require(z["mnemonic"]=="ffma" and z["destination"]==dst and z["operands"]==[reg(3+dst),reg(6),reg(dst)],"tail post add")
        sub=words[subtract]["instruction"]
        require(sub["mnemonic"]=="fadd" and sub["negate_a"] and sub["operands"][1]==cb(coff),"tail constant color")
        sr=sub["destination"];old=sub["operands"][0]["register"]
        require(b["operands"]==[reg(sr),cb(448),reg(old)],"tail base interpolation identity")
        checks=[interval(subtract,base,sr),interval(subtract,base,old),interval(base,delta,br),interval(base,coeffblend,br),interval(delta,coeffblend,dr),interval(coeffblend,post,dst)]
        final.append({"base_subtract":sub,"base_interpolation":b,"difference":d,"interpolation":f,"post_add":z,
            "intervals":checks,"edge_alternative_origin":backward(pr,delta),"coefficient_origin":backward(13,coeffblend),
            "last_add_origins":[backward(3+dst,post),backward(6,post)],"local_candidate":all(x["straight_line_candidate"] for x in checks)})
    alpha=words[10416]["instruction"]
    require(alpha["mnemonic"]=="mov" and alpha["destination"]==3 and alpha["operands"]==[cb(464)],"final R3 constant")
    report["fragment_tail"]["final_rgb_chains"]=final
    report["fragment_tail"]["final_r3"]=alpha
    print("BABYBED_FINAL_RGB "+json.dumps([{"base":x["base_interpolation"],"difference":x["difference"],"interpolation":x["interpolation"],"post_add":x["post_add"],"local_candidate":x["local_candidate"],"edge_alternative_writer":x["edge_alternative_origin"].get("writer"),"coefficient_writer":x["coefficient_origin"].get("writer"),"last_add_writers":[v.get("writer") for v in x["last_add_origins"]]} for x in final],separators=(",",":")))
    print("BABYBED_FINAL_R3 "+json.dumps(alpha,separators=(",",":")))
    print("BABYBED_EDGE_TERMINAL "+json.dumps(compact(terminal),separators=(",",":")))
    print("BABYBED_FRAGMENT_TAIL "+json.dumps(tail,separators=(",",":")))
    print("BABYBED_MIX2_CONTROL "+json.dumps(controls,separators=(",",":")))
    return report

def run(native,evidence,out,material_links=None):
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
                    "intervening_unknown_or_control":[p for p,x in words.items() if last and last[0]<p<offset and (x["kind"]=="unknown" or x.get("control_flow",False))]})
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
                    if x["kind"]=="unknown" or x.get("control_flow",False):barriers.append(p)
                consumers.append({"component":c["component"],"register":reg,"reads":reads,"first_classified_overwrite":overwrite})
            traces.append({"sample":s,"coordinate_candidates":coords,"consumer_candidates":consumers})
        unknown=[{"offset":p,**x} for p,x in words.items() if x["kind"]=="unknown"]
        print("BABYBED_OPCODE_COVERAGE "+json.dumps({"program":t["program_index"],"instructions":len(words),"unknown":unknown},separators=(",",":")))
        row={"program":t["program_index"],"variation":t["variation_index"],"materials":t["materials"],"fragment_sha256":sha(data),"layout":info,
             "texture_sites":bindings,"mix2_traces":traces,"native_runtime_verified":False}
        if row["program"]==5712:
            require(len(mix2)==1,"Mix2 sample count")
            row["mix2_lifetime"]=mix2_lifetime(data,info,words,mix2[0])
        results.append(row)
        print("BABYBED_FRAGMENT_SITES "+json.dumps({"program":row["program"],"sites":[{"offset":s["byte_offset"],"mask":s["component_mask"],"slot":s["reference_slot"],"sampler":s["archive_sampler"],"reflection":s["reflection_names"]} for s in bindings]},separators=(",",":")))
        for trace in traces:print("BABYBED_MIX2_TRACE "+json.dumps(trace,separators=(",",":")))
    require({r["program"] for r in results}=={2976,5712},"program coverage")
    report={"schema":"acnh303-babybed-mix2-evidence-v1","programs":results,"native_runtime_verified":False,"production_render_enabled":False}
    if material_links is not None:
        links=json.loads(material_links.read_text())
        # Preserve raw offsets and source bytes; bank 6 mapping is a candidate.
        fabric=next(x for x in links if x["material"]=="mReFabric")
        params=[]
        for x in fabric["parameter_links"]:
            off=x.get("reference_renderer_offset_candidate")
            if off is None or not x.get("direct_float_copy_candidate"):continue
            raw=bytes.fromhex(x["raw_hex"])
            if len(raw)%4:continue
            for n,v in enumerate(struct.unpack("<"+"f"*(len(raw)//4),raw)):
                if off+n*4 in (124,144,156,164,208,212,216,220,224,228,232,432,436,440,448,464):
                    params.append({"parameter":x["name"],"component":n,"offset":off+n*4,"value":v,"raw_hex":raw[n*4:n*4+4].hex()})
        require(sorted(x["offset"] for x in params)==[124,144,156,164,208,212,216,220,224,228,232,432,436,440,448,464],"Mix2 uniform offset coverage")
        report["mix2_uniform_candidates"]=[x for x in params if x["offset"] in (124,144,208,212,216,220,224,228,232)]
        report["mix2_edge_uniform_candidates"]=[x for x in params if x["offset"] in (156,164)]
        report["mix2_tail_uniform_candidates"]=[x for x in params if x["offset"] in (432,436,440,448,464)]
        print("BABYBED_MIX2_UNIFORMS "+json.dumps({"params":params,"hardware_bank_mapping_verified":False},separators=(",",":")))
    (out/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    require(any(r["program"]==5712 and r["mix2_traces"] for r in results),"no direct TEXS Mix2 candidate")
    require(all(not r["layout"]["out_of_prefix_branches"] for r in results),"direct branch escapes bounded prefix")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("native","evidence","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument('--material-links',type=Path)
    a=p.parse_args();run(a.native,a.evidence,a.out,a.material_links)
