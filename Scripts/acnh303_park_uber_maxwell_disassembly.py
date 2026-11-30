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

def run(native,evidence,envydis,out):
    out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads(evidence.read_text("utf-8"))
    require(manifest["schema"]=="acnh303-park-uber-target-fragment-v1","bad evidence schema")
    targets={x["program_index"]:x for x in manifest["targets"]}
    require(set(targets)==set(EXPECTED),"target set mismatch")
    results=[]
    names=("tex","texs","tlds","tld","txq","tld4","tld4s","tmml","txd","kil","exit","bra","fadd","fmul","ffma","mufu","fsetp","fsel","sel","ipa")
    pattern=re.compile(r"\b("+"|".join(names)+r")\b",re.IGNORECASE)
    for program,(variation,expected_code,expected_control) in EXPECTED.items():
        stem=f"program-{program}-variation-{variation}"
        data=(native/(stem+".fragment.nvn")).read_bytes()
        control=(native/(stem+".fragment.control")).read_bytes()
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
        row={"program":program,"variation":variation,"material":t["material"],"layout":info,
             "bytecode_sha256":sha(data),"control_sha256":sha(control),"assembly_sha256":sha(asm.encode("utf-8")),
             "assembly_line_count":len(lines),"mnemonic_counts":dict(sorted(counts.items())),
             "texture_and_control_line_indices":sample,
             "decoder_unknown_line_count":sum(bool(re.search(r"\bunknown\b|<unknown>|\?\?\?",line,re.I)) for line in lines),
             "sampler_links":t["material_sampler_links"],"texture_sites":sites,"texture_handle_to_slot_verified":False,"register_dataflow_verified":False,"channel_semantics_verified":False}
        results.append(row)
        print("PARK_UBER_MAXWELL "+json.dumps({k:v for k,v in row.items() if k not in ("texture_and_control_line_indices","texture_sites")},separators=(",",":")))
    report={"schema":"acnh303-park-uber-maxwell-disassembly-v1","envytools_commit":ENVYTOOLS_COMMIT,
            "targets":results,"raw_binary_uploaded":False,"full_assembly_uploaded":False,
            "native_runtime_verified":False,"channel_semantics_verified":False}
    (out/"maxwell-disassembly-evidence.json").write_text(json.dumps(report,indent=2)+"\n","utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("native","evidence","envydis","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    run(a.native,a.evidence,a.envydis,a.out)
