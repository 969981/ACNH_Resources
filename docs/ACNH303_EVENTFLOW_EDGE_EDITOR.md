# EventFlowCore V2.6 — explicit control-flow edits and dependency preservation

V2.5 CI 46546043161: 874 applicable files, 2256 nodes (860 Action, 789 Switch, 607 SubFlow), 1 skipped, zero failed, exact reversal. V2.6 supports next (Action/Join/SubFlow), existing Switch case target, existing EntryPoint root. Require source SHA256 and expected old target for every edit; reject duplicate targets and out-of-range indices. No node renumbering. Appended nodes may be inserted before an existing entry by linking their next to the previous root and redirecting the entry. No new entry creation yet.

Every EntryPoint dependency list is updated conservatively: preserve all original indices and order; append newly statically reachable SubFlow indices sorted by index. Uses V1.8 local reachability (does not traverse join-reference as an execution edge). Original tables contain 411 extra indices across 146 entries; do not delete them or claim minimal dependency sets. New arrays allocated before STR, old arrays retained; RELT and absolute string pointers updated. Validate full graph, exact parameter records, entry variable records, actor bindings, dependency inclusion, relocation map and pointer classification. Receipt restores original bytes and SHA256. No native runtime proof; arbitrary rewiring can change behavior or create cycles. No BindInfo/Product BYML update in this round.

CI appends one Action/SubFlow template and optionally a detached Switch, links new node before a nonempty existing entry, redirects one cloned switch case if available, verifies two-stage reverse to original bytes. Samples one entry per applicable file. No original files modified.

Example:
```json
{"schema":"acnh-eventflow-edge-plan-v1","source_sha256":"<actual hash>","edits":[{"op":"next","event":10,"expected":null,"target":0},{"op":"entry","entry":"Root","expected":0,"target":10}]}
```
```
python Scripts/acnh303_eventflow_edge_editor.py edit --input appended.bfevfl --plan plan.json --output connected.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_edge_editor.py undo --input connected.bfevfl --receipt receipt.json --output restored.bfevfl
python Scripts/acnh303_eventflow_edge_editor.py audit
```
Next: EntryPoint array and DIC expansion, new declarations, Fork/Join, index remapping and compaction.
