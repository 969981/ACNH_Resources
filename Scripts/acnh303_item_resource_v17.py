#!/usr/bin/env python3
"""V1.7: original file getter identity, flower column readers and UseCount scope.
Static offline evidence; no record mutation or gameplay writes.
"""
import argparse, hashlib, json, sqlite3, struct, re
from pathlib import Path
from collections import defaultdict
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_itemparam_field_recovery import BASE,crc,candidates
from acnh303_r100_nso_decode import decode
from acnh303_round11_elf_xref import parse_elf,get_bytes_va,adr_target,adrp_target,add_imm
from acnh303_item_resource_v12 import table,dump
from acnh303_item_resource_v14 import locate

def sha(b):return hashlib.sha256(b).hexdigest()
def va(a):return f"0x{a+BASE:08X}"
def rva(a):return int(a,16)-BASE
def query_phenotype(db,kind,genes):
    if len(genes)!=4 or any(type(v) is not int or v not in (0,1,2) for v in genes):
        raise ValueError("four original ternary columns required")
    rows=db.execute("""SELECT plant_id,plant_label,secondary_id_raw,secondary_label,flag_raw
        FROM flower_heredity WHERE plant_kind=? AND gene_column_a=? AND gene_column_b=? AND gene_column_c=? AND gene_column_d=?""",(kind,*genes)).fetchall()
    if len(rows)!=1:raise ValueError("no exact original combination")
    return rows[0]
def phenotype_audit(dbpath,out):
    with sqlite3.connect(dbpath) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        rows=db.execute("SELECT plant_kind,gene_column_a,gene_column_b,gene_column_c,gene_column_d,plant_id,plant_label FROM flower_heredity ORDER BY row_index").fetchall()
        assert len(rows)==270
        bycolor=defaultdict(list)
        for kind,*rest in rows:
            genes=rest[:4];pid,name=rest[4:]
            assert query_phenotype(db,kind,genes)[:2]==(pid,name)
            bycolor[(kind,pid,name)].append(genes)
        assert len(bycolor)==52
        try:query_phenotype(db,"PltFlwTulip",[0,0,0,1])
        except ValueError:pass
        else:raise AssertionError("unused fourth column accepted")
        try:query_phenotype(db,"PltFlwRose",[0,0,0,3])
        except ValueError:pass
        else:raise AssertionError("invalid allele count accepted")
        reverse=[{"kind":k,"plant_id":i,"label":n,"original_ternary_columns":g} for (k,i,n),g in sorted(bycolor.items())]
        dump(out/"flower_phenotype_reverse.json",reverse)
        blue=[x for x in reverse if x["label"]=="PltFlwRose2Blue"]
        assert len(blue)==1
        return {"rows":len(rows),"phenotypes":len(reverse),"blue_rose_original_columns":blue[0]["original_ternary_columns"],"packed_gene_verified":False}
