# EventFlowCore V1.2 — observed function type candidates

V1.1 CI 46435575719 passed conversion, SQLite and publish. Generated commit cea2dc5d04c2e5c00d0228117692f13789635752. SQLite reports 875 flows, 66,521 nodes, 5,827 entries, 2,107 actor instances, 14,459 declarations, 88,557 edges, 9,154 SubFlows, 127 BindInfo rows, 8,000 product dependency rows, 74,307 reachable-node rows, 11,861 entry-call rows, 2,333 operation/actor usage combinations, 13,002 bound-usage join rows (including original duplicate bindings). Integrity ok, no foreign-key errors. Product dependency closure comparison: 5,704 exact, 123 entries with extra original dependencies, zero missing. Static traversal is not a native execution proof.

V1.2 observes actual serialized parameter values per (kind, operation). It records actor and flow usage, parameter presence, representation type, variant key sets and observed numeric switch cases. JSON string values are not promoted to typed CSV because the existing serializer may erase Argument subclasses or encode nonfinite floats as strings. Arrays and objects remain untyped. Boolean/int/float are distinguished; required here means present in every observed call, NOT native-required. No type inference is propagated across BindInfo aliases. A CSV candidate is emitted only for a uniform complete set of conservative scalar parameters (including empty sets); other operations are left to the upstream decompiler. Query intN is a tool cardinality hint derived from observed maximum branch value, not a recovered return type or enum. Native ABI, optional defaults and legal return domain remain unknown.

Reproduce:

    python Scripts/acnh303_eventflow_types.py --db derived/3.0.3/eventflow_core/eventflow.sqlite3
    python -m unittest discover -s Scripts -p test_acnh303_eventflow_types.py

Optional experiment with pinned upstream decompiler as in V1:

    python Scripts/acnh303_eventflow_types.py --out artifacts/eventflow-types-experiment --db derived/3.0.3/eventflow_core/eventflow.sqlite3 --decompiler .eventflow-decompiler

Outputs: observations.json, unused_declarations.json, functions.candidate.csv, dependency_extras.json (all 123 entries), summary.json, optional candidate_decompile.json and separate experimental texts. CI publishes a separate artifact, not overwriting the verified untyped corpus. Exit code and nonempty output do not prove semantic equivalence. Compiler round-trip remains future work. The new workflow reads the previously validated database from the PR branch and uses the original BFEVFL source for candidate decompile. No native functions are invoked.
