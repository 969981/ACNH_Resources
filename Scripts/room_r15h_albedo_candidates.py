#!/usr/bin/env python3
"""R15H: candidate albedo selection from packed parameters; not runtime proof."""
import argparse, collections, hashlib, json
from pathlib import Path
def load(p,expected):
    b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==expected,p;return json.loads(b)
def main(inp,tex,out):
    m=load(tex/"material_reference_candidates.json","35993cfc01b93d38ecaba19271d76e262dd30daba1b10b87b25d6df4aa0e4244")
    pilots=load(inp/"pilot_rooms.json","d37583c54a9348b07085df50a832189befebdff298b245118f43f80658bb480f")
    rows=[];counts=collections.Counter()
    for room in pilots:
        for r in room["placements"]:
            q={"npc":room["npc"],"ordinal":r["ordinal"],"model":r["model"],"free_param_u32":r["free_param_u32"],"body_candidate":r["free_param_u32"]&31,"fabric_candidate":(r["free_param_u32"]>>5)&31,"runtime_verified":False,"material_albedo_candidates":[]};rows.append(q)
            for mat in [v for v in m if v["target"]==r["model"]]:
                for nm,hs in mat["candidate_matches"].items():
                    if not nm.endswith("_Alb"):continue
                    stem=r["model"]+("ReBody"+str(q["body_candidate"]) if nm.startswith("mReBody_") else "ReFabric"+str(q["fabric_candidate"]) if nm.startswith("mReFabric_") else "")
                    hits=[h for h in hs if h["source_stem"]==stem];status="packed_parameter_candidate" if stem!=r["model"] else "base_exact_name"
                    counts["total"]+=1;counts[status if len(hits)==1 else "unresolved"]+=1
                    q["material_albedo_candidates"].append({"material":mat["material"],"texture":nm,"status":status if len(hits)==1 else "unresolved","selected":hits[0] if len(hits)==1 else None,"available":hs})
    assert len(rows)==43 and dict(counts)==dict(total=55,packed_parameter_candidate=39,base_exact_name=16)
    assert [r["model"] for r in rows if not r["material_albedo_candidates"]]==["FtrOfficeClock"]
    out.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8");print(json.dumps(counts))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--inputs",type=Path,required=True);p.add_argument("--textures",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();main(a.inputs,a.textures,a.out)
