#!/usr/bin/env python3
"""R14D read-only native support furniture FSKL audit; no semantic height claims."""
import argparse, collections, hashlib, json, re, subprocess, sys
from pathlib import Path
from acnh303_media_l3 import find_leaf, NCA
from acnh303_round24_real_skeleton import read_model_leaf
from acnh_formats import decompress, detect, parse_sarc

SUPPORT = ["FtrWoodenChest","FtrCardboard","FtrRattanTableS","FtrIronTableM","FtrAntiqueConsole","FtrWoodenTableS","FtrRattanTableM","FtrLogStoolL","FtrWoodenTableM","FtrRefrigeratorMini","FtrBlockStoolS","FtrIronwoodCupboard","FtrAntiqueTableS","FtrFireplace","FtrToolcart","FtrAmeretroCounter","FtrLogStoolS","FtrOutdoortableM","FtrTableCollage","FtrCuteTableS","FtrDrawingTable","FtrOrientalTableM","FtrOrientalChest","FtrWashingmachineDrum","FtrKitchenOven","FtrWoodenTableMini","FtrIceTableL","FtrWoodenTableL","FtrBlockChest","FtrLogTableLRound","FtrIronwoodKitchen","FtrBambooChairL","FtrOfficeTable","FtrFloat","FtrIronwoodTableM","FtrZodiacCancer","FtrGoldCoffin","FtrKitchenIsland","FtrBlockShelf","FtrKitchenFlame","FtrSchoolTableS","FtrStoneChair","FtrIceCounter","FtrLogShelf","FtrFruitsTableS","FtrBoyBox","FtrBambooStool","FtrIronwoodChairS","FtrStoneTable","FtrCoolTableM","FtrIronwoodServingcart","FtrBeddesk","FtrIrongardenTable","FtrWoodenStoolS","FtrPirateBarrel","FtrGardenTableNatural","FtrAmeretroTableS","FtrEffectorrack","FtrIronwoodChest","FtrCardboardTableL","FtrSafebox","FtrScreenWoodM","FtrCoolTableS","FtrDiningtableJapan","FtrOutdoorchairM","FtrMushroomPulpwood","FtrIronwoodTableL","FtrBlockTableL","FtrServingcart","FtrFishSuzuki","FtrFishHirame","FtrFishMaguro","FtrAntiqueTableL","FtrGardenTable","FtrOutdoorKitchen","FtrVintageChest","FtrJuicecase","FtrTableStainless","FtrKitchenStainless","FtrElegantTableM","FtrCountryLowBoard","FtrTVtray","FtrRecordbox","FtrBoyTableL","FtrCushionJapanPile","FtrSchoolTeachertable","FtrShellTableL","FtrAmeretroTableM","FtrMushroomTableL","FtrSanrioKtyTableL","FtrSanrioPppTableS","FtrSanrioCnmTableS","FtrSanrioCnmStoolS","FtrSanrioMymTableS","FtrSanrioKkkTableS","FtrSanrioKkkChairL","FtrScreenWoodS","FtrCountryKitchen","FtrNordicTableL","FtrVintageTableM","FtrMessyTableM","FtrNordicLowBoard","FtrKitchenCompact","FtrLowtableJapan","FtrLowboardJapan","FtrSFCulture","FtrOfficeCabinet","FtrDreamyShelf","FtrPatchworkTableM","FtrRobotarm"]
PILOT = "FtrOfficeTable FtrIronTableM FtrDrawingTable FtrRefrigeratorMini FtrKitchenFlame FtrIronwoodTableM FtrIronwoodCupboard".split()
ANT = "FtrFuton FtrBambooBasket FtrBambooCarstop FtrIrori FtrBambooCandle FtrCushionJapanPile FtrCushionJapan FtrScreenByoubu".split()
PIN = {"FtrCardboard":"c73a55327714a15c1736365d35153060e3cb71ec","FtrWoodenChest":"4ad44707dcc472a0c5e717783895899729fd3e20","FtrIronTableM":"8142f9fb32cd431425af417875f0ab949d7d4c9b","FtrOfficeTable":"ce4fce3a77c9e0ed09f69bc71b7c8a037e39cea6","FtrDrawingTable":"4d48467360a5d467c3e9ac2a78d7ee0392aa800b","FtrRefrigeratorMini":"ebed0f81886bc05e3512ad2b9da38b2012ffe4b3","FtrKitchenFlame":"69e21efcaeadfe08e5b8b8b615c070aea4f89f2f","FtrIronwoodTableM":"9bce8fddbfb4b55527e38ee199bc8829d8e7a84e","FtrIronwoodCupboard":"f460c4f28884dbb357d09fa2e4c23a96f56a4f15"}
PREFIX=NCA+"/1/Model/"
SUFFIX=".Nin_NX_NVN.zs"
MATCH=re.compile(r"locator|(^|[_ .-])loc([_ .-]|$)|put|place|support|table|top|surface|attach|joint",re.I)
VAR=re.compile(r"(?:(?:Re)?Body\d+|(?:Re)?Pattern\d+|(?:Re)?Color\d+)(?:[_A-Za-z0-9]*)?")
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()
def save(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def inventory():
    paths=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","--",PREFIX],text=True).splitlines()
    names=sorted(set(SUPPORT+ANT))
    rows={}
    for name in names:
        candidates=[]
        for path in paths:
            if not path.startswith(PREFIX) or not path.endswith(SUFFIX):continue
            stem=path[len(PREFIX):-len(SUFFIX)]
            if stem==name or (stem.startswith(name) and VAR.fullmatch(stem[len(name):])):candidates.append(path)
        base=PREFIX+name+SUFFIX
        rows[name]={"base":base if base in candidates else None,"variants":[p for p in candidates if p!=base]}
    return rows
def members(raw,name,depth=0):
    if depth>5:raise ValueError("depth")
    kind=detect(raw)
    if kind in ("zstd","yaz0"):
        b,_=decompress(raw); yield from members(b,name,depth+1)
    elif kind=="sarc":
        _, entries=parse_sarc(raw)
        for member,b in entries:
            yield from members(b,name+"/"+member,depth+1)
    else:
        yield {"name":name,"kind":kind,"magic":raw[:16].hex(),"size":len(raw),"sha256":sha(raw)}
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["prepare","audit"]);p.add_argument("--out",default="room-r14d-output");a=p.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    assert len(SUPPORT)==len(set(SUPPORT))==110 and set(PILOT)<=set(SUPPORT)
    inv=inventory();save(out/"inventory.json",inv)
    if a.mode=="prepare":
        # Select the base if present, otherwise one variant for first-pass structural evidence.
        chosen=[v["base"] or (v["variants"][0] if v["variants"] else None) for v in inv.values()]
        print("\n".join("/"+p for p in sorted(set(x for x in chosen if x))))
        return
    rows=[]
    for name,v in inv.items():
        path=v["base"] or (v["variants"][0] if v["variants"] else None)
        row={"model":name,"support_model":name in SUPPORT,"pilot_support":name in PILOT,"ant00":name in ANT,"path":path,"runtime_verified":False,"native_support_height":None}
        if not path:
            row["status"]="no_matching_path";rows.append(row);continue
        try:
            raw=Path(path).read_bytes();row.update(source_bytes=len(raw),source_sha256=sha(raw),git_blob_sha1=gitsha(raw))
            if v["base"] and name in PIN and row["git_blob_sha1"]!=PIN[name]:raise ValueError("pinned source blob mismatch")
            row["members"]=list(members(raw,path)); row["models"]=[];row["rejected"]=[]
            for leaf in find_leaf(raw,path):
                if leaf["format"]!="bfres":continue
                try:
                    m=read_model_leaf(leaf["data"],leaf["source_member"])
                    m["lexical_locator_candidates"]=[b for b in m["bones"] if MATCH.search(b["name"])]
                    row["models"].append(m)
                except Exception as e:row["rejected"].append({"member":leaf["source_member"],"error":str(e)})
            row["status"]="skeleton_validated" if row["models"] else "no_valid_skeleton"
        except Exception as e:row.update(status="source_error",error=str(e))
        rows.append(row)
    support=[r for r in rows if r["support_model"]];pilot=[r for r in rows if r["pilot_support"]]
    summary={"schema":"room-r14d-first-fmdl-fskl-v1","support_count":len(support),"support_status":dict(collections.Counter(r["status"] for r in support)),"pilot_count":len(pilot),"pilot_status":dict(collections.Counter(r["status"] for r in pilot)),"ant00_status":dict(collections.Counter(r["status"] for r in rows if r["ant00"])),"bone_records":sum(len(m["bones"]) for r in rows for m in r.get("models",[])),"native_height_verified":0,"runtime_verified":False,"limitations":["One selected file per model, first FMDL per BFRES leaf","Variant identity is candidate, not runtime selection","Locator names and local transforms are not verified support heights"]}
    save(out/"audit.json",rows);save(out/"summary.json",summary)
    files=sorted(out.glob("*.json"));(out/"SHA256SUMS.txt").write_text("".join(sha(p.read_bytes())+"  "+p.name+"\n" for p in files))
    print(json.dumps(summary)); assert any(r["status"]=="skeleton_validated" for r in pilot),"No actual pilot skeleton parsed"
if __name__=="__main__":main()
