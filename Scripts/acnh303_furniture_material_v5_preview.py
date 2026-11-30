#!/usr/bin/env python3
"""Evidence-bound GLB preview policy comparison; never a native shader claim."""
import argparse,copy,hashlib,json
from pathlib import Path
from acnh303_round35_export_animated_glb import readglb
from acnh303_parasol_material_preview import write_glb

def require(ok,msg):
    if not ok:raise ValueError(msg)

def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text("utf-8"))

def load_evidence(root):
    index=read(root/"furniture-material-core-v5-evidence-index.json")
    require(index["schema"]=="acnh303-furniture-material-core-v5-evidence-index","evidence schema")
    require(index["production_render_enabled"] is False and index["native_runtime_verified"] is False,"production gate")
    by_material={}
    for item in index["cores"]:
        path=root/item["file"]
        require(path.parent==root and path.is_file(),"invalid evidence filename")
        require(sha(path.read_bytes())==item["sha256"],"evidence hash")
        record=read(path)
        for key in ("program","variation","source_fragment_sha256","schema"):
            require(record[key]==item[key],"evidence identity mismatch")
        require(record["production_render_enabled"] is False and record["native_runtime_verified"] is False,"core production gate")
        kind=record["schema"].split("-")[1]
        entry=by_material.setdefault(item["material"],{})
        require(kind not in entry,"duplicate material core")
        entry[kind]=(item,record)
    require(len(index["cores"])==5 and set(by_material)=={"mReBody","mLight"},"unexpected evidence coverage")
    return by_material

def run(candidate,evidence,out):
    out.mkdir(parents=True,exist_ok=False)
    records=load_evidence(evidence)
    manifest=read(candidate/"manifest.json")
    require(manifest["schema"]=="acnh303-parasol-material-v41-color-alpha-candidate","source schema")
    outputs=[]
    for src in manifest["outputs"]:
        path=candidate/src["file"]
        raw,original,blob=readglb(path)
        require(sha(raw)==src["sha256"],"source GLB hash")
        require({m["name"] for m in original["materials"]}==set(records),"unsupported material set")
        for mode in ("legacy_orm","no_occlusion_candidate"):
            g=copy.deepcopy(original); changes=[]
            for mat in g["materials"]:
                name=mat["name"];e=records[name]
                item,mix=e["mix"];normal_item,normal=e["normal"]
                require(item["program"]==normal_item["program"] and item["variation"]==normal_item["variation"],"mixed shader identity")
                native=mat["extras"]["acnh_native"]["pbr_v4_candidate"]
                require(native["program"]==item["program"],"GLB shader identity mismatch")
                require(mix["r_channel_lerp_candidate"]["local_pairs_verified"]==3,"missing Mix R interpolation evidence")
                require(normal["z_reconstruction"]["local_verified"] is True,"missing positive Z evidence")
                mask=mix["texture_sampling_evidence"]["mask"]
                rough="B" if mask=="rgb" else "A" if mask=="rga" else None
                require(rough is not None and native["mix_to_orm"]=={"R":"G","G":rough,"B":"R"},"unexpected legacy map")
                require("occlusionTexture" in mat,"source occlusion missing")
                removed=mat.pop("occlusionTexture") if mode=="no_occlusion_candidate" else None
                changes.append({"material":name,"program":item["program"],"variation":item["variation"],
                    "source_fragment_sha256":item["source_fragment_sha256"],"mix_mask":mask,
                    "legacy_orm_channels":["G",rough,"R"],"metallic_channel_evidence":"strong_candidate",
                    "roughness_channel_evidence":"unverified","occlusion_channel_evidence":"unverified",
                    "occlusion_removed":removed,"core_sha256":{k:v[0]["sha256"] for k,v in e.items()}})
            g.setdefault("extras",{})["acnh_material_v5_preview"]={"mode":mode,"native_runtime_verified":False,
                 "production_render_enabled":False,"material_evidence":changes}
            dest=out/f"FtrWherearenParasol_body{src['body']}_{mode}_v5.glb"
            write_glb(dest,g,bytearray(blob))
            final,check,bin2=readglb(dest)
            require(bytes(bin2)==bytes(blob),"binary buffer changed")
            restored=copy.deepcopy(check)
            restored["extras"].pop("acnh_material_v5_preview")
            if mode=="no_occlusion_candidate":
                for mat,prior in zip(restored["materials"],original["materials"]):
                    mat["occlusionTexture"]=prior["occlusionTexture"]
            require(restored==original,"unexpected GLB JSON changes")
            row={"body":src["body"],"mode":mode,"file":dest.name,"sha256":sha(final),
                 "source_sha256":sha(raw),"binary_preserved":True,"material_changes":changes}
            outputs.append(row)
            print("PARASOL_V5_POLICY "+json.dumps(row,separators=(",",":")))
    require(len(outputs)==4 and {x["body"] for x in outputs}=={0,1},"variant coverage")
    (out/"manifest.json").write_text(json.dumps({"schema":"acnh303-furniture-material-v5-policy-preview",
        "outputs":outputs,"native_runtime_verified":False,"production_render_enabled":False,"sku_enabled":False},indent=2)+"\n","utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("candidate","evidence","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();run(a.candidate,a.evidence,a.out)
