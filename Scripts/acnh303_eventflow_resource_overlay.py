#!/usr/bin/env python3
"""Generate a verified resource overlay; never modify the source corpus."""
from __future__ import annotations
import argparse,copy,json,os,tempfile
from collections import Counter
from pathlib import Path
from acnh303_eventflow_raw_types import ROM,require
from acnh303_eventflow_full_writer import read_ir,compile_ir
from acnh303_eventflow_scope_order import traverse
from acnh303_eventflow_product import dependencies,order,product_tree,unpack_product,byml
from acnh303_eventflow_layout_ir import digest
from acnh303_eventflow_pointer_semantics import audit
from acnh303_eventflow_transactions import exact_json
from acnh_formats import parse_byml

def update_order(old,generated):
    """Keep relative order of surviving native dependencies; append new ones."""
    require(len(set(old))==len(old) and len(set(generated))==len(generated),"duplicate dependencies")
    wanted=set(generated);prior=set(old)
    return [x for x in old if x in wanted]+[x for x in generated if x not in prior]

def recalculate(ir):
    require(ir.get("case_order")=="native","native case order required")
    ir=copy.deepcopy(ir)
    for e in ir["entries"]:e["subflows"]=traverse(ir["events"],e["main_event"])[1]
    return ir

def safe_source(s):
    require(type(s)==str and s.endswith(".bfevfl") and "/" not in s and "\\" not in s and "\0" not in s and s not in (".",".."),"flat BFEVFL filename required")
    return s

def load(base):
    resources={}
    for p in sorted(base.glob("*.bfevfl")):
        data=p.read_bytes();ir=read_ir(data,preserve_case_order=True)
        resources[p.name]=(data,ir)
    require(resources,"empty corpus")
    prod=(base/"Info/EventFlowInfoProduct.byml").read_bytes()
    bind=(base/"Info/BindInfo.byml").read_bytes()
    return resources,prod,bind

def overlay(resources,product,bind,plan):
    require(plan.get("schema")=="acnh-eventflow-resource-overlay-v1","plan schema")
    require(plan["product_sha256"]==digest(product) and plan["bind_sha256"]==digest(bind),"stale index files")
    old=unpack_product(parse_byml(product)["root"])
    original_direct=dependencies([ir for _,ir in resources.values()])
    require(set(old)==set(original_direct),"baseline entry mismatch")
    require(all(set(v)==set(order(original_direct,k,"dfs")) for k,v in old.items()),"baseline dependency mismatch")
    current=dict(resources);outputs={};seen=set();changes=[]
    edits=plan["files"];require(type(edits)==list and 0<len(edits)<=1000,"edit count")
    for edit in edits:
        name=safe_source(edit["file"]);require(name not in seen,"duplicate file edit");seen.add(name)
        before=resources.get(name);old_hash=digest(before[0]) if before else None
        require(edit["expected_sha256"]==old_hash,"stale file")
        ir=recalculate(edit["ir"]);require(ir["flowchart"]==Path(name).stem and ir["name"]==Path(name).stem,"file/flow name mismatch")
        if before:require(ir["flowchart"]==before[1]["flowchart"],"renaming existing flow unsupported")
        data=compile_ir(ir);require(exact_json(read_ir(data,preserve_case_order=True),ir),"compiled IR mismatch")
        a=audit(data);require(not a["unknown"] and not a["unregistered_nonzero"],"pointer validation")
        current[name]=(data,ir);outputs[name]=data
        changes.append({"file":name,"before":old_hash,"after":digest(data)})
    # No whole-file deletion in overlay mode. Entry deletions are allowed only
    # when the global graph remains resolvable, and are listed in the receipt.
    all_irs=[ir for _,ir in current.values()];direct=dependencies(all_irs)
    generated={k:order(direct,k,"dfs") for k in direct}
    final={k:update_order(old.get(k,[]),v) for k,v in generated.items()}
    require(all(set(final[k])==set(v) for k,v in generated.items()),"updated dependency mismatch")
    pbytes=byml(product_tree(final))
    require(unpack_product(parse_byml(pbytes)["root"])==final,"product reparse mismatch")
    outputs["Info/EventFlowInfoProduct.byml"]=pbytes
    outputs["Info/BindInfo.byml"]=bind # byte-identical, no alias inference
    updated=[]
    for k in sorted(set(old)|set(final)):
        a=old.get(k);b=final.get(k)
        if a!=b:updated.append({"flow":k[0],"entry":k[1],"before":a,"after":b,
                                "removed":sorted(set(a or [])-set(b or [])),"added":sorted(set(b or [])-set(a or []))})
    receipt={"schema":"acnh-eventflow-resource-overlay-receipt-v1","files":changes,
             "product_before":digest(product),"product_after":digest(pbytes),"bind_sha256":digest(bind),
             "entry_changes":updated,"entries_before":len(old),"entries_after":len(final),
             "dependencies_before":sum(map(len,old.values())),"dependencies_after":sum(map(len,final.values())),
             "ordering_policy":"preserve-survivors-append-dfs","native_order_verified":False,
             "runtime_verified":False,"outputs":{k:digest(v) for k,v in sorted(outputs.items())}}
    return outputs,receipt

