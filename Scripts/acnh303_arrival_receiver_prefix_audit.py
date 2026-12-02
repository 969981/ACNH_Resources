#!/usr/bin/env python3
"""Audit authenticated receiver-vtable windows without treating patterns as completion."""
import argparse
import json
import re
from pathlib import Path

REG = r"x(?:[0-9]|[12][0-9]|30)"
MEM = re.compile(r"\[("+REG+r")(?:, #(-?(?:0x[0-9a-f]+|[0-9]+)))?\]$")
MOV = re.compile(r"("+REG+r"), ("+REG+r")$")
ADD = re.compile(r"("+REG+r"), ("+REG+r"), #((?:0x[0-9a-f]+|[0-9]+))$")
LOAD = re.compile(r"("+REG+r"), (.+)$")
STORE = re.compile(r"(xzr|wzr), (.+)$")
PAIR = re.compile(r"("+REG+r"|xzr), ("+REG+r"|xzr), (.+)$")


def scan_prefix(rows, initial_offset):
    # Track only entry-receiver affine aliases in one straight-line prefix.
    # A branch or unknown instruction ends analysis rather than inventing liveness.
    aliases = {"x0": initial_offset}
    loaded = {}
    calls, stores = [], []
    stop = "window_end"
    for row in rows:
        mnemonic, _, operands = row["instruction"].partition(" ")
        operands = operands.strip()
        def location(s):
            m = MEM.fullmatch(s)
            return aliases[m[1]] + int(m[2] or "0", 0) if m and m[1] in aliases else None
        def assign(dst, offset=None, field=None):
            aliases.pop(dst, None)
            loaded.pop(dst, None)
            if offset is not None:
                aliases[dst] = offset
            if field is not None:
                loaded[dst] = field
        if mnemonic == "mov" and (m := MOV.fullmatch(operands)):
            assign(m[1], aliases.get(m[2]), loaded.get(m[2]))
        elif mnemonic in ("add", "sub") and (m := ADD.fullmatch(operands)):
            src = aliases.get(m[2])
            d = int(m[3], 0) * (1 if mnemonic == "add" else -1)
            assign(m[1], None if src is None else src + d)
        elif mnemonic in ("ldr", "ldur") and (m := LOAD.fullmatch(operands)) and MEM.fullmatch(m[2]):
            assign(m[1], field=location(m[2]))
        elif mnemonic in ("str", "stur") and (m := STORE.fullmatch(operands)) and MEM.fullmatch(m[2]):
            off = location(m[2])
            if off is not None:
                stores.append({"rva": row["rva"], "object_offset": off,
                               "width": 8 if m[1] == "xzr" else 4})
        elif mnemonic == "stp" and (m := PAIR.fullmatch(operands)) and MEM.fullmatch(m[3]):
            off = location(m[3])
            if off is not None:
                for i, reg in enumerate(m.groups()[:2]):
                    if reg == "xzr":
                        stores.append({"rva": row["rva"], "object_offset": off + i*8, "width": 8})
        elif mnemonic in ("bl", "blr"):
            calls.append({"rva": row["rva"], "instruction": row["instruction"],
                          "indirect_loaded_object_offset": loaded.get(operands) if mnemonic == "blr" else None,
                          "x0_receiver_offset": aliases.get("x0")})
            # ABI volatile registers cannot carry receiver or load provenance across a call.
            for k in list(aliases):
                if int(k[1:]) <= 18 or k == "x30": aliases.pop(k)
            for k in list(loaded):
                if int(k[1:]) <= 18 or k == "x30": loaded.pop(k)
        elif mnemonic == "mov" and re.fullmatch(REG+r", sp", operands):
            assign(operands.split(",")[0])
        elif mnemonic in ("stp", "str", "stur") and re.fullmatch(r"(?:x(?:[0-9]|[12][0-9]|30)|xzr)(?:, (?:x(?:[0-9]|[12][0-9]|30)|xzr))?, \[sp(?:, #-?(?:0x[0-9a-f]+|[0-9]+))?\]!?", operands):
            pass  # Stack save only; no receiver alias is modified.
        elif mnemonic in ("add", "sub") and re.fullmatch(r"sp, sp, #(?:0x[0-9a-f]+|[0-9]+)", operands):
            pass
        elif mnemonic == "nop":
            pass
        else:
            stop = "control_or_unmodeled:" + row["rva"] + ":" + mnemonic
            break
    return {"calls": calls, "zero_stores": stores, "stop": stop,
            "callback_load_calls": [c for c in calls if c["indirect_loaded_object_offset"] == 0x20],
            "full_callback_zero_stores": [s for s in stores if s["object_offset"] == 0x20 and s["width"] == 8]}


