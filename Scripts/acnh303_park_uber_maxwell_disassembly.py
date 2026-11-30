#!/usr/bin/env python3
"""Hash-checked Maxwell fragment disassembly; no inferred channel semantics."""
import argparse, collections, hashlib, json, re, struct, subprocess
from pathlib import Path

ENVYTOOLS_COMMIT = "f102b82381f3f11cee113d16374c87091db039d9"
EXPECTED = {
    1312: (480, "76c45781b786cf14fb8572292dd306dce6069ffb8806a19d7a09359ac6de4af3", "6ad6a781f44ab0372981c3a4a601c7f5c358468474ca306395db91e15fd96520"),
    3568: (1784, "7ce9c75a89b5d4cd3a1e847f753d74d4ea230011a8e5893e357ffa65866c87ee", "aa7dc51515ef0722b3e3fba466d3c43ecf5b70aac41e212e9af6bd20ee35aea6"),
}
def sha(data): return hashlib.sha256(data).hexdigest()
def require(condition, message):
    if not condition: raise ValueError(message)

def layout(data):
    # NVN graphics header (0x30), SPH (0x50), followed by Maxwell groups.
    # The magic and terminal loop are independent checks, not a blind slice.
    require(len(data) == 9472, "unexpected fragment bytecode size")
    require(struct.unpack_from("<I", data)[0] == 0x12345678, "NVN graphics magic mismatch")
    start = 0x80
    words = [struct.unpack_from("<Q", data, p)[0] for p in range(start, len(data), 8)]
    instructions = [(start+i*8, w) for i,w in enumerate(words) if i%4]
    exact_exit = 0xe30000000007000f
    exact_loop = 0xe2400fffff87000f
    ends = [(a,b) for (a,x),(b,y) in zip(instructions,instructions[1:]) if x==exact_exit and y==exact_loop]
    require(len(ends)==1, "unique unconditional EXIT / BRA-to-self pair not established: "+str(ends))
    exit_at, loop_at = ends[0]
    stop = loop_at+8
    used = words[:(stop-start)//8]
    require(all((w>>63)==0 for i,w in enumerate(used) if i%4==0), "invalid scheduling word")
    return {"header_bytes":start,"sph_offset":0x30,"instruction_offset":start,
            "exit_offset":exit_at,"terminal_loop_offset":loop_at,"end_exclusive":stop,
            "scheduling_words":sum(i%4==0 for i in range(len(used))),
            "instruction_words_including_terminal":sum(i%4!=0 for i in range(len(used))),
            "trailing_bytes_uninterpreted":len(data)-stop}

def texture_sites(data, info):
    """Independent TEXS decoding from pinned gm107.c, not sampler-slot inference."""
    rows=[]
    one=("r","g","b","a","rg","ra","ga","ba")
    two=("rgb","rga","rba","gba","rgba")
    for p in range(info["instruction_offset"],info["end_exclusive"],8):
        if (p-info["instruction_offset"])%32==0: continue
        w=struct.unpack_from("<Q",data,p)[0]
        if w & 0xf600000000000000 != 0xd000000000000000: continue
        dst0=w&255
        dst1=(w>>28)&255
        selector=(w>>50)&7
        channels=one[selector] if dst1==255 else (two[selector] if selector<len(two) else None)
        require(channels is not None,"unrecognized TEXS channel mask")
        # TEXS writes first pair to dst0, second pair to dst1 (candidate;
        # do not promote to a native register mapping until independently verified).
        candidate=[]
        for i,ch in enumerate(channels):
            base=dst0 if i<2 else dst1
            reg=base+(i%2)
            candidate.append({"component":ch,"register":reg if base!=255 and reg<255 else None})
        rows.append({"byte_offset":p,"instruction_offset":p-info["instruction_offset"],
            "texture_handle_immediate":(w>>36)&0x1fff,"component_mask":channels,
            "destination0_raw":dst0,"destination1_raw":dst1,
            "source0_raw":(w>>8)&255,"source1_raw":(w>>20)&255,
            "predicate_raw":(w>>16)&15,"texture_mode_raw":(w>>53)&15,
            "candidate_component_registers":candidate})
    return rows

def texture_neighborhood(data,info,sites):
    """Bounded raw register-field coincidences, NOT def-use or liveness proof."""
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32!=0]
    positions={p:i for i,(p,w) in enumerate(words)}
    for s in sites:
        regs={x["register"] for x in s["candidate_component_registers"] if x["register"] is not None}
        matches=[]
        for p,w in words[positions[s["byte_offset"]]+1:positions[s["byte_offset"]]+13]:
            fields={str(k):(w>>k)&255 for k in (0,8,20,39)}
            hits={k:v for k,v in fields.items() if v in regs}
            if hits:matches.append({"offset":p,"raw_matching_fields":hits})
        s["next_12_instruction_field_coincidences"]=matches
    return sites

def handle_bindings(target,sites):
    """Cross-check reference NVN combined texture layout against native tables."""
    expected_masks={
        "mReBody":{"mReBody_Alb":"rgb","mReBody_Nrm":"rg","mReBody_Mix":"rgb","mReBody_OP":"a"},
        "mLight":{"mLight_Alb":"rgb","mLight_Nrm":"rg","mLight_Mix":"rga","mLight_Emi":"rgb"},
    }[target["material"]]
    archive={x["fragment"]:x["name"] for x in target["shader"]["sampler_locations"] if x["fragment"]>=0}
    reflection=target["shader"]["fragment_reflection"]
    require(reflection is not None,"missing fragment reflection")
    reflected=collections.defaultdict(list)
    for x in reflection["samplers"]:
        if isinstance(x["slot"],int):reflected[x["slot"]].append(x["name"])
    rows=[]
    for s in sites:
        h=s["texture_handle_immediate"]
        require(h>=8 and (h-8)%2==0,"noncombined handle candidate")
        slot=(h-8)//2
        links=[x for x in target["material_sampler_links"] if x["fragment"]==slot]
        require(len(links)<=1,"ambiguous material slot")
        row={"offset":s["byte_offset"],"handle_word_index":h,"driver_cbuf_byte_offset":h*4,
             "reference_fragment_slot":slot,"archive_sampler_name":archive.get(slot),
             "reflection_names_at_slot":reflected.get(slot,[]),"mask":s["component_mask"],
             "material_texture":links[0]["texture"] if links else None,
             "candidate_component_registers":s["candidate_component_registers"]}
        if links:
            require(archive.get(slot)==links[0]["shader_sampler"],"archive sampler table mismatch")
            require(expected_masks[row["material_texture"]]==row["mask"],"material sampling mask mismatch")
        rows.append(row)
    material_rows=[r for r in rows if r["material_texture"]]
    require(len(material_rows)==4 and {r["material_texture"] for r in material_rows}==set(expected_masks),"missing material texture")
    return {"reference_formula":"handle word index = 8 + 2 * fragment slot; c2 byte offset = 0x20 + 8 * slot",
            "reference_url":"https://github.com/seedds/nxnative/blob/main/dm/gfx/README.md",
            "material_slots_matched":len(material_rows),"material_rows":material_rows,
            "all_sites":rows,"all_archive_slot_names_present":all(r["archive_sampler_name"] is not None for r in rows),
            "native_runtime_verified":False}

def predicate_candidates(data,info,bindings):
    """Decode actual FSETP and KIL operand fields without claiming a CFG/SSA proof."""
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32!=0]
    comparisons=[]; kills=[]
    for p,w in words:
        form=None
        if w&0xfff0000000000000==0x5bb0000000000000:form="register"
        elif w&0xfff0000000000000==0x4bb0000000000000:form="constant_buffer"
        elif w&0xfef0000000000000==0x36b0000000000000:form="float_immediate"
        if form:
            row={"offset":p,"form":form,"predicate_destinations":[(w>>3)&7,w&7],
                 "guard_predicate_raw":(w>>16)&15,"predicate_input_raw":(w>>39)&15,
                 "source_register":(w>>8)&255}
            if form=="register":row["source2_register"]=(w>>20)&255
            elif form=="constant_buffer":
                row["constant_bank"]=(w>>34)&31
                row["constant_byte_offset"]=((w>>20)&0x3fff)*4
            else:
                bits=(((w>>20)&0x7ffff)|(((w>>56)&1)<<19))<<12
                row["immediate_ieee754_bits"]=f"{bits:08x}"
                value=struct.unpack("<f",struct.pack("<I",bits))[0]
                if value==value and abs(value)!=float("inf"):row["immediate_float"]=value
            comparisons.append(row)
        if w&0xfff0000000000000==0xe330000000000000:
            guard=(w>>16)&15
            earlier=[x for x in comparisons if (guard&7) in x["predicate_destinations"] and guard&7!=7]
            kills.append({"offset":p,"guard_predicate_raw":guard,
                          "nearest_earlier_fsetp_writing_predicate_candidate":earlier[-1] if earlier else None})
    op=[r for r in bindings["material_rows"] if r["material_texture"]=="mReBody_OP"]
    if op:
        regs={x["register"] for x in op[0]["candidate_component_registers"]}
        for k in kills:
            c=k["nearest_earlier_fsetp_writing_predicate_candidate"]
            k["comparison_reads_candidate_op_register"]=bool(c and (c["source_register"] in regs or c.get("source2_register") in regs))
    return {"fsetp_sites":comparisons,"kil_sites":kills,"cfg_verified":False,"predicate_reaching_definition_verified":False,"op_alpha_formula_verified":False}

