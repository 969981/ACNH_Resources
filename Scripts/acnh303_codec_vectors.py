"""Shared, deterministic offline vectors from reference codec and source catalog."""
import argparse,json
from pathlib import Path
from acnh303_item_record_codec import ItemRecord, STACK_LIMITS, denomination_index, denomination_item_id
def generate(catalog,out):
    records=[]
    for raw in ("3412a55a00abcdef","feff000000000000","ffffffffff0000ff","0000000000000000"):
        records.append({"hex":raw,"roundtrip":ItemRecord.decode(bytes.fromhex(raw)).encode().hex()})
    quantities=[]
    for limit in sorted(STACK_LIMITS):
        for q in range(1,limit+1):
            raw="3412a55a00abcdef"
            expected=ItemRecord.decode(bytes.fromhex(raw)).with_ordinary_quantity(q,limit,instance_eligible=True).encode().hex()
            quantities.append({"hex":raw,"limit":limit,"quantity":q,"eligible":True,"expected":expected})
    for raw,limit,q,eligible in [("3412a55a00abcdef",10,0,True),("3412a55a00abcdef",10,11,True),("3412a55a00abcdef",10,1,False),("feff000000000000",10,1,True),("3412a55affabcdef",10,1,True),("3412a55a00abcdef",-1,1,True)]:
        try:ItemRecord.decode(bytes.fromhex(raw)).with_ordinary_quantity(q,limit,instance_eligible=eligible)
        except ValueError:pass
        else:raise AssertionError("expected rejection")
        quantities.append({"hex":raw,"limit":limit,"quantity":q,"eligible":eligible,"expected":None})
    idx=denomination_index(json.loads(catalog.read_text("utf-8")))
    denominations=[{"unit":u,"amount":a,"item_id":i} for (u,a),i in sorted(idx.items())]
    assert len(denominations)==118
    queries=[dict(x) for x in denominations]
    for u,a in [("turnip",11),("bell",1),("unknown",10)]:
        assert (u,a) not in idx
        queries.append({"unit":u,"amount":a,"item_id":None})
    out.write_text(json.dumps({"schema":"acnh303-offline-codec-v1","records":records,"quantities":quantities,
          "denominations":denominations,"queries":queries},indent=2)+"\n",encoding="utf-8")
    print("vectors",len(records),len(quantities),len(queries))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("catalog",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();generate(a.catalog,a.out)
