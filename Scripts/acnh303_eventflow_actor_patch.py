#!/usr/bin/env python3
"""Experimental ActorIdentifier support for the pinned ACNH tools."""
from pathlib import Path
import argparse, subprocess
from acnh303_eventflow_compiler_patch import apply_text, PIN

DEC_PIN="95f33afe29572649d94b820128d54b5026e1b191"
def check(repo,pin):
    actual=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
    if actual!=pin:raise ValueError("tool revision mismatch")
def replace(repo,path,pairs):
    f=repo/path;s=f.read_text("utf-8")
    for old,new in pairs:
        if s.count(old)!=1:raise ValueError(f"{path}: expected one patch context: {old}")
        s=s.replace(old,new,1)
    f.write_text(s,encoding="utf-8")

def patch(dec,comp):
    check(dec,DEC_PIN);check(comp,PIN)
    f=comp/"compiler/parse.py";f.write_text(apply_text(f.read_text("utf-8")),encoding="utf-8")
    # Quote the complete secondary name, including its argument suffix; compiler
    # reconstructs the binding fields, not merely a string-named static actor.
    pairs=[]
    for kind in ("action","query"):
        old=f"    actor_name = id_({kind}.actor_name[0]) + ('@' + id_({kind}.actor_name[1]) if {kind}.actor_name[1] else '') + ('(' + id_({kind}.actor_name[2]) + ')' if {kind}.actor_name[2] else '')"
        new=f"    secondary = {kind}.actor_name[1] + ('(' + {kind}.actor_name[2] + ')' if {kind}.actor_name[2] else '')\n    actor_name = id_({kind}.actor_name[0]) + ('@' + id_(secondary) if secondary else '')"
        pairs.append((old,new))
    # Handle actor values before scalar formatting, preserving the distinction
    # from a variable with the same name.
    pairs.extend([
        ("    if isinstance(value, Argument):\n        return str(value)\n","    if isinstance(value, ActorMarker):\n        return 'actor(' + repr(value.name) + ', ' + repr(value.secondary_name) + ')'\n    if isinstance(value, Argument):\n        return str(value)\n"),
    ])
    replace(dec,"decompiler/codegen_evfl.py",pairs)
    replace(comp,"compiler/parse.py",[
        ("__base_value = (\n","__actor_value = (__tokkw('actor') + __tokop('LPAREN') + (__toktype('STRING') >> __string) + __tokop('COMMA') + (__toktype('STRING') >> __string) + __tokop('RPAREN')) >> __wrap_result(lambda n, s, e: TypedValue(type=Type('actor'), value=(n[0].value,n[1].value)))\n\n__base_value = (\n    __actor_value |\n"),
        ("| __tokkw_keep('any')) >> __type","| __tokkw_keep('any') | __tokkw_keep('actor')) >> __type"),
    ])
    replace(comp,"bfevfl/container.py",[
        ("            if item.type.type == 'bool':","            if item.type.type == 'actor':\n                values.append(ActorIdentifierContainerItem(item.value))\n            elif item.type.type == 'bool':"),
        ("Container = ContainerContainerItem","class ActorIdentifierContainerItem(_ContainerItem):\n    def __init__(self, value) -> None:\n        assert isinstance(value, tuple) and len(value) == 2 and all(isinstance(x, str) for x in value)\n        parts = [String(s) for s in value]\n        super().__init__([_ContainerItemHeader(12, 2, None), BlockPtrArray(parts), *parts])\n\nContainer = ContainerContainerItem"),
    ])
    # Dynamic actors in the original ACNH encoding have secondary name
    # EntryName(ArgumentName), an argument string pointer and an entry index.
    replace(comp,"bfevfl/flowchart.py",[
        ("queries: Optional[BlockPtrArray[String]], pool: StringPool) -> None:\n        super().__init__(55)","queries: Optional[BlockPtrArray[String]], pool: StringPool, argument_name: str = '', argument_entry: int = 0xFFFF) -> None:\n        super().__init__(55)"),
        ("        self._add_pointer(16, pool.empty)","        self._add_pointer(16, pool[argument_name])"),
        ("            self.buffer.overwrite(pack('uintle:16', 0xFFFF))\n            self.buffer.overwrite(pack('uintle:8', 1))","            self.buffer.overwrite(pack('uintle:16', argument_entry))\n            self.buffer.overwrite(pack('uintle:8', 1))"),
        ("            actors.append(_Actor(actor.name, actor.secondary_name, action_array, query_array, pool))","            argument_name = ''\n            argument_entry = 0xFFFF\n            if actor.secondary_name.endswith(')') and '(' in actor.secondary_name:\n                owner, argument_name = actor.secondary_name[:-1].rsplit('(', 1)\n                matches = [i for i, e in enumerate(entrypoints_) if e.name == owner]\n                if len(matches) != 1 or not argument_name:\n                    raise ValueError('unresolved dynamic actor binding: ' + actor.secondary_name)\n                argument_entry = matches[0]\n            actors.append(_Actor(actor.name, actor.secondary_name, action_array, query_array, pool, argument_name, argument_entry))"),
    ])
    replace(comp,"bfevfl/file.py",[
        ("                    pooled_strings.add(actor.secondary_name)\n","                    pooled_strings.add(actor.secondary_name)\n                    if actor.secondary_name.endswith(')') and '(' in actor.secondary_name:\n                        pooled_strings.add(actor.secondary_name[:-1].rsplit('(', 1)[1])\n"),
    ])

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--decompiler",type=Path,required=True);p.add_argument("--compiler",type=Path,required=True);a=p.parse_args()
    patch(a.decompiler,a.compiler)