def branch_audit(data,info,predicates):
    """Direct BRA edges and KIL entry guards; no inference of indirect control flow."""
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32!=0]
    addresses={p for p,w in words}
    start=info["instruction_offset"]
    compares={x["offset"]:x for x in predicates["fsetp_sites"]}
    conditions=("false","lt","eq","le","gt","ne","ge","num","nan","ltu","equ","leu","gtu","neu","geu","true")
    for p,w in words:
        if p in compares:
            compares[p]["comparison"]=conditions[(w>>48)&15]
            compares[p]["boolean_operation"]=("and","or","xor","reserved")[(w>>45)&3]
    branches=[]
    for p,w in words:
        if w&0xfff0000000000020!=0xe240000000000000:continue
        rel=(w>>20)&0xffffff
        if rel&0x800000:rel-=0x1000000
        target=p+8+rel
        resolved=target+8 if target in range(start,info["end_exclusive"],32) else target
        require(resolved in addresses,"direct branch target outside instruction range")
        guard=(w>>16)&15
        candidates=[x for x in compares.values() if x["offset"]<p and (guard&7) in x["predicate_destinations"] and guard&7!=7]
        branches.append({"offset":p,"target_raw":target,"target_instruction":resolved,
                         "guard_raw":guard,"condition_code_raw":w&31,
                         "nearest_fsetp_candidate":candidates[-1] if candidates else None})
    leaders={words[0][0]}
    leaders.update(x["target_instruction"] for x in branches)
    for i,(p,w) in enumerate(words[:-1]):
        if w&0xfff0000000000000 in (0xe240000000000000,0xe330000000000000,0xe300000000000000):
            leaders.add(words[i+1][0])
    leaders=sorted(leaders)
    blocks=[]
    for i,b in enumerate(leaders):
        end=leaders[i+1] if i+1<len(leaders) else info["end_exclusive"]
        seq=[p for p,w in words if b<=p<end]
        if seq:blocks.append({"start":b,"last":seq[-1],"end_exclusive":end})
    kills=[]
    for k in predicates["kil_sites"]:
        block=next(b for b in blocks if b["start"]<=k["offset"]<b["end_exclusive"])
        previous=[b for b in blocks if b["end_exclusive"]==block["start"]]
        incoming=[x for x in branches if x["target_instruction"]==block["start"]]
        fallthrough=[x for x in branches if previous and x["offset"]==previous[0]["last"]]
        kills.append({"kill_offset":k["offset"],"block":block,"direct_branch_entries":incoming,
                      "previous_block_branch":fallthrough,
                      "fallthrough_guard_is_inverse_only_if_branch_cc_true":True})
    return {"direct_branches":branches,"basic_block_candidates":blocks,"kill_block_candidates":kills,
            "indirect_and_reconvergence_edges_verified":False,"complete_cfg_verified":False}

