#!/usr/bin/env python3
"""Read-only ACNH 3.0.3 EventFlow corpus conversion and verification."""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from acnh303_asset_batch import parse_evfl
from acnh303_airport_eventflow_audit import parse as independent_parse, verify_existing
from acnh_formats import parse_byml

ROM = Path("e10617820db06889e1638499478da0de_NCA/1/EventFlow")
OLD = Path("UnPack/1/EventFlow")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                               indent=2, allow_nan=False) + "\n", encoding="utf-8")


def edges(e):
    if e["type"] == "SwitchEvent":
        return [(str(c["value"]), c["target"]) for c in e["cases"]]
    if e["type"] == "ForkEvent":
        return [("fork", n) for n in e["forks"]] + [("join-reference", e["join"])]
    return [("next", e["next"])] if "next" in e else []


def graph_outputs(out, rel, g):
    dump(out / "graphs" / rel.with_suffix(".json"), g)
    lines = ["digraph EventFlow {"]
    ir = ["# " + g["flowchart_name"], "# Static node IR; not executable source."]
    for ep in g["entrypoints"]:
        ir.append("entry " + json.dumps(ep, ensure_ascii=False, sort_keys=True))
    for e in g["events"]:
        i = e["index"]
        label = str(i) + " " + e.get("action", e.get("query", e["type"]))
        lines.append(f"  n{i} [label={json.dumps(label, ensure_ascii=False)}];")
        ir.append("node " + json.dumps(e, ensure_ascii=False, sort_keys=True))
        for kind, target in edges(e):
            if target is not None:
                if not 0 <= target < len(g["events"]):
                    raise ValueError("edge outside graph")
                style = ',style=dashed' if kind == "join-reference" else ''
                lines.append(f"  n{i} -> n{target} [label={json.dumps(kind)}{style}];")
    lines.append("}")
    for folder, suffix, data in (("dot", ".dot", lines), ("ir", ".txt", ir)):
        p = out / folder / rel.with_suffix(suffix)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(data) + "\n", encoding="utf-8")


def decompile(tool, source, target, functions):
    target.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(tool.resolve() / "main.py"), "--out-dir",
           str(target.resolve())]
    if functions:
        cmd += ["--functions", str(functions.resolve())]
    cmd.append(str(source.resolve()))
    try:
        p = subprocess.run(cmd, cwd=tool, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=45)
        result = target / (source.stem + ".evfl.txt")
        ok = p.returncode == 0 and result.is_file() and result.stat().st_size > 0
        return {"status": "ok" if ok else "failed", "returncode": p.returncode,
                "diagnostic": (p.stdout + p.stderr)[-3000:] if not ok else ""}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "diagnostic": str(exc)}


def run(root, out, tool=None, functions=None):
    if out.exists() and any(out.iterdir()):
        raise ValueError("output must be empty; use a fresh directory")
    out.mkdir(parents=True, exist_ok=True)
    source = root / ROM
    if not source.is_dir():
        raise ValueError("source directory absent")
    files = sorted(p for p in source.rglob("*") if p.is_file())
    rows, graphs, calls = [], {}, []
    operations = collections.Counter()
    declarations = collections.Counter()
    for p in files:
        rel = p.relative_to(source)
        row = {"source": rel.as_posix(), "status": "failed"}
        rows.append(row)
        try:
            raw = p.read_bytes()
            row.update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            prior = root / OLD / rel.with_suffix(".json")
            old = json.loads(prior.read_text("utf-8"))
            if old["sha256"] != row["sha256"] or old["size"] != len(raw):
                raise ValueError("prior JSON source hash/size mismatch")
            if p.suffix.lower() == ".bfevfl":
                g = parse_evfl(raw)
                row["prior_graph_equal"] = g == old["graph"]
                graph_outputs(out, rel, g)
                row.update(events=len(g["events"]), entrypoints=len(g["entrypoints"]),
                           flowchart=g["flowchart_name"])
                try:
                    q = independent_parse(raw)
                    # Case order is non-semantic; both parsers retain numeric case keys.
                    for node in q["events"]:
                        if "cases" in node:
                            node["cases"].sort(key=lambda c: c["value"])
                    report = verify_existing(q, g)
                    row["independent"] = report
                    row["independent_status"] = ("mismatch" if report["scalar_param_differences"]
                                                 else "ok")
                except Exception as exc:
                    row["independent_status"] = "failed"
                    row["independent_error"] = str(exc)
                name = g["flowchart_name"]
                if name in graphs:
                    raise ValueError("duplicate flowchart identity: " + name)
                graphs[name] = g
                for a in g["actors"]:
                    for kind, key in (("action", "actions"), ("query", "queries")):
                        for op in a[key]:
                            declarations[(a["identifier"], kind, op)] += 1
                for e in g["events"]:
                    for kind in ("action", "query"):
                        if kind in e:
                            operations[(e["actor"], kind, e[kind])] += 1
                    if e["type"] == "SubFlowEvent":
                        calls.append({"source": name, "index": e["index"],
                                      "target": e["flowchart"] or name,
                                      "entrypoint": e["entrypoint"]})
                if tool:
                    row["decompiler"] = decompile(tool, p, out / "decompiled" / rel.parent, functions)
                if not row["prior_graph_equal"]:
                    raise ValueError("prior graph mismatch")
            elif p.suffix.lower() == ".byml":
                tree = parse_byml(raw)
                dump(out / "info" / rel.with_suffix(".json"), tree)
                if tree != old["tree"]:
                    raise ValueError("prior BYML mismatch")
            else:
                raise ValueError("unsupported source format (including timelines if present)")
            row["status"] = "ok"
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        print(rel.as_posix(), row["status"], flush=True)
    for c in calls:
        target = graphs.get(c["target"])
        c["resolution"] = ("missing_flow" if target is None else
                           "resolved" if any(e["name"] == c["entrypoint"] for e in target["entrypoints"])
                           else "missing_entry")
    keys = sorted(set(operations) | set(declarations))
    dump(out / "operations.json", [{"actor": a, "kind": k, "name": n,
         "declarations": declarations[(a,k,n)], "node_references": operations[(a,k,n)]}
         for a,k,n in keys])
    dump(out / "subflows.json", calls)
    primary = sum(r["status"] == "ok" for r in rows)
    independent = collections.Counter(r.get("independent_status", "not_applicable") for r in rows)
    decompiled = collections.Counter(r.get("decompiler", {}).get("status", "not_attempted") for r in rows)
    summary = {"schema": "acnh303-eventflow-core-v1", "sources": len(rows),
               "flowcharts": len(graphs), "primary_ok": primary,
               "events": sum(len(g["events"]) for g in graphs.values()),
               "entrypoints": sum(len(g["entrypoints"]) for g in graphs.values()),
               "independent": dict(independent), "decompiler": dict(decompiled),
               "subflow_resolution": dict(collections.Counter(c["resolution"] for c in calls)),
               "typed_decompiler": bool(functions), "runtime_verified": False, "files": rows}
    dump(out / "manifest.json", summary)
    print(json.dumps({k:v for k,v in summary.items() if k != "files"}, indent=2))
    return (0 if rows and primary == len(rows) and not independent["failed"]
            and not independent["mismatch"] and not decompiled["failed"]
            and all(c["resolution"] == "resolved" for c in calls) else 1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--out", type=Path, default=Path("artifacts/eventflow-core"))
    p.add_argument("--decompiler", type=Path)
    p.add_argument("--functions", type=Path)
    a = p.parse_args()
    if a.functions and not a.functions.is_file():
        p.error("functions CSV does not exist")
    sys.exit(run(a.root, a.out, a.decompiler, a.functions))
