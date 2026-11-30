#!/usr/bin/env python3
"""Static texture name plans, not runtime override proof."""
import argparse,json,hashlib
from pathlib import Path
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(evidence,out):
    out.mkdir(parents=True,exist_ok=False)
    raw=evidence.read_bytes();d=json.loads(raw)
    require(d["schema"]=="acnh303-babybed-material-core-v1" and not d["errors"],"material evidence")
    sources={s["source"]:s for s in d["sources"]}
    base=sources["FtrBabybed"];materials=[m for f in base["fres"] for m in f["materials"]]
    require(len(materials)==3 and {m["name"] for m in materials}=={"mBody","mReBody","mReFabric"},"material identities")
    (out/"shader-input.json").write_text(json.dumps({"materials":materials},indent=2)+"\n")
    combos=[]
    for b in range(8):
        for f in range(7):
            selected=[base,sources[f"FtrBabybedReBody{b}"],sources[f"FtrBabybedReFabric{f}"]]
            refs=[]
            for m in materials:
                for t in m["texture_names"]:
                    candidates=[{"source":s["source"],**v} for s in selected for v in s["textures"] if v["name"]==t]
                    require(len(candidates)==1,f"ambiguous or missing {m['name']} {t}: {len(candidates)}")
                    refs.append({"material":m["name"],"texture":t,"candidate":candidates[0]})
            require(len(refs)==10,"texture ref coverage")
            combos.append({"body":b,"fabric":f,"references":refs,"runtime_override_verified":False})
    require(len(combos)==56,"combination coverage")
    summary={"combinations":len(combos),"resolved_name_refs":sum(len(c["references"]) for c in combos),
             "source_material_evidence_sha256":hashlib.sha256(raw).hexdigest(),"native_runtime_verified":False}
    (out/"variant-plan.json").write_text(json.dumps({"schema":"acnh303-babybed-variant-name-plan-v1","summary":summary,
        "combinations":combos,"production_render_enabled":False},indent=2)+"\n")
    print("BABYBED_VARIANT_PLAN "+json.dumps(summary,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.evidence,a.out)
