#!/usr/bin/env python3
"""META-094: recover calendar field dispatch; explicit active-row model, not runtime oracle."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

LABELS = (
    ("288","9b4","a80","b4c","c18","ce4","db0","e7c","f48"),
    ("198","354","420","4ec","5b8","684","750","81c","8e8"),
)
EXPECTED = (
    ("5B8BE707","4875E383","66B4A4C1","8B21A26B","80E1DE38","185D9096","A155BC19","61501334","B5A8FC2E"),
    ("F9F86845","EA066CC1","C4C72B83","29522D29","2292517A","BA2E1FD4","0326335B","C3239C76","17DB736C"),
)

def recover_dispatch(code):
    switches = code.split("switch(param_4)")[1:]
    assert len(switches) == 2
    result = []
    for h, labels in enumerate(LABELS):
        switch = switches[h].split("default:",1)[0]
        row = []
        for mode, suffix in enumerate(labels):
            label = "LAB_00a8b" + suffix
            if mode < 8:
                assert label in switch.split("case "+str(mode)+":",1)[1].split("case ",1)[0]
            else:
                assert "case 8:" in switch
                assert "goto "+label+";" in switches[h]
            body = code.split(label+":",1)[1]
            value = re.search(r"piVar18\[-1\] != (-?0x[0-9a-f]+)", body)
            assert value, label
            row.append(f"{int(value.group(1),0)&0xffffffff:08X}")
        result.append(tuple(row))
    assert tuple(result) == EXPECTED
    return tuple(result)

def effective_date(calendar_time):
    # Caller supplies the game's own calendar time, not host wall clock.
    return calendar_time.date() - dt.timedelta(days=int(calendar_time.hour < 5))

def lookup(rows, active_indices, day, hemisphere, mode):
    """Conditional model: active indices must be supplied by an external observer.
    Return row index and raw value; no match is kept distinct from a raw zero.
    """
    if not 0 <= mode <= 8:
        return None, 0
    if hemisphere < 0 or hemisphere > 1:
        hemisphere = 0
    if active_indices is None:
        raise ValueError("runtime active-row set required")
    active = set(active_indices)
    key = "hash_"+EXPECTED[hemisphere][mode]
    for index, row in enumerate(rows):
        if index in active and (day.month,day.day) <= (int(row["hash_287DB05D"]),int(row["hash_D5692BFF"])):
            return index, int(row[key])
    return None, 0

def self_test():
    assert effective_date(dt.datetime(2024,3,1,4,59)) == dt.date(2024,2,29)
    assert effective_date(dt.datetime(2025,1,1,4,59)) == dt.date(2024,12,31)
    assert effective_date(dt.datetime(2025,1,1,5)) == dt.date(2025,1,1)
    rows = [{"hash_287DB05D":1,"hash_D5692BFF":31,"hash_"+EXPECTED[0][0]:3,"hash_"+EXPECTED[1][0]:7},
            {"hash_287DB05D":12,"hash_D5692BFF":31,"hash_"+EXPECTED[0][0]:9,"hash_"+EXPECTED[1][0]:0}]
    d = dt.date(2025,1,31)
    assert lookup(rows,{0,1},d,0,0)==(0,3)
    assert lookup(rows,{0,1},d,1,0)==(0,7)
    assert lookup(rows,{1},d,1,0)==(1,0)
    assert lookup(rows,set(),d,0,0)==(None,0)
    assert lookup(rows,{0},d,2,0)==(0,3)
    assert lookup(rows,{0},d,0,9)==(None,0)
    try:
        lookup(rows,None,d,0,0)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown active rows accepted")

def build(root,out):
    from resource_upgrade_item_metadata import load
    root=root.resolve()
    out=out.resolve()
    rom=root/"e10617820db06889e1638499478da0de_NCA/1"
    if out.is_relative_to(rom) or rom.is_relative_to(out):
        raise ValueError("overlap")
    croot=root/"derived/3.0.3/ghidra12.2/c"
    source=croot/"ae/00a8ae20.c"
    caller=croot/"c0/00a8c014.c"
    code=source.read_text()
    fields=recover_dispatch(code)
    assert "0x65204" in code and "0x650c0" in code
    assert "-0x15180" in caller.read_text()
    meta,rows,blob=load(rom,rom,"SeasonCalendar")
    assert len(rows)==53
    columns={c["crc32"]:c for c in meta["columns"]}
    assert len(columns)==20
    assert set(columns)=={"287DB05D","D5692BFF",*(x for row in fields for x in row)}
    assert all(columns[x]["width_hint"]==1 for row in fields for x in row)
    dispatch=[dict(hemisphere_index=h,mode=m,crc32=x,offset=columns[x]["offset"],width=columns[x]["width_hint"])
              for h,row in enumerate(fields) for m,x in enumerate(row)]
    report=dict(schema="acnh-calendar-dispatch-v1",dispatch=dispatch,raw_rows=rows,
                source_sha256={source.name:hashlib.sha256(source.read_bytes()).hexdigest(),
                               caller.name:hashlib.sha256(caller.read_bytes()).hexdigest(),
                               "SeasonCalendar":hashlib.sha256(blob).hexdigest()},
                active_rows_verified=False,mode_semantics_verified=False,runtime_verified=False)
    out.mkdir(parents=True,exist_ok=False)
    (out/"calendar_dispatch.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("CALENDAR_DISPATCH",json.dumps({k:v for k,v in report.items() if k!="raw_rows"},ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    self_test()
    if a.root is not None and a.out is not None:
        build(a.root,a.out)
    elif a.root is not None or a.out is not None:
        p.error("--root and --out must be supplied together")
    else:
        print("synthetic calendar checks passed")