def material_uniform_audit(data,info,target,evidence_dir):
    """Report cbuf loads for a bounded set of independently decoded opcodes.

    BFSHA uniform slot and hardware cbuf bank are kept separate. Candidate
    offsets follow the reference renderer's DataOffset-1 convention.
    """
    blocks=json.loads((evidence_dir/"material-links.json").read_text("utf-8"))
    material=next(b for b in blocks if b["material"]==target["material"])
    locations=target["shader"]["uniform_locations"]
    reflection=target["shader"]["fragment_reflection"]["uniform_buffers"]
    matching=[x for x in locations if x["name"]==material["material_block"]]
    require(len(matching)==1,"material block location missing")
    slot=matching[0]["fragment"]
    params=[]
    keywords=("normal","roughness","metal","occlusion","emission","alpha","opacity","specular","ao_")
    for p in material["parameter_links"]:
        if p["direct_float_copy_candidate"] and any(k in p["name"] for k in keywords):
            raw=bytes.fromhex(p["raw_hex"])
            if len(raw)!=p["source_size"]:continue
            values=list(struct.unpack("<"+"f"*(len(raw)//4),raw))
            if not all(v==v and abs(v)!=float("inf") for v in values):continue
            params.append({"name":p["name"],"offset_candidate":p["reference_renderer_offset_candidate"],"float_values":values})
    # gm107.c: C34_RZ_O14_20, except FFMA 0x5180 uses the same field
    # as its third input. All offsets are signed 14-bit words.
    specs=((0x4c98000000000000,0xfff8000000000000,"mov"),
           (0x4c68000000000000,0xfff8000000000000,"fmul"),
           (0x4c58000000000000,0xfff8000000000000,"fadd"),
           (0x4bb0000000000000,0xfff0000000000000,"fsetp"),
           (0x4980000000000000,0xff80000000000000,"ffma"),
           (0x5180000000000000,0xff80000000000000,"ffma"))
    groups=collections.Counter();sites=[]
    for off in range(info["instruction_offset"],info["end_exclusive"],8):
        if (off-info["instruction_offset"])%32==0:continue
        w=struct.unpack_from("<Q",data,off)[0]
        opcode=next((n for v,m,n in specs if w&m==v),None)
        if not opcode:continue
        bank=(w>>34)&31
        word=(w>>20)&0x3fff
        if word&0x2000:word-=0x4000
        offset=word*4
        groups[(bank,offset)]+=1
        candidates=[{"name":p["name"],"component":(offset-p["offset_candidate"])//4}
                    for p in params if p["offset_candidate"]<=offset<p["offset_candidate"]+4*len(p["float_values"])]
        if candidates:
            sites.append({"instruction_offset":off,"mnemonic":opcode,"bank":bank,"byte_offset":offset,
                          "bank_minus_bfsha_slot":bank-slot,"offset_matched_parameters":candidates})
    return {"material_block":material["material_block"],"material_block_size":material["material_block_size"],
            "bfsha_fragment_slot":slot,"fragment_uniform_reflection":reflection,
            "active_bfsha_uniform_locations":[x for x in locations if x["fragment"]>=0],
            "parameter_values_and_reference_offsets":params,
            "decoded_opcode_count":sum(groups.values()),"cbuf_access_groups":[{"bank":b,"byte_offset":o,"count":n} for (b,o),n in sorted(groups.items())],
            "offset_matched_sites":sites,"hardware_bank_mapping_verified":False,
            "parameter_arithmetic_verified":False,"coverage":"six opcode forms only; not full constant-buffer access coverage"}

def alpha_register_window(data,info):
    """Bounded raw field inventory; fields are not assumed to be operands."""
    result=[]
    for p in range(0xB8,0x371,8):
        if (p-info["instruction_offset"])%32==0:continue
        word=struct.unpack_from("<Q",data,p)[0]
        fields={str(bit):(word>>bit)&255 for bit in (0,8,20,39)}
        hits={k:v for k,v in fields.items() if v in (7,10)}
        if hits:
            result.append({"offset":p,"opcode_high16":f"{word>>48:04x}",
                           "guard_raw":(word>>16)&15,"register_field_candidates":fields,"hits":hits})
    # Pinned envytools gm107.c: register FADD opcode and source modifiers.
    w=struct.unpack_from("<Q",data,0x350)[0]
    require(w&0xfff8000000000000==0x5c58000000000000,"expected FADD")
    fadd={"offset":0x350,"mnemonic":"fadd","destination":w&255,"source_a":(w>>8)&255,
          "source_b":(w>>20)&255,"guard_raw":(w>>16)&15,
          "saturate":bool(w&(1<<50)),"negate_a":bool(w&(1<<48)),
          "absolute_a":bool(w&(1<<46)),"negate_b":bool(w&(1<<45)),
          "absolute_b":bool(w&(1<<49)),"flush_to_zero":bool(w&(1<<44))}
    require((fadd["destination"],fadd["source_a"],fadd["source_b"],fadd["guard_raw"])==(10,7,255,7),"FADD operands")
    # Check each instruction from the producer through the compare; no raw-field
    # match is treated as a decoded write without an opcode-specific rule.
    between=[]
    for p in range(0x358,0x370,8):
        if (p-info["instruction_offset"])%32==0:continue
        q=struct.unpack_from("<Q",data,p)[0]
        between.append({"offset":p,"opcode_high16":f"{q>>48:04x}","low_byte":q&255})
    return {"start":0xB8,"end_inclusive":0x370,"rows":result,"decoded_fadd":fadd,
            "instructions_between_fadd_and_fsetp":between,
            "operand_roles_verified_for_fadd":True,"complete_reaching_definition_verified":False}

def emission_ffma_audit(data,info):
    """Decode bounded cbuf FFMA forms using pinned gm107.c; no inferred RGB mapping."""
    rows=[]
    for p in (0x2248,0x2250,0x2258):
        require((p-info["instruction_offset"])%32!=0,"emission offset is scheduling word")
        w=struct.unpack_from("<Q",data,p)[0]
        form=w&0xff80000000000000
        require(form in (0x4980000000000000,0x5180000000000000),"expected cbuf FFMA")
        bank=(w>>34)&31;word=(w>>20)&0x3fff
        if word&0x2000:word-=0x4000
        require((bank,word*4)==(6,140),"unexpected emission parameter candidate")
        register=(w>>39)&255
        constant={"kind":"constant_buffer","bank":bank,"byte_offset":word*4}
        reg={"kind":"register","register":register}
        rows.append({"offset":p,"mnemonic":"ffma","destination":w&255,"source_a":(w>>8)&255,
                     "source_b":constant if form==0x4980000000000000 else reg,
                     "source_c":reg if form==0x4980000000000000 else constant,
                     "negate_b":bool(w&(1<<48)),"negate_c":bool(w&(1<<49)),
                     "saturate":bool(w&(1<<50)),"guard_raw":(w>>16)&15})
    return {"rows":rows,"offset_matched_parameter":"material_emission_intensity",
            "source_parameter_value":2.0,"hardware_bank_mapping_verified":False,
            "emission_channel_reaching_definitions_verified":False}

def material_register_neighborhoods(data,info,bindings,program):
    """Bounded register field inventory, not a reaching-definition solver."""
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32]
    def fields(w):return {str(bit):(w>>bit)&255 for bit in (0,8,20,39)}
    def row(p,w):return {"offset":p,"opcode_high16":f"{w>>48:04x}","guard_raw":(w>>16)&15,"raw_fields":fields(w)}
    normal=next(x for x in bindings["material_rows"] if x["material_texture"].endswith("_Nrm"))
    normal_regs={x["register"] for x in normal["candidate_component_registers"]}
    after=[(p,w) for p,w in words if p>normal["offset"]][:48]
    result={"normal":{"sample_offset":normal["offset"],"sample_registers":sorted(normal_regs),
                      "first_48_field_hits":[row(p,w) for p,w in after if normal_regs.intersection(fields(w).values())],
                      "operand_roles_verified":False}}
    if program==3568:
        emi=next(x for x in bindings["material_rows"] if x["material_texture"].endswith("_Emi"))
        registers=sorted({0,1,2,6,7,18}|{x["register"] for x in emi["candidate_component_registers"]})
        before=[(p,w) for p,w in words if emi["offset"]<p<0x2248]
        result["emission"]={"sample_offset":emi["offset"],"sample_components":emi["candidate_component_registers"],
          "ffma_input_registers":registers,"last_low_byte_hits":{str(reg):[row(p,w) for p,w in before if (w&255)==reg][-6:] for reg in registers},
          "low_byte_is_not_always_a_destination":True,"reaching_definitions_verified":False}
    return result

def decode_selected_float(p,w):
    """Opcode-specific operands from pinned envytools gm107.c."""
    k=w&0xfff8000000000000;f=w&0xff80000000000000
    reg=lambda n:{"kind":"register","register":n}
    word=(w>>20)&0x3fff
    if word&0x2000:word-=0x4000
    cb={"kind":"constant_buffer","bank":(w>>34)&31,"byte_offset":word*4}
    a,b,c=reg((w>>8)&255),reg((w>>20)&255),reg((w>>39)&255)
    row={"offset":p,"destination":w&255,"guard_raw":(w>>16)&15,"saturate":bool(w&(1<<50))}
    if w&0xfff0000000000000==0x0100000000000000:
        bits=(w>>20)&0xffffffff
        value=struct.unpack("<f",struct.pack("<I",bits))[0]
        row.update(mnemonic="mov32i",operands=[{"kind":"immediate32","bits":f"{bits:08x}",
                   "float_value_candidate":value if value==value and abs(value)!=float("inf") else None}],
                   component_mask_raw=(w>>12)&15,saturate=False)
    elif w&0xfe80000000000000==0x3280000000000000:
        bits=(((w>>20)&0x7ffff)|(((w>>56)&1)<<19))<<12
        value=struct.unpack("<f",struct.pack("<I",bits))[0]
        row.update(mnemonic="ffma_imm20",operands=[a,{"kind":"float_immediate","bits":f"{bits:08x}",
                   "value":value if value==value and abs(value)!=float("inf") else None},c],
                   negate_b=bool(w&(1<<48)),negate_c=bool(w&(1<<49)),
                   flush_mode_raw=(w>>53)&3,rounding_raw=(w>>51)&3)
    elif w&0xff00000000000000==0x1e00000000000000:
        bits=(w>>20)&0xffffffff
        value=struct.unpack("<f",struct.pack("<I",bits))[0]
        row.update(mnemonic="fmul32i",operands=[a,{"kind":"float_immediate","bits":f"{bits:08x}",
                   "value":value if value==value and abs(value)!=float("inf") else None}],
                   saturate=bool(w&(1<<55)),flush_mode_raw=(w>>53)&3)
    elif w&0xfef8000000000000 in (0x3858000000000000,0x3860000000000000):
        bits=(((w>>20)&0x7ffff)|(((w>>56)&1)<<19))<<12
        value=struct.unpack("<f",struct.pack("<I",bits))[0]
        is_minmax=w&0xfef8000000000000==0x3860000000000000
        row.update(mnemonic="fmnmx_imm20" if is_minmax else "fadd_imm20",
                   operands=[a,{"kind":"float_immediate","bits":f"{bits:08x}",
                   "value":value if value==value and abs(value)!=float("inf") else None}],
                   negate_a=bool(w&(1<<48)),absolute_a=bool(w&(1<<46)),
                   negate_b=bool(w&(1<<45)),absolute_b=bool(w&(1<<49)),flush_to_zero=bool(w&(1<<44)))
        if is_minmax:row["selector_predicate_raw"]=(w>>39)&15
    elif k in (0x5c60000000000000,0x4c60000000000000):
        row.update(mnemonic="fmnmx",operands=[a,b if k==0x5c60000000000000 else cb],
                   negate_a=bool(w&(1<<48)),absolute_a=bool(w&(1<<46)),
                   negate_b=bool(w&(1<<45)),absolute_b=bool(w&(1<<49)),
                   selector_predicate_raw=(w>>39)&15,flush_to_zero=bool(w&(1<<44)))
    elif k==0x5c90000000000000:
        row.update(mnemonic="rro",function="ex2" if w&(1<<39) else "sincos",operands=[b],
                   negate_a=bool(w&(1<<45)),absolute_a=bool(w&(1<<49)))
    elif k==0x4c98000000000000:
        row.update(mnemonic="mov",operands=[cb],component_mask_raw=(w>>39)&15)
    elif w&0xfef8000000000000==0x3868000000000000:
        bits=(((w>>20)&0x7ffff)|(((w>>56)&1)<<19))<<12
        value=struct.unpack("<f",struct.pack("<I",bits))[0]
        row.update(mnemonic="fmul_imm20",operands=[a,{"kind":"float_immediate","bits":f"{bits:08x}",
                   "value":value if value==value and abs(value)!=float("inf") else None}],
                   negate_b=bool(w&(1<<48)),scale_raw=(w>>41)&7,flush_mode_raw=(w>>44)&3)
    elif k==0x5080000000000000:
        op=(w>>20)&15
        names=("cos","sin","ex2","lg2","rcp","rsq","rcp64h","rsq64h","sqrt")
        row.update(mnemonic="mufu",function=names[op] if op<len(names) else "unknown",operands=[a],
                   negate_a=bool(w&(1<<48)),absolute_a=bool(w&(1<<46)))
    elif k in (0x5c68000000000000,0x4c68000000000000):
        row.update(mnemonic="fmul",operands=[a,b if k==0x5c68000000000000 else cb],
                   negate_b=bool(w&(1<<48)),scale_raw=(w>>41)&7,flush_mode_raw=(w>>44)&3)
    elif k in (0x5c58000000000000,0x4c58000000000000):
        row.update(mnemonic="fadd",operands=[a,b if k==0x5c58000000000000 else cb],
                   negate_a=bool(w&(1<<48)),absolute_a=bool(w&(1<<46)),
                   negate_b=bool(w&(1<<45)),absolute_b=bool(w&(1<<49)))
    elif f in (0x5980000000000000,0x4980000000000000,0x5180000000000000):
        operands={0x5980000000000000:[a,b,c],0x4980000000000000:[a,cb,c],
                  0x5180000000000000:[a,c,cb]}[f]
        row.update(mnemonic="ffma",operands=operands,negate_b=bool(w&(1<<48)),
                   negate_c=bool(w&(1<<49)),flush_mode_raw=(w>>53)&3,rounding_raw=(w>>51)&3)
    else:return None
    return row

def selected_material_arithmetic(data,info,bindings,program):
    """Separate real arithmetic operands from coincidental bitfield matches."""
    words=[(p,struct.unpack_from("<Q",data,p)[0]) for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32]
    normal=next(x for x in bindings["material_rows"] if x["material_texture"].endswith("_Nrm"))
    regs={x["register"] for x in normal["candidate_component_registers"]}
    after=[(p,w) for p,w in words if p>normal["offset"]][:96]
    normal_rows=[];excluded=[]
    for p,w in after:
        d=decode_selected_float(p,w)
        if not d:continue
        reads={x["register"] for x in d["operands"] if x["kind"]=="register"}
        if regs.intersection(reads) or d["destination"] in regs:normal_rows.append(d)
        elif d["mnemonic"]=="mufu" and (w>>20)&255 in regs:excluded.append(d)
    result={"normal":{"sample_offset":normal["offset"],"sample_registers":sorted(regs),
              "decoded_arithmetic":normal_rows,"excluded_mufu_selector_coincidences":excluded,
              "instruction_window":96,"reaching_definitions_verified":False}}
    if program==3568:
        offsets=(7608,7656,7920,8376,8664,8680,8728,8744,8752,8776,8784,8792)
        lookup=dict(words);rows=[]
        for p in offsets:
            d=decode_selected_float(p,lookup[p]);require(d is not None,"expected selected float instruction")
            rows.append(d)
        result["emission"]={"selected_producers_and_consumers":rows,"all_operands_decoded":True,
                            "complete_reaching_definitions_verified":False}
    return result

def normalization_and_emission_audit(data,info,target,evidence_dir,program):
    """Verify local arithmetic patterns and inventory all uniform offset matches."""
    words={p:struct.unpack_from("<Q",data,p)[0] for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32}
    # Exact local arithmetic skeleton, independent of the source-vector semantics.
    spec={1312:((808,856,888,904,936,944,968),2,(15,9,3),(42,46,39),(9,15,3)),
          3568:((1008,1032,1048,1064,1096,1104,1112),4,(2,7,5),(31,43,37),(7,2,5))}
    offsets,acc,xyz,dests,ordered=spec[program]
    rows=[decode_selected_float(p,words[p]) for p in offsets]
    require(all(rows),"normalization opcode missing")
    def regs(row):return [x["register"] for x in row["operands"] if x["kind"]=="register"]
    require([x["mnemonic"] for x in rows]==["fmul","ffma","ffma","mufu","fmul","fmul","fmul"],"normalization opcode sequence")
    require([x["destination"] for x in rows]==[acc]*4+list(dests),"normalization destinations")
    require([regs(x) for x in rows]==[[xyz[0],xyz[0]],[xyz[1],xyz[1],acc],[xyz[2],xyz[2],acc],[acc]]+[[v,acc] for v in ordered],"normalization operands")
    require(rows[3]["function"]=="rsq","normalization RSQ")
    require(all(x["guard_raw"]==7 and not x["saturate"] and not any(x.get(k,False) for k in ("negate_a","negate_b","negate_c","absolute_a","absolute_b")) and x.get("scale_raw",0)==0 for x in rows),"normalization modifiers")
    # Intervening instructions retained for further reaching-definition checks.
    intervening=[]
    for p,w in words.items():
        if offsets[0]<p<offsets[-1] and p not in offsets:
            d=decode_selected_float(p,w)
            intervening.append(d or {"offset":p,"opcode_high16":f"{w>>48:04x}","unclassified":True})
    result={"normalization":{"selected_instructions":rows,"squared_length_register":acc,
            "input_registers":list(xyz),"output_registers":list(dests),"output_input_order":list(ordered),
            "local_arithmetic_pattern_verified":True,"intervening_instructions":intervening,
            "source_vector_semantics_verified":False,"complete_reaching_definitions_verified":False}}
    if program==3568:
        materials=json.loads((evidence_dir/"material-links.json").read_text("utf-8"))
        material=next(x for x in materials if x["material"]==target["material"])
        matches={}
        for offset in (0x8c,0xa8,0xac,0x11c):
            candidates=[]
            for p in material["parameter_links"]:
                start=p.get("reference_renderer_offset_candidate")
                if not isinstance(start,int) or not p.get("direct_float_copy_candidate"):continue
                raw=bytes.fromhex(p["raw_hex"])
                if len(raw)!=p["source_size"] or len(raw)%4 or not start<=offset<start+len(raw) or (offset-start)%4:continue
                value=struct.unpack_from("<f",raw,offset-start)[0]
                if value==value and abs(value)!=float("inf"):
                    candidates.append({"name":p["name"],"parameter_start":start,"component":(offset-start)//4,"value":value})
            matches[hex(offset)]=candidates
        writers=[]
        for p,w in words.items():
            if not 2416<p<8680:continue
            d=decode_selected_float(p,w)
            if d and d["destination"]==9:writers.append(d)
        result["emission"]={"material_offset_candidates":matches,"decoded_r9_writers":writers,
                            "all_parameter_names_searched":True,"hardware_bank_mapping_verified":False,
                            "r9_reaching_definition_verified":False}
    return result

def local_register_interference(data,info,program):
    """Conservative interval audit: unknown opcodes never imply no register writes."""
    words={p:struct.unpack_from("<Q",data,p)[0] for p in range(info["instruction_offset"],info["end_exclusive"],8)
           if (p-info["instruction_offset"])%32}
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
    def interval(start,end,reg):
        rows=[classify(p,w) for p,w in words.items() if start<p<end]
        writes=[x for x in rows if reg in x.get("writes",[])]
        unknown=[x for x in rows if x["kind"]=="unknown"]
        return {"register":reg,"start_exclusive":start,"end_exclusive":end,
                "decoded_interfering_writes":writes,"unknown_instructions":unknown,
                "low_byte_matches_in_unknown":[x for x in unknown if x["low_byte"]==reg],
                "no_intervening_write_proved":not writes and not unknown,
                "control_flow_instructions":[x for x in rows if x.get("control_flow")],
                "instruction_count":len(rows)}
    # Each source component must remain stable from its square through output.
    spans={1312:((808,856,2),(856,888,2),(888,904,2),(904,936,2),(904,944,2),(904,968,2),
                 (808,944,15),(856,936,9),(888,968,3)),
           3568:((1008,1032,4),(1032,1048,4),(1048,1064,4),(1064,1096,4),(1064,1104,4),(1064,1112,4),
                 (1008,1104,2),(1032,1096,7),(1048,1112,5))}
    checks=[interval(*v) for v in spans[program]]
    result={"normalization_intervals":checks,"normalization_local_no_write_proved":all(x["no_intervening_write_proved"] for x in checks),
            "control_flow_verified":False}
    # Bounded backwards slice with explicit unknown/control-flow barriers.
    def trace(reg,end,depth=0):
        if reg==255:return {"register":reg,"zero_register":True}
        prior=[classify(p,w) for p,w in words.items() if p<end]
        writers=[x for x in prior if reg in x.get("writes",[])]
        if not writers:return {"register":reg,"consumer_offset":end,"writer_found":False}
        last=writers[-1];check=interval(last["offset"],end,reg)
        item={"register":reg,"consumer_offset":end,"writer":last,"interval":check}
        if depth<3 and last["kind"]=="decoded_float":
            item["inputs"]=[trace(x["register"],last["offset"],depth+1) for x in last["instruction"]["operands"] if x["kind"]=="register"]
        return item
    sample_offset=176 if program==1312 else 184
    normal_regs=(2,3) if program==1312 else (4,5)
    normalization_start=808 if program==1312 else 1008
    vector_inputs=(15,9,3) if program==1312 else (2,7,5)
    result["normal_source_traces"]=[trace(r,normalization_start) for r in vector_inputs]
    result["normal_sample_first_reads"]=[]
    for reg in normal_regs:
        rows=[]
        for p,w in words.items():
            if not sample_offset<p<normalization_start:continue
            d=decode_selected_float(p,w)
            if d and {"kind":"register","register":reg} in d["operands"]:
                rows.append({"instruction":d,"sample_interval":interval(sample_offset,p,reg)})
        result["normal_sample_first_reads"].append({"register":reg,"reads":rows[:12]})
    # Verify the positive-Z reconstruction using opcode-specific operands.
    spec={1312:((656,712,752,760),(2,3),13,13),3568:((824,856,888,912),(4,5),7,11)}
    offsets,xy,acc,z=spec[program]
    d=[decode_selected_float(p,words[p]) for p in offsets]
    def regs_only(x):return [v["register"] for v in x["operands"] if v["kind"]=="register"]
    require([x["mnemonic"] for x in d]==["fmul","ffma","fadd_imm20","mufu"],"normal reconstruction opcodes")
    require([x["destination"] for x in d]==[acc,acc,z,z],"normal reconstruction destinations")
    require([regs_only(x) for x in d]==[[xy[1],xy[1]],[xy[0],xy[0],acc],[acc],[z]],"normal reconstruction operands")
    require(d[2]["negate_a"] and not d[2]["negate_b"] and d[2]["saturate"] and d[2]["operands"][1]["value"]==1.0 and d[3]["function"]=="sqrt","normal reconstruction modifiers")
    require(all(x["guard_raw"]==7 for x in d),"normal reconstruction guards")
    zchecks=[interval(sample_offset,offsets[0],xy[1]),interval(sample_offset,offsets[1],xy[0]),
             interval(offsets[0],offsets[1],acc),interval(offsets[1],offsets[2],acc),interval(offsets[2],offsets[3],z)]
    result["normal_z_reconstruction"]={"instructions":d,"intervals":zchecks,
        "local_verified":all(x["no_intervening_write_proved"] and not x["control_flow_instructions"] for x in zchecks),
        "sample_format_and_channel_semantics_verified":False}
    # Mix sampling destination candidates. Stop the direct sample lifetime at
    # the first classified overwrite; unknown instruction or control flow
    # blocks promotion even if the low byte appears unrelated.
    mix_regs={1312:(("r",4),("g",5),("b",6)),3568:(("r",0),("g",1),("a",36))}[program]
    mix=[]
    for component,reg in mix_regs:
        consumers=[];first_write=None;barriers=[]
        for p,w in words.items():
            if p<=200:continue
            entry=classify(p,w);instr=entry.get("instruction")
            if instr and reg in regs_only(instr):
                consumers.append({"instruction":instr,"sample_interval":interval(200,p,reg)})
            if entry["kind"]=="unknown" or entry.get("control_flow"):barriers.append({"offset":p,"kind":entry["kind"]})
            if reg in entry.get("writes",[]):
                first_write=entry;break
        mix.append({"component":component,"register":reg,"direct_arithmetic_reads":consumers[:16],
                    "direct_arithmetic_read_count":len(consumers),"first_classified_overwrite":first_write,
                    "barriers_before_overwrite":barriers[:24],"barrier_count":len(barriers),
                    "channel_semantics_verified":False})
    result["mix_sample_lifetimes"]=mix
    # Recover producers of the other operands in the first three R-channel
    # multiply-adds; distinguish the observed register arithmetic from its
    # physical material interpretation.
    offsets={1312:(3472,3544,3592),3568:(4696,4720,4872)}[program]
    mix_r=mix_regs[0][1]
    pairs=[]
    for p in offsets:
        d=decode_selected_float(p,words[p])
        require(d and d["mnemonic"]=="ffma" and d["operands"][0]=={"kind":"register","register":mix_r}
                and d["operands"][2]=={"kind":"constant_buffer","bank":6,"byte_offset":124},"Mix R FFMA signature")
        reg=d["operands"][1]["register"]
        pairs.append({"instruction":d,"other_input_trace":trace(reg,p),"sample_interval":interval(200,p,mix_r)})
    result["mix_r_ffma_pairs"]=pairs
    for pair in pairs:
        d=pair["instruction"]; tr=pair["other_input_trace"]
        prev=tr["writer"]["instruction"]
        require(prev["mnemonic"]=="fadd" and prev["operands"][1]==d["operands"][2]
                and prev["negate_b"] and not prev["negate_a"] and not prev["absolute_a"]
                and not prev["absolute_b"] and not prev["saturate"]
                and not d["negate_b"] and not d["negate_c"] and not d["saturate"]
                and prev["guard_raw"]==d["guard_raw"]==7,"Mix R lerp arithmetic")
        pair["local_lerp_arithmetic_verified"]=tr["interval"]["no_intervening_write_proved"] and not tr["interval"]["control_flow_instructions"]
        require(pair["local_lerp_arithmetic_verified"],"Mix R lerp producer lifetime")
    result["mix_r_lerp_candidate"]={"expression":"F0 + Mix.R * (C - F0)",
        "local_pairs_verified":sum(x["local_lerp_arithmetic_verified"] for x in pairs),
        "sample_to_consumer_control_flow_verified":False,"metalness_semantics_candidate":True}

    # Match the scalar complementary terms and retain the upstream source of
    # the A/B consumer without assigning texture channel meaning by convention.
    result["mix_g_complement_candidates"]=[x for x in mix[1]["direct_arithmetic_reads"]
        if x["instruction"]["mnemonic"]=="fadd_imm20" and x["instruction"]["negate_a"]
        and x["instruction"]["operands"][1]["value"]==1.0]
    # Discover consumers of the complement outputs up to first classified overwrite.
    result["mix_g_complement_output_uses"]=[]
    for row in result["mix_g_complement_candidates"]:
        d=row["instruction"]; reg=d["destination"]; uses=[]; overwrite=None
        for p,w in words.items():
            if p<=d["offset"]:continue
            entry=classify(p,w); ins=entry.get("instruction")
            if ins and reg in regs_only(ins):
                uses.append({"instruction":ins,"interval":interval(d["offset"],p,reg)})
            if reg in entry.get("writes",[]):
                overwrite=entry;break
        result["mix_g_complement_output_uses"].append({"producer":d,"uses":uses[:16],
            "total_reads":len(uses),"first_classified_overwrite":overwrite})
    # Bounded forward def-use slices for Mix.G complement and the additional
    # B/A channels. Never follow a reused register beyond its first overwrite.
    def forward(reg,start,depth=0):
        uses=[];overwrite=None
        for p,w in words.items():
            if p<=start:continue
            entry=classify(p,w); d=entry.get("instruction")
            if d and reg in regs_only(d):
                check=interval(start,p,reg)
                row={"instruction":d,"interval":check,
                     "local_read_verified":check["no_intervening_write_proved"] and not check["control_flow_instructions"]}
                if depth<1 and row["local_read_verified"] and d["destination"]!=255:
                    row["output_uses"]=forward(d["destination"],p,depth+1)
                uses.append(row)
            if reg in entry.get("writes",[]):
                overwrite=entry;break
        return {"register":reg,"producer_offset":start,"uses":uses[:12],"total_reads":len(uses),
                "first_classified_overwrite":overwrite}
    result["mix_g_secondary_traces"]=[]
    for candidate in result["mix_g_complement_output_uses"]:
        for use in candidate["uses"]:
            d=use["instruction"]
            result["mix_g_secondary_traces"].append({"instruction":d,
                "other_inputs":[trace(v["register"],d["offset"]) for v in d["operands"]
                    if v["kind"]=="register" and v["register"]!=candidate["producer"]["destination"]],
                "output":forward(d["destination"],d["offset"])})
    result["mix_extra_channel_output_traces"]=[forward(x["instruction"]["destination"],x["instruction"]["offset"])
        for x in mix[2]["direct_arithmetic_reads"]]
    # Inspect all supported arithmetic cbuf operands for the five PBR offsets.
    # This is broader than the earlier six-form uniform scan, not a full ISA audit.
    result["mix_pbr_uniform_arithmetic_sites"]=[]
    for p,w in words.items():
        d=decode_selected_float(p,w)
        if d and any(v["kind"]=="constant_buffer" and v["bank"]==6 and v["byte_offset"] in (120,124,128,132,312) for v in d["operands"]):
            result["mix_pbr_uniform_arithmetic_sites"].append(d)
    result["mix_extra_channel_consumer_trace"]=[]
    for read in mix[2]["direct_arithmetic_reads"]:
        d=read["instruction"]
        result["mix_extra_channel_consumer_trace"].append({"instruction":d,
            "other_inputs":[trace(v["register"],d["offset"]) for v in d["operands"]
                if v["kind"]=="register" and v["register"]!=mix_regs[2][1]]})

    if program==3568:
        result["r22_source_trace"]=trace(22,3560)
        dot_offsets=(1136,1192,1224)
        dot=[decode_selected_float(p,words[p]) for p in dot_offsets]
        require([x["mnemonic"] for x in dot]==["fmul","ffma","ffma"],"dot opcodes")
        require([x["destination"] for x in dot]==[2,2,22] and [regs_only(x) for x in dot]==[[31,24],[43,25,2],[37,23,2]],"dot operands")
        require(all(x["negate_b"] and x["guard_raw"]==7 for x in dot) and dot[-1]["saturate"] and not dot[1]["negate_c"] and not dot[2]["negate_c"],"dot modifiers")
        dot_checks=[interval(a,b,r) for a,b,r in ((1096,1136,31),(784,1136,24),(1104,1192,43),
                    (792,1192,25),(1112,1224,37),(808,1224,23),(1136,1192,2),(1192,1224,2))]
        result["r22_negative_dot"]={"instructions":dot,"intervals":dot_checks,
             "local_verified":all(x["no_intervening_write_proved"] and not x["control_flow_instructions"] for x in dot_checks),
             "normal_vector_registers":[31,43,37],"other_vector_registers":[24,25,23],
             "other_vector_semantics_verified":False,"global_control_flow_verified":False}
        emi_spans=((7992,8376,9),(7992,8664,9),(7992,8680,9),(7608,8664,2),(7656,8680,3),
                   (7920,8376,18),(8376,8792,18),(8664,8776,0),(8680,8784,2))
        result["emission_intervals"]=[interval(*v) for v in emi_spans]
        producers=[classify(p,w) for p,w in words.items() if 7400<=p<7992]
        result["r14_decoded_writers_before_ex2"]=[x for x in producers if 14 in x.get("writes",[])]
        result["r14_unknown_candidates_before_ex2"]=[x for x in producers if x["kind"]=="unknown" and x["low_byte"]==14]
        result["r14_window_start"]=7400
        # Examine the newly decoded candidates and the final live ranges after
        # the last possible R9 modification; do not equate RRO with identity.
        selected=(7768,7864,7880,7928,7992,8024,8072,8088,8176,8376,8456,8520,8584,8600,8664,8680,8688)
        result["emission_selected_chain"]=[classify(p,words[p]) for p in selected]
        result["r9_final_intervals"]=[interval(8176,p,9) for p in (8376,8664,8680)]
        result["r14_to_ex2_interval"]=interval(7864,7992,14)
        result["r9_ex2_to_first_minmax_interval"]=interval(7992,8088,9)
        result["r9_first_to_second_minmax_interval"]=interval(8088,8176,9)
        material_control=[]
        for p in (8024,8088):
            d=decode_selected_float(p,words[p]);require(d and d["mnemonic"]=="fmnmx","expected minmax")
            material_control.extend(x for x in d["operands"] if x["kind"]=="constant_buffer")
        result["emission_minmax_constant_operands"]=material_control
        # Resolve the input of the range-reduction instruction, not the later
        # R8 overwrite at 0x1ec8. Keep unknown instructions as explicit blockers.
        upstream=[classify(p,w) for p,w in words.items() if 7200<=p<7864]
        result["r8_decoded_writers_before_rro"]=[x for x in upstream if 8 in x.get("writes",[])]
        result["r8_unknown_lowbyte_candidates"]=[x for x in upstream if x["kind"]=="unknown" and x["low_byte"]==8]
        result["r8_window_unknown_opcode_counts"]=dict(collections.Counter(x["opcode_high16"] for x in upstream if x["kind"]=="unknown"))
        r8writers=result["r8_decoded_writers_before_rro"]
        if r8writers:result["r8_latest_decoded_to_rro_interval"]=interval(r8writers[-1]["offset"],7864,8)
        # Retain exact branch/predicate evidence for the entire local sequence.
        result["emission_chain_guards"]=[{"offset":x["offset"],"guard_raw":x.get("instruction",{}).get("guard_raw",x.get("guard_raw"))}
            for x in result["emission_selected_chain"]]
        result["emission_span_direct_branch_candidates"]=[{"offset":p,"word_high16":f"{w>>48:04x}"}
            for p,w in words.items() if 7608<=p<=8792 and w&0xfff0000000000000 in
            (0xe240000000000000,0xe330000000000000,0xe300000000000000)]
        # Track the common source of the two exponent inputs, and the second
        # exponent consumer without assuming it shares the first chain's semantics.
        shared=[classify(p,w) for p,w in words.items() if 6800<=p<7792]
        result["r30_decoded_writers"]=[x for x in shared if 30 in x.get("writes",[])]
        result["r30_unknown_lowbyte_candidates"]=[x for x in shared if x["kind"]=="unknown" and x["low_byte"]==30]
        writers=result["r30_decoded_writers"]
        if writers:result["r30_latest_to_first_input"]=interval(writers[-1]["offset"],7792,30)
        # Look before the in-place LG2, retaining unknown low-byte hits as
        # candidates rather than silently treating them as register writes.
        prelog=[classify(p,w) for p,w in words.items() if p<7288]
        prewriters=[x for x in prelog if 30 in x.get("writes",[])]
        result["r30_prelog_decoded_writers"]=prewriters[-12:]
        result["r30_prelog_unknown_lowbyte_candidates"]=[x for x in prelog if x["kind"]=="unknown" and x["low_byte"]==30][-12:]
        if prewriters:result["r30_prelog_latest_interval"]=interval(prewriters[-1]["offset"],7288,30)
        candidate=decode_selected_float(3560,words[3560])
        require(candidate and candidate["mnemonic"]=="fadd_imm20" and candidate["destination"]==30,"prelog FADD")
        result["r30_prelog_fadd"]=candidate
        result["r30_prelog_fadd_source_candidates"]=[]
        for operand in candidate["operands"]:
            if operand["kind"]!="register":continue
            reg=operand["register"]
            hits=[classify(p,w) for p,w in words.items() if p<3560]
            writers=[x for x in hits if reg in x.get("writes",[])]
            result["r30_prelog_fadd_source_candidates"].append({"register":reg,"recent_writers":writers[-6:],
                "latest_interval":interval(writers[-1]["offset"],3560,reg) if writers else None})
        # Verify the three FFMA -> saturated FADD pairs and their live ranges.
        blend=[]
        for first,last,reg in ((8008,8040,40),(8016,8056,42),(8136,8200,41)):
            x,y=(decode_selected_float(p,words[p]) for p in (first,last))
            require(x["mnemonic"]=="ffma" and x["destination"]==reg and x["negate_b"] and not x["negate_c"],"blend FFMA")
            require(y["mnemonic"]=="fadd" and y["destination"]==reg and y["saturate"],"blend FADD")
            require([v["register"] for v in x["operands"]]==[reg,19,reg] and [v["register"] for v in y["operands"]]==[19,reg],"blend operands")
            require(x["guard_raw"]==y["guard_raw"]==7,"blend guard")
            check=interval(first,last,reg)
            power=interval(7952,last,19)
            blend.append({"register":reg,"multiply_add":x,"saturated_add":y,"color_interval":check,"power_interval":power,
                          "local_arithmetic_verified":check["no_intervening_write_proved"] and power["no_intervening_write_proved"]})
        result["second_exponent_blend_pairs"]=blend
        result["r30_log_to_input_resolved"]=all(result[k]["no_intervening_write_proved"] for k in ("r30_latest_to_first_input",))
        result["r30_between_exponent_inputs"]=interval(7792,7880,30)
        result["second_r8_to_rro"]=interval(7880,7928,8)
        second=[]
        for p,w in words.items():
            if not 7928<p<=8792:continue
            d=decode_selected_float(p,w)
            if d and d["mnemonic"]=="mufu" and d["function"]=="ex2" and d["operands"]==[{"kind":"register","register":19}]:
                second.append(d)
        result["second_ex2_consumers"]=second
        result["second_ex2_input_intervals"]=[interval(7928,x["offset"],19) for x in second]
        result["second_ex2_output_uses"]=[]
        for x in second:
            reg=x["destination"]
            following=[]
            for p,w in words.items():
                if not x["offset"]<p<=8792:continue
                d=decode_selected_float(p,w)
                if d and {"kind":"register","register":reg} in d["operands"]:following.append(d)
            result["second_ex2_output_uses"].append({"producer":x,"subsequent_reads_candidate":following,
                "read_intervals":[interval(x["offset"],d["offset"],reg) for d in following]})
        result["emission_clamp_candidate"]={"upper_bound_bank":6,"upper_bound_offset":172,
            "first_selector_raw":7,"second_selector_raw":15,"lower_bound_register":255,
            "minmax_semantics_hardware_verified":False,"native_runtime_verified":False}

    return result

def emission_material_core(target,uniforms,interference,arithmetic,out):
    """Versioned evidence record; not a native shader emulator or render override."""
    matches=uniforms["emission"]["material_offset_candidates"]
    expected={0x8c:("material_emission_intensity",0,2.0),0xa8:("emission_edge_gradation_sharpness",0,5.0),
              0xac:("emission_edge_intensity",0,1.0),0x11c:("const_color4",3,1.0)}
    parameters=[]
    for offset,(name,component,value) in expected.items():
        rows=matches[hex(offset)]
        require(len(rows)==1,"ambiguous emission parameter offset")
        row=rows[0]
        require((row["name"],row["component"],row["value"])==(name,component,value),"emission parameter mismatch")
        parameters.append({"hardware_bank_candidate":6,"byte_offset":offset,**row})
    checks=interference["r9_final_intervals"]+[interference[k] for k in (
        "r14_to_ex2_interval","r9_ex2_to_first_minmax_interval","r9_first_to_second_minmax_interval","r8_latest_decoded_to_rro_interval")]+interference["emission_intervals"][3:]
    require(len(checks)==13 and all(x["no_intervening_write_proved"] for x in checks),"emission local interval regression")
    require(not interference["emission_span_direct_branch_candidates"],"unexpected direct branch in emission span")
    record={"schema":"acnh303-emission-material-core-v1","program":3568,"variation":target["variation_index"],
        "source_fragment_sha256":target["shader"]["fragment"]["bytecode_sha256"],
        "parameter_offset_matches":parameters,"verified_local_register_intervals":checks,
        "selected_arithmetic":arithmetic["emission"]["selected_producers_and_consumers"],
        "r30_producer_evidence":{k:v for k,v in interference.items() if k.startswith("r30_")},
        "r22_source_trace":interference["r22_source_trace"],"negative_dot_evidence":interference["r22_negative_dot"],
        "second_exponent_evidence":{k:v for k,v in interference.items() if k.startswith("second_")},
        "candidate_expression":"E * const_color4.a * (1 - clamp(EX2(RRO(R30 * sharpness)), 0, edge_intensity)) * intensity",
        "hardware_bank_mapping_verified":False,"texture_to_arithmetic_reaching_definitions_verified":False,
        "r30_semantics_verified":False,"minmax_hardware_semantics_verified":False,
        "native_runtime_verified":False,"production_render_enabled":False}
    (out/"emission-material-core-v1.json").write_text(json.dumps(record,indent=2)+"\n","utf-8")
    print("PARK_UBER_EMISSION_CORE "+json.dumps({"schema":record["schema"],"parameters":parameters,
        "verified_local_intervals":len(checks),"production_render_enabled":False,
        "second_ex2_consumer_count":len(interference["second_ex2_consumers"])},separators=(",",":")))

def normal_material_core(target,bindings,normalization,interference,out,program):
    """Persist checked local normalization evidence separately from preview policy."""
    n=normalization["normalization"]
    checks=interference["normalization_intervals"]
    require(n["local_arithmetic_pattern_verified"] and len(checks)==9 and all(x["no_intervening_write_proved"] for x in checks),"normalization regression")
    tex=next(x for x in bindings["material_rows"] if x["material_texture"].endswith("_Nrm"))
    record={"schema":"acnh303-normal-material-core-v1","program":program,
            "variation":target["variation_index"],"source_fragment_sha256":target["shader"]["fragment"]["bytecode_sha256"],
            "texture_sampling_evidence":tex,"local_normalization":n,"verified_local_register_intervals":checks,
            "source_vector_traces":interference["normal_source_traces"],"sample_first_reads":interference["normal_sample_first_reads"],
            "z_reconstruction":interference["normal_z_reconstruction"],
            "texture_to_vector_reaching_definitions_verified":False,"tangent_basis_verified":False,
            "normal_channel_remap_verified":False,"native_runtime_verified":False,"production_render_enabled":False}
    (out/f"normal-material-core-v1-program-{program}.json").write_text(json.dumps(record,indent=2)+"\n","utf-8")
    print("PARK_UBER_NORMAL_CORE "+json.dumps({"program":program,"sample_offset":tex["offset"],
        "verified_local_intervals":len(checks),"selected_instructions":len(n["selected_instructions"]),
        "production_render_enabled":False},separators=(",",":")))

def compare_control_payloads(payloads):
    a,b=(payloads[p] for p in (1312,3568))
    require(len(a)==len(b)==2176,"control payload size")
    runs=[];start=None
    for i,(x,y) in enumerate(zip(a,b)):
        if x!=y and start is None:start=i
        if x==y and start is not None:runs.append([start,i]);start=None
    if start is not None:runs.append([start,len(a)])
    return {"size":len(a),"different_bytes":sum(x!=y for x,y in zip(a,b)),
            "different_u32_words":sum(a[i:i+4]!=b[i:i+4] for i in range(0,len(a),4)),
            "different_ranges_start_end_exclusive":runs,
            "same_prefix_bytes":runs[0][0] if runs else len(a),
            "control_code_is_static_texture_handle_table_verified":False}

def run(native,evidence,envydis,out):
    out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads(evidence.read_text("utf-8"))
    require(manifest["schema"]=="acnh303-park-uber-target-fragment-v1","bad evidence schema")
    targets={x["program_index"]:x for x in manifest["targets"]}
    require(set(targets)==set(EXPECTED),"target set mismatch")
    results=[]
    payloads={}
    names=("tex","texs","tlds","tld","txq","tld4","tld4s","tmml","txd","kil","exit","bra","fadd","fmul","ffma","mufu","fsetp","fsel","sel","ipa")
    pattern=re.compile(r"\b("+"|".join(names)+r")\b",re.IGNORECASE)
    for program,(variation,expected_code,expected_control) in EXPECTED.items():
        stem=f"program-{program}-variation-{variation}"
        data=(native/(stem+".fragment.nvn")).read_bytes()
        control=(native/(stem+".fragment.control")).read_bytes()
        payloads[program]=control
        t=targets[program]
        require(t["variation_index"]==variation,"variation mismatch")
        require(sha(data)==expected_code==t["shader"]["fragment"]["bytecode_sha256"],"bytecode hash mismatch")
        require(len(control)==2176 and sha(control)==expected_control==t["shader"]["fragment"]["control_sha256"],"control hash mismatch")
        info=layout(data)
        # Keep complete binary and disassembly in runner-local directory only.
        code_path=native/(stem+".instruction-local.bin")
        code_path.write_bytes(data[info["instruction_offset"]:info["end_exclusive"]])
        proc=subprocess.run([str(envydis.resolve()),"-m","gm107","-i","-n","-q",str(code_path)],check=True,capture_output=True,text=True,timeout=30)
        asm=proc.stdout
        (native/(stem+".asm-local.txt")).write_text(asm,"utf-8")
        lines=asm.splitlines()
        counts=collections.Counter()
        sample=[]
        for i,line in enumerate(lines):
            match=pattern.search(line)
            if not match: continue
            name=match.group(1).lower()
            counts[name]+=1
            if name in {"tex","texs","tlds","tld","txq","tld4","tld4s","tmml","txd","kil","exit","bra"}:
                sample.append({"line_index":i,"mnemonic":name})
        require(counts["exit"]>0 and counts["bra"]>0,"disassembler did not recognize termination")
        require(sum(counts[n] for n in ("tex","texs","tlds","tld","tld4","tld4s","txd"))>0,"no recognized texture sampling")
        sites=texture_neighborhood(data,info,texture_sites(data,info))
        require(len(sites)==counts["texs"]==17,"raw TEXS / disassembler count mismatch")
        grouped=collections.defaultdict(list)
        for site in sites: grouped[site["texture_handle_immediate"]].append(site["component_mask"])
        print("PARK_UBER_TEXS_SITES "+json.dumps({"program":program,"sites":[{k:v for k,v in s.items() if k!="next_12_instruction_field_coincidences"} for s in sites],"handle_masks":dict(grouped)},separators=(",",":")))
        bindings=handle_bindings(t,sites)
        predicates=predicate_candidates(data,info,bindings)
        require(len(predicates["kil_sites"])==counts["kil"],"KIL decoder count mismatch")
        print("PARK_UBER_HANDLE_LINKS "+json.dumps({"program":program,**bindings},separators=(",",":")))
        print("PARK_UBER_PREDICATE_CANDIDATES "+json.dumps({"program":program,**predicates},separators=(",",":")))
        flow=branch_audit(data,info,predicates)
        print("PARK_UBER_DIRECT_BRANCHES "+json.dumps({"program":program,**flow},separators=(",",":")))
        uniforms=material_uniform_audit(data,info,t,evidence.parent)
        print("PARK_UBER_UNIFORM_CANDIDATES "+json.dumps({"program":program,**{k:v for k,v in uniforms.items() if k!="cbuf_access_groups"}},separators=(",",":")))
        alpha_window=alpha_register_window(data,info) if program==1312 else None
        if alpha_window:print("PARK_UBER_ALPHA_REGISTER_WINDOW "+json.dumps(alpha_window,separators=(",",":")))
        emission_audit=emission_ffma_audit(data,info) if program==3568 else None
        if emission_audit:print("PARK_UBER_EMISSION_FFMA "+json.dumps(emission_audit,separators=(",",":")))
        neighborhoods=material_register_neighborhoods(data,info,bindings,program)
        print("PARK_UBER_MATERIAL_REGISTER_NEIGHBORHOODS "+json.dumps({"program":program,**neighborhoods},separators=(",",":")))
        arithmetic=selected_material_arithmetic(data,info,bindings,program)
        print("PARK_UBER_SELECTED_MATERIAL_ARITHMETIC "+json.dumps({"program":program,**arithmetic},separators=(",",":")))
        norm_emi=normalization_and_emission_audit(data,info,t,evidence.parent,program)
        print("PARK_UBER_NORMALIZATION_EMISSION "+json.dumps({"program":program,**norm_emi},separators=(",",":")))
        interference=local_register_interference(data,info,program)
        print("PARK_UBER_LOCAL_INTERFERENCE "+json.dumps({"program":program,**interference},separators=(",",":")))
        mix=next(x for x in bindings["material_rows"] if x["material_texture"].endswith("_Mix"))
        # Search every directly copied float parameter, not just names containing
        # roughness or metalness. An offset match is not a hardware bank proof.
        material=next(x for x in json.loads((evidence.parent/"material-links.json").read_text("utf-8")) if x["material"]==t["material"])
        mix_params={}
        for offset in (120,124,128,132,312):
            matches=[]
            for param in material["parameter_links"]:
                start=param.get("reference_renderer_offset_candidate")
                if not isinstance(start,int) or not param.get("direct_float_copy_candidate"):continue
                raw=bytes.fromhex(param["raw_hex"])
                if len(raw)!=param["source_size"] or len(raw)%4 or not start<=offset<start+len(raw) or (offset-start)%4:continue
                value=struct.unpack_from("<f",raw,offset-start)[0]
                if value==value and abs(value)!=float("inf"):
                    matches.append({"name":param["name"],"component":(offset-start)//4,"value":value,"start":start})
            mix_params[hex(offset)]=matches
        def summarize_forward(t):
            return {"register":t["register"],"producer_offset":t["producer_offset"],
                "reads":[{"instruction":x["instruction"],"verified":x["local_read_verified"]} for x in t["uses"]],
                "first_overwrite":t["first_classified_overwrite"],"total_reads":t["total_reads"]}
        print("PARK_UBER_MIX_SECONDARY "+json.dumps({"program":program,
            "g":[{"instruction":x["instruction"],"output":summarize_forward(x["output"])} for x in interference["mix_g_secondary_traces"]],
            "extra":[summarize_forward(x) for x in interference["mix_extra_channel_output_traces"]],
            "uniform_sites":interference["mix_pbr_uniform_arithmetic_sites"]},separators=(",",":")))
        print("PARK_UBER_MIX_PARAMETERS "+json.dumps({"program":program,"offset_matches":mix_params,
            "hardware_bank_mapping_verified":False},separators=(",",":")))
        mix_evidence={"schema":"acnh303-mix-material-core-v1","program":program,"variation":variation,
            "source_fragment_sha256":t["shader"]["fragment"]["bytecode_sha256"],"texture_sampling_evidence":mix,
            "sample_lifetimes":interference["mix_sample_lifetimes"],"parameter_offset_matches":mix_params,
            "r_channel_ffma":interference["mix_r_ffma_pairs"],"r_channel_lerp_candidate":interference["mix_r_lerp_candidate"],
            "g_channel_complement_output_uses":interference["mix_g_complement_output_uses"],
            "g_channel_secondary_traces":interference["mix_g_secondary_traces"],
            "extra_channel_output_traces":interference["mix_extra_channel_output_traces"],
            "pbr_uniform_arithmetic_sites":interference["mix_pbr_uniform_arithmetic_sites"],"g_channel_complement_candidates":interference["mix_g_complement_candidates"],
            "extra_channel_consumer_trace":interference["mix_extra_channel_consumer_trace"],"hardware_bank_mapping_verified":False,
            "channel_semantics_verified":False,"native_runtime_verified":False,"production_render_enabled":False}
        (out/f"mix-material-core-v1-program-{program}.json").write_text(json.dumps(mix_evidence,indent=2)+"\n","utf-8")
        print("PARK_UBER_MIX_CORE "+json.dumps({"program":program,"sample_offset":mix["offset"],
            "candidate_components":mix["candidate_component_registers"],"production_render_enabled":False},separators=(",",":")))
        print("PARK_UBER_Z_RECONSTRUCTION "+json.dumps({"program":program,"verified":interference["normal_z_reconstruction"]["local_verified"],
            "intervals":len(interference["normal_z_reconstruction"]["intervals"])},separators=(",",":")))
        if program==3568:print("PARK_UBER_NEGATIVE_DOT "+json.dumps({"verified":interference["r22_negative_dot"]["local_verified"],
            "intervals":len(interference["r22_negative_dot"]["intervals"])},separators=(",",":")))
        print("PARK_UBER_MIX_LIFETIMES "+json.dumps({"program":program,"channels":interference["mix_sample_lifetimes"]},separators=(",",":")))
        normal_material_core(t,bindings,norm_emi,interference,out,program)
        if program==3568:emission_material_core(t,norm_emi,interference,arithmetic,out)
        row={"program":program,"variation":variation,"material":t["material"],"layout":info,
             "bytecode_sha256":sha(data),"control_sha256":sha(control),"assembly_sha256":sha(asm.encode("utf-8")),
             "assembly_line_count":len(lines),"mnemonic_counts":dict(sorted(counts.items())),
             "texture_and_control_line_indices":sample,
             "decoder_unknown_line_count":sum(bool(re.search(r"\bunknown\b|<unknown>|\?\?\?",line,re.I)) for line in lines),
             "sampler_links":t["material_sampler_links"],"texture_sites":sites,"reference_handle_bindings":bindings,"predicate_candidates":predicates,"direct_branch_audit":flow,"material_uniform_audit":uniforms,"alpha_register_window":alpha_window,"emission_ffma_audit":emission_audit,"material_register_neighborhoods":neighborhoods,"selected_material_arithmetic":arithmetic,"normalization_emission_audit":norm_emi,"local_register_interference":interference,"texture_handle_to_slot_verified":False,"register_dataflow_verified":False,"channel_semantics_verified":False}
        results.append(row)
        print("PARK_UBER_MAXWELL "+json.dumps({k:v for k,v in row.items() if k not in ("texture_and_control_line_indices","texture_sites","reference_handle_bindings","predicate_candidates","direct_branch_audit","material_uniform_audit","alpha_register_window","emission_ffma_audit","material_register_neighborhoods","selected_material_arithmetic","normalization_emission_audit","local_register_interference")},separators=(",",":")))
    # Integrate evidence by shader identity, never by guessed universal channels.
    files=sorted(out.glob("*-material-core-v1*.json"))
    require(len(files)==5,"expected five material evidence records")
    cores=[]
    for path in files:
        record=json.loads(path.read_text("utf-8"))
        program=record["program"]; target=targets[program]
        require(record["source_fragment_sha256"]==target["shader"]["fragment"]["bytecode_sha256"],"core source hash mismatch")
        require(record["variation"]==target["variation_index"],"core variation mismatch")
        require(record["production_render_enabled"] is False and record["native_runtime_verified"] is False,"unverified production policy")
        cores.append({"file":path.name,"sha256":sha(path.read_bytes()),"schema":record["schema"],"program":program,
                      "variation":record["variation"],"material":target["material"],"source_fragment_sha256":record["source_fragment_sha256"]})
    index={"schema":"acnh303-furniture-material-core-v5-evidence-index","cores":cores,
           "coverage":{"materials":len(targets),"normal_cores":2,"mix_cores":2,"emission_cores":1},
           "production_render_enabled":False,"native_runtime_verified":False,"universal_channel_mapping_verified":False}
    (out/"furniture-material-core-v5-evidence-index.json").write_text(json.dumps(index,indent=2)+"\n","utf-8")
    print("PARK_UBER_FURNITURE_MATERIAL_CORE "+json.dumps({"coverage":index["coverage"],"production_render_enabled":False},separators=(",",":")))
    comparison=compare_control_payloads(payloads)
    print("PARK_UBER_CONTROL_DIFF "+json.dumps(comparison,separators=(",",":")))
    report={"control_payload_comparison":comparison,"schema":"acnh303-park-uber-maxwell-disassembly-v1","envytools_commit":ENVYTOOLS_COMMIT,
            "targets":results,"raw_binary_uploaded":False,"full_assembly_uploaded":False,
            "native_runtime_verified":False,"channel_semantics_verified":False}
    (out/"maxwell-disassembly-evidence.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("native","evidence","envydis","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    run(a.native,a.evidence,a.envydis,a.out)
