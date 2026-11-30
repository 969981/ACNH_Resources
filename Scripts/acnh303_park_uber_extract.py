#!/usr/bin/env python3
import argparse,hashlib,json
from pathlib import Path
from acnh303_parasol_material_v2 import walk,SHADER_BLOB
from acnh303_parasol_model_evidence import NCA,gitsha
def run(root,out):
    p=root/NCA/"1"/"Shader/Park_UBER_All.Nin_NX_NVN.szs"
    raw=p.read_bytes();assert gitsha(raw)==SHADER_BLOB
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for member,b in walk(raw,p.name):
        rows.append({"member":member,"magic":b[:8].hex(),"size":len(b),"sha256":hashlib.sha256(b).hexdigest()})
        if b[:4]==b"FSHA":
            assert not (out/"Park_UBER.bfsha").exists(),"ambiguous FSHA members"
            (out/"Park_UBER.bfsha").write_bytes(b)
    (out/"source.json").write_text(json.dumps({"source_git_blob":SHADER_BLOB,"members":rows},indent=2)+"\n","utf-8")
    print("PARK_UBER_SOURCE",json.dumps(rows))
    assert (out/"Park_UBER.bfsha").is_file(),"no standalone FSHA member"
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--root",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    v=a.parse_args();run(v.root,v.out)