def publish(out,outputs,receipt):
    require(not out.exists(),"output exists");out.parent.mkdir(parents=True,exist_ok=True)
    # Stage all bytes before publishing a directory. Require a new path; no
    # replacement of source files. Not a crash-durable filesystem transaction.
    import shutil
    stage=Path(tempfile.mkdtemp(prefix=".eventflow-stage-",dir=out.parent))
    try:
        for k,v in outputs.items():
            p=stage/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(v)
            require(digest(p.read_bytes())==receipt["outputs"][k],"staging digest")
        (stage/"receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        require(not out.exists(),"destination exists")
        os.rename(stage,out)
    finally:
        if stage.exists():shutil.rmtree(stage)

def run(root,out):
    resources,prod,bind=load(root/ROM)
    require(len(resources)==875,"corpus count")
    # New flow calls a real original entry with transitive dependencies.
    direct=dependencies([ir for _,ir in resources.values()])
    target=max(sorted(direct),key=lambda k:len(order(direct,k,"dfs")))
    name="__EVFL_OverlayAudit";file=name+".bfevfl";require(file not in resources,"fixture collision")
    ir={"schema":"acnh-eventflow-semantic-ir-v1","case_order":"native","name":name,"flowchart":name,"actors":[],
        "events":[{"name":"Call","type":"SubFlowEvent","flowchart":target[0],"entrypoint":target[1],"next":None,"params":[]}],
        "entries":[{"name":"Root","main_event":0,"subflows":[],"variables":[],"reserved":0}]}
    # Add an entry to an existing file which calls the new flow. This tests
    # cross-file registration and global transitive dependency regeneration.
    original_name=next(n for n,(_,x) in resources.items() if x["flowchart"]!=target[0])
    raw,changed=resources[original_name];changed=copy.deepcopy(changed);idx=len(changed["events"])
    fresh="__EVFL_OverlayEntry";require(fresh not in {x["name"] for x in changed["entries"]},"fixture entry collision")
    changed["events"].append({"name":"__EVFL_OverlayCall","type":"SubFlowEvent","flowchart":name,"entrypoint":"Root","next":None,"params":[]})
    changed["entries"].append({"name":fresh,"main_event":idx,"subflows":[],"variables":[],"reserved":0})
    plan={"schema":"acnh-eventflow-resource-overlay-v1","product_sha256":digest(prod),"bind_sha256":digest(bind),
          "files":[{"file":file,"expected_sha256":None,"ir":ir},{"file":original_name,"expected_sha256":digest(raw),"ir":changed}]}
    outputs,receipt=overlay(resources,prod,bind,plan)
    old=unpack_product(parse_byml(prod)["root"]);new=unpack_product(parse_byml(outputs["Info/EventFlowInfoProduct.byml"])["root"])
    require(all(new[k]==v for k,v in old.items()),"unrelated entry changed")
    require(len(new)==len(old)+2 and name in new[changed["flowchart"],fresh],"new entry dependency")
    require(outputs["Info/BindInfo.byml"]==bind,"BindInfo changed")
    # A second transaction changes an existing root's dependencies without
    # modifying the corpus. Verify surviving order and stale-plan rejection.
    cur=dict(resources)
    for k,v in outputs.items():
        if k.endswith(".bfevfl"):cur[k]=(v,read_ir(v,preserve_case_order=True))
    second=copy.deepcopy(cur[file][1]);second["events"][0]["flowchart"]=changed["flowchart"];second["events"][0]["entrypoint"]=fresh
    # Cycle in fixture: new -> existing new entry -> new. Set closure finite.
    plan2={"schema":plan["schema"],"product_sha256":digest(outputs["Info/EventFlowInfoProduct.byml"]),"bind_sha256":digest(bind),
           "files":[{"file":file,"expected_sha256":digest(cur[file][0]),"ir":second}]}
    o2,r2=overlay(cur,outputs["Info/EventFlowInfoProduct.byml"],bind,plan2)
    require(r2["entries_after"]==5829 and r2["dependencies_after"]<=receipt["dependencies_after"],"cycle update")
    stale=copy.deepcopy(plan);stale["files"][1]["expected_sha256"]="0"*64
    try:overlay(resources,prod,bind,stale)
    except ValueError as e:require("stale file" in str(e),"unexpected stale-plan failure")
    else:raise ValueError("stale plan accepted")
    out.mkdir(parents=True,exist_ok=False);publish(out/"overlay",outputs,receipt);publish(out/"cycle-overlay",o2,r2)
    report={"schema":"acnh303-eventflow-resource-overlay-audit-v1","original_files":len(resources),"first":receipt,"second":r2,
            "unchanged_original_entries":len(old),"stale_plan_rejected":True,"runtime_verified":False}
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("first","second")},indent=2))
    print(json.dumps({"new_entries":receipt["entries_after"]-receipt["entries_before"],"new_dependencies":receipt["dependencies_after"]-receipt["dependencies_before"],"cycle_dependencies":r2["dependencies_after"]},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("audit");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--out",type=Path,default=Path("artifacts/eventflow-resource-overlay"))
    q=sub.add_parser("apply");q.add_argument("--root",type=Path,default=Path("."));q.add_argument("--plan",type=Path,required=True);q.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="audit":run(a.root,a.out)
    else:
        require(not a.out.exists(),"output exists")
        resources,product,bind=load(a.root/ROM)
        outputs,receipt=overlay(resources,product,bind,json.loads(a.plan.read_text("utf-8")));publish(a.out,outputs,receipt)
