#!/usr/bin/env python3
"""Apply narrowly scoped experimental AnyType compatibility patch to pinned compiler."""
from pathlib import Path
import argparse, subprocess

PIN="821b2b5f4e7c31ccdf46a7743ccfcd0e3219a4f8"
REPLACEMENTS=(
    ("if param_type != vardef.type:", "if param_type != vardef.type and AnyType not in (param_type, vardef.type):"),
    ("if value is not None and type_ != value.type:", "if value is not None and type_ != value.type and type_ != AnyType:"),
    ("if actual_type != AnyType and expected_type != actual_type:", "if actual_type != AnyType and expected_type != AnyType and expected_type != actual_type:"),
    ("        verify_params(name, body_root, params)\n", "        # Infer concrete storage type from an explicit default; leave unknowns untouched.\n        params = [(p, v.type if t == AnyType and v is not None else t, v) for p, t, v in params]\n        verify_params(name, body_root, params)\n"),
)
def apply_text(s):
    for old,new in REPLACEMENTS:
        if s.count(old)!=1: raise ValueError("pinned patch context mismatch: "+old)
        s=s.replace(old,new,1)
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("compiler",type=Path);a=p.parse_args()
    head=subprocess.check_output(["git","-C",str(a.compiler),"rev-parse","HEAD"],text=True).strip()
    if head!=PIN: raise ValueError("compiler revision mismatch")
    f=a.compiler/"compiler/parse.py"
    f.write_text(apply_text(f.read_text(encoding="utf-8")),encoding="utf-8")
if __name__=="__main__":main()