def native(root,previous,out):
    elf,nso,mapped,_,_,_,rel=decode(root)
    es=parse_elf(elf);base=min(x["vaddr"] for x in es)&~4095;ex=[x for x in es if x["flags"]&1]
    start,code=mapped[0];end=start+len(code)
    for i in range(0,len(code),4096):
        b=code[i:i+4096];assert get_bytes_va(elf,ex,base+start+i,len(b))==b
    cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
    def ins(p,l=0,r=96):
        lo=max(start,p-l);hi=min(end,p+r)
        return list(cs.disasm(code[lo-start:hi-start],lo))
    def serial(xs):
        return [{"va":va(i.address),"bytes":bytes(i.bytes).hex(),"instruction":i.mnemonic+" "+i.op_str} for i in xs]
    def win(p,l=16,r=96):return serial(ins(p,l,r))
    def word(p):
        return struct.unpack_from("<I",code,p-start)[0] if start<=p<=end-4 else None
    def valid_rel(r):return r.get("symbol")==0 and r.get("type") in ("RELR",1027)
    ptrs=defaultdict(list)
    for p,r in rel.items():
        if valid_rel(r):ptrs[r.get("addend")].append(p)
    getters=[];use=[]
    for name in ("FgFlowerHeredity.bcsv","FgMainParam.bcsv","UseCount","MegaphoneUseCount","ChangeStickUseCount"):
        for x in previous["string_xrefs"].get(name,[]):
            p=rva(x["site"]);a=rva(x["address"])
            w=word(p);z=word(p+4);q=word(p+8)
            direct=False
            if w is not None and w&31==0:
                if x["form"]=="ADR" and adr_target(w,p)==a and z==0xd65f03c0:direct=True
                elif x["form"]=="ADRP_ADD" and z is not None:
                    ad=add_imm(z)
                    if ad and ad["rn"]==ad["rd"]==0 and adrp_target(w,p)+ad["imm"]==a and q==0xd65f03c0:direct=True
            row={"name":name,"site_va":va(p),"string_or_alias_va":va(a),"form":x["form"],"exact_return_getter":direct,"context":win(p,32,160)}
            if name.endswith(".bcsv"):
                tables=[]
                if direct:
                    for s in ptrs[p]:
                        neighbors=[]
                        for off in range(-64,73,8):
                            r=rel.get(s+off,{})
                            t=r.get("addend")
                            if valid_rel(r) and isinstance(t,int) and start<=t<end:
                                neighbors.append({"offset_from_getter_slot":off,"slot_va":va(s+off),"target_va":va(t),"entry":win(t,0,64)})
                        tables.append({"getter_slot_va":va(s),"neighbors":neighbors,"vtable_identity_proven":False})
                row["relocated_function_pointer_slots"]=tables;getters.append(row)
            else:use.append(row)
    assert any(x["name"]=="FgFlowerHeredity.bcsv" for x in getters)
    assert any(x["name"]=="UseCount" for x in use)
    raw,cols,rows,_=table(root,"FgFlowerHeredity")
    keys={int(h,16) for h in cols}
    # Exact CRC of original identifier strings and typed declaration strings only.
    names=defaultdict(list)
    rx=re.compile(rb"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_ ]{0,100}\x00")
    for seg,data in mapped[1:]:
        for m in rx.finditer(data):
            name=m.group()[:-1].decode("ascii")
            if crc(name) in keys:names[f"{crc(name):08X}"].append({"name":name,"va":va(seg+m.start())})
    hits=defaultdict(list)
    for h,reg,a,b in candidates(code,keys):
        p=start+a;q=start+b;regnames={f"w{reg}",f"x{reg}"}
        xs=ins(p,0,b-a+128)
        clean=True;compares=[]
        for i in xs:
            if p<i.address<q:
                try:clean &= not bool(regnames & {i.reg_name(r) for r in i.regs_access()[1]})
                except Exception:clean=False
                if i.mnemonic.startswith(("b","ret","cb","tb")):clean=False
            elif i.address>q:
                if i.mnemonic=="cmp" and any(re.search(r"\b"+r+r"\b",i.op_str) for r in regnames):compares.append(va(i.address))
                try:
                    if regnames & {i.reg_name(r) for r in i.regs_access()[1]}:break
                except Exception:break
                if i.mnemonic.startswith(("b","ret","cb","tb")):break
        hits[f"{h:08X}"].append({"movz":va(p),"movk":va(q),"clean_pair":clean,"compare_before_clobber":compares,"context":serial(xs),"table_consumer_proven":False})
    # Native string references are not automatically item record readers.
    dump(out/"flower_loader_native_evidence.json",{"code_sha256":sha(code),"file_getters":getters,"use_count_anchors":use,"field_name_candidates":dict(names),"field_hash_candidates":dict(hits),"runtime_verified":False})
    return {"file_getters":[{"name":x["name"],"site":x["site_va"],"exact_return_getter":x["exact_return_getter"],"slots":[t["getter_slot_va"] for t in x["relocated_function_pointer_slots"]]} for x in getters],"use_count_sites":[{"name":x["name"],"site":x["site_va"],"context":x["context"]} for x in use if x["name"]=="UseCount"],"field_hash_hits":{h:len(v) for h,v in hits.items()},"field_compare_hits":{h:sum(x["clean_pair"] and bool(x["compare_before_clobber"]) for x in v) for h,v in hits.items()},"exact_crc_string_candidates":dict(names),"new_native_consumer_proof":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("root","inputs","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    db=locate(a.inputs,"item_instance_v16.sqlite3");m=json.loads(locate(a.inputs,"manifest.json").read_text())
    assert m["schema"]=="acnh-item-resource-v1.6" and sha(db.read_bytes())==m["flower"]["database_sha256"]=="b6fdf2d169bd2ee1af2d70c5671102ae489a269a00f9ab6e5c631488008e0b7b"
    previous=json.loads(locate(a.inputs,"instance_native_evidence.json").read_text())
    report={"schema":"acnh-item-resource-v1.7","phenotype":phenotype_audit(db,a.out),"native":native(a.root,previous,a.out),"runtime_verified":False}
    dump(a.out/"manifest.json",report);print(json.dumps(report,ensure_ascii=False))
