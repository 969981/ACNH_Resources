#!/usr/bin/env python3
"""Read-only parasol model/texture evidence; no synthetic icon substitution."""
import argparse,hashlib,json
from pathlib import Path
import acnh_formats as af
from probe_acnh_babybed_textures import NCA,nested_files,valid_bntx_slices,parse_bntx
SOURCES={
 "FtrWherearenParasol":"d71e1a7295d7162d246e81129cde2c36bc5d9191",
 "FtrWherearenParasolReBody0":"617ab01a3c76dd68f2f3c7a7b6c0dc8ef0d681b2",
 "FtrWherearenParasolReBody1":"9d1a6c6e8c3ad86eb455b64c7aee3f27665e8d54"}
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def run(root,out):
    out.mkdir(parents=True,exist_ok=False);records=[]
    for stem,expected in SOURCES.items():
        path=Path(NCA)/"1"/"Model"/(stem+".Nin_NX_NVN.zs")
        data=(root/path).read_bytes()
        assert gitsha(data)==expected,(stem,gitsha(data),expected)
        leaves=[]
        for label,raw in nested_files(data,str(path),af):
            kind=af.detect(raw)
            slices=[(0,raw)] if kind=="bntx" else list(valid_bntx_slices(raw))
            textures=[];errors=[]
            for off,bntx in slices:
                try:
                    names=parse_bntx(bntx)
                except (ValueError,UnicodeError) as exc:
                    errors.append({"offset":off,"error":str(exc)});continue
                textures.append({"offset":off,"bntx_sha256":sha(bntx),"native_textures":names})
            leaves.append({"name":label,"kind":kind,"magic":raw[:16].hex(),"size":len(raw),"sha256":sha(raw),"bntx":textures,"bntx_parse_errors":errors})
        assert leaves
        records.append({"stem":stem,"path":str(path),"git_blob_sha1":expected,"compressed_sha256":sha(data),"compressed_size":len(data),"leaves":leaves})
    report={"schema":"acnh303-parasol-native-model-evidence-v1","item_id":14735,"sources":records,
            "decompressed_source_count":len(records),"texture_names_count":sum(len(t["native_textures"]) for r in records for l in r["leaves"] for t in l["bntx"]),
            "pixel_verified":False,"composite_icon_rendered":False,"sku_enabled":False}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_NATIVE",json.dumps(report,ensure_ascii=False,separators=(",",":")))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();run(a.root,a.out)