def audit(report):
    if report.get("schema") != "acnh303-cache-receiver-vtable-v1":
        raise ValueError("unexpected receiver report")
    init = report["initialization"]
    if init["secondary_offset"] != 0x30 or init["allocation_size"] != 0x50:
        raise ValueError("unexpected receiver layout")
    windows = {m["entry_rva"]: m["window"] for m in report["callback_method_windows"]}
    results = []
    for name, offset in (("callback_primary", 0), ("callback_secondary", 0x30)):
        for slot in report["tables"][name]:
            if slot["offset"] < 0: continue
            if not slot["executable"]: break
            target = slot["target_rva"]
            rows = windows[target]
            if not rows or rows[0]["rva"] != target:
                raise ValueError("method window entry mismatch")
            # Bound at the next observed entry; this is not a full function boundary proof.
            later = [int(k, 16) for k in windows if int(k, 16) > int(target, 16)]
            if later: rows = [r for r in rows if int(r["rva"], 16) < min(later)]
            results.append({"table": name, "slot": slot["offset"], "entry_rva": target,
                            "entry_receiver_offset_assumption": offset, **scan_prefix(rows, offset)})
    return {"schema": "acnh303-cache-receiver-prefix-audit-v1", "slots": results,
            "runtime_verified": False, "production_eligible": False,
            "normal_completion_proven": False,
            "limits": "Slot receiver ABI is an assumption. Straight-line prefix only; unmodeled instructions stop analysis. Calls may mutate object contents. Loads identify field provenance, not proven runtime pointer identity. No normal/cancel classification or full CFG coverage."}


def selftest():
    def rows(*instructions):
        return [{"rva": hex(i*4), "instruction": x} for i, x in enumerate(instructions)]
    a = scan_prefix(rows("mov x19, x0", "ldr x8, [x19, #0x20]", "blr x8",
                         "str xzr, [x19, #0x20]", "ret"), 0)
    assert len(a["callback_load_calls"]) == len(a["full_callback_zero_stores"]) == 1
    b = scan_prefix(rows("sub x0, x0, #0x30", "str xzr, [x0, #0x20]"), 0x30)
    assert len(b["full_callback_zero_stores"]) == 1
    c = scan_prefix(rows("ldr x8, [x0, #0x20]", "bl #0x100", "blr x8",
                         "str xzr, [x0, #0x20]"), 0)
    assert not c["callback_load_calls"] and not c["full_callback_zero_stores"]
    d = scan_prefix(rows("b #0x100", "str xzr, [x0, #0x20]"), 0)
    assert not d["full_callback_zero_stores"]
    e = scan_prefix(rows("str wzr, [x0, #0x20]", "stp xzr, xzr, [x0, #0x18]"), 0)
    assert len(e["full_callback_zero_stores"]) == 1
    f = scan_prefix(rows("stp x29, x30, [sp, #-0x10]!", "mov x29, sp",
                         "mov x19, x0", "str xzr, [x19, #0x20]"), 0)
    assert len(f["full_callback_zero_stores"]) == 1
    print("receiver prefix selftest: 6/6")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--selftest", action="store_true")
    args = p.parse_args()
    if args.selftest:
        selftest()
    else:
        if not args.input or not args.out: p.error("input and --out required")
        result = audit(json.loads(args.input.read_text(encoding="utf-8")))
        args.out.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
