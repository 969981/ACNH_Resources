#!/usr/bin/env python3
"""Run actor binding retry, then independently rerun the full corpus."""
from pathlib import Path
import argparse,json,shutil
from acnh303_eventflow_roundtrip import run,ROM

NAMES=("NNPC_Spot_WherearenGarden","SNPC_mnc_02_WherearenGarden","SNPC_mnc_10_WherearenEvent_HouseEdit")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--out",type=Path,default=Path("artifacts/eventflow-actor-retry"))
    p.add_argument("--decompiler",type=Path,required=True)
    p.add_argument("--compiler",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    subset=a.out/"input"
    for n in NAMES:
        path=ROM/(n+".bfevfl")
        target=subset/path;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(a.root/path,target)
    run(subset,a.out/"targeted",a.decompiler,a.compiler)
    shutil.rmtree(subset)
    summary=json.loads((a.out/"targeted/summary.json").read_text("utf-8"))
    print("ACTOR_RETRY",json.dumps(summary["counts"],sort_keys=True),flush=True)
    # Run all resources even if the experimental patch did not solve every case.
    run(a.root,a.out/"full",a.decompiler,a.compiler)
    full=json.loads((a.out/"full/summary.json").read_text("utf-8"))
    if full["sources"]!=875:raise ValueError("full corpus count changed")
    print("FULL_REGRESSION",json.dumps(full["counts"],sort_keys=True),flush=True)
if __name__=="__main__":main()
