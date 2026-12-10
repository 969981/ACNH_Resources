# EventFlowCore V2.5 — append-only detached node builder

V2.4 CI 46544731499 / artifact 15438387101: 874 applicable files passed, 1 skipped, 871 renames, 553 individual deletes, 3496 additions, 871 delete-all tests, 779 null-container creation tests. Exact reverse verified. No game-runtime proof.

V2.5 appends ActionEvent, SwitchEvent or SubFlowEvent using an observed event template. Reuses existing actor/action/query declaration indices and observed typed parameters; copies the entire original event array to a newly allocated array, preserving all original indices. Clones parameter containers, dictionary records, typed item payloads and external strings, and copies Switch case arrays. Retires relocation slots of the old event array, updates flowchart event array pointer/count, adds pooled node names, rebuilds RELT. Pointer provenance separates original targets (rebased if in STR) from new allocated objects. Existing entries and their SubFlow index lists remain unchanged because appended nodes are detached from existing roots. Optional next/case targets may reference original or newly appended indices; switch case value domain must match the template. No arbitrary new actor declarations, native ABI validation, incoming edge rewiring, entry creation, deletion or compaction. Pool appends do not assert original sort order. Template argument values may depend on scope, so do not execute test nodes.

Validation: full graph equals original plus expected new nodes; all typed parameters preserved; raw entry metadata and actor binding semantics unchanged; relocation slot map and classification complete; undo restores exact SHA256 using V2.4 layout receipt, never stores whole original file. CI samples one existing template of each applicable kind per file, with terminal next for Action/SubFlow. Tests are static, not game runtime.

Plan example (template index illustrative):
```json
{"schema":"acnh-eventflow-node-plan-v1","source_sha256":"<actual hash>","nodes":[{"template":0,"name":"NewEvent","next":null}]}
```
```
python Scripts/acnh303_eventflow_node_builder.py append --input original.bfevfl --plan plan.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_node_builder.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
python Scripts/acnh303_eventflow_node_builder.py audit
```
Next: explicit incoming edge edits, SubFlow index updates preserving original extras, new actor declarations and observed signature checks, entrypoint creation.
