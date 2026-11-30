#!/usr/bin/env python3
"""Decode 3 original parasol BNTX containers into material texture PNG candidates.
Do not equate converter ordering with BRTI index or texture pixels with composite icons."""
import argparse,hashlib,json,shutil,tempfile
from pathlib import Path
from acnh303_babybed_texture_export import extract,convert
from acnh303_parasol_model_evidence import SOURCES,gitsha,NCA
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(root,wimgt,out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"acnh303-parasol-material-pixels-v1","item_id":14735,"sources":[],"errors":[],
            "native_material_binding_verified":False,"composite_icon_rendered":False,"sku_enabled":False}
    for stem,expected in SOURCES.items():
        rel="Model/"+stem+".Nin_NX_NVN.zs"
        p=root/NCA/"1"/rel
        source={"stem":stem,"source":str(p.relative_to(root)),"bntx":[]}
        report["sources"].append(source)
        try:
            raw,embedded=extract(p,rel)
            assert gitsha(raw)==expected and len(embedded)==1
            source.update(source_sha256=hashlib.sha256(raw).hexdigest(),git_blob_sha1=expected)
            for i,b in enumerate(embedded):
                native=b["native_textures"]
                assert len(native)==4
                record={"native_brti":native,"bntx_sha256":hashlib.sha256(b["bntx_bytes"]).hexdigest(),"pngs":[]}
                source["bntx"].append(record)
                with tempfile.TemporaryDirectory(prefix="parasol-bntx-") as d:
                    images=convert(wimgt,b["bntx_bytes"],Path(d),180)
                    if len(images)!=len(native):
                        raise ValueError(f"decoder output count {len(images)} != {len(native)}")
                    # Match dimensions only to find candidates. Same-sized textures remain ambiguous.
                    for j,(png,raster,meta) in enumerate(images):
                        name=f"{stem}/texture_{j:03d}.png"
                        dst=out/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(png,dst)
                        matches=[n["name"] for n in native if (n["width"],n["height"])==(meta["width"],meta["height"])]
                        if not matches:raise ValueError("decoded PNG dimensions do not match native texture")
                        assert sha(dst)==meta["sha256"]
                        record["pngs"].append({"path":name,"sha256":sha(dst),"width":meta["width"],"height":meta["height"],
                            "decoder_output_name":png.name,"pixel_decode":raster["pixel_decode"],"dimension_match_candidates":matches,
                            "brti_name_binding_verified":False})
            source["status"]="decoded"
        except Exception as e:
            source["status"]="failed";report["errors"].append({"stem":stem,"error":str(e)})
    report["exported_png_count"]=sum(len(b["pngs"]) for s in report["sources"] for b in s["bntx"])
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("ADB_PARASOL_PIXELS",json.dumps(report,ensure_ascii=False,separators=(",",":")))
    assert not report["errors"] and report["exported_png_count"]==12
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("root","wimgt","out"):a.add_argument("--"+n,type=Path,required=True)
    v=a.parse_args();run(v.root,v.wimgt,v.out)
