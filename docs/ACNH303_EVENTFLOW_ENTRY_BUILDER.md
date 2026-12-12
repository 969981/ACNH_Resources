# EventFlowCore V2.7 — append-only EntryPoint builder

V2.6 verified CI 46546914736 / artifact 15439317516: 874 applicable files passed combined node and edge edit/rollback, 874 next edits and entry redirects, 789 switch case edits, 607 SubFlow insertions and corresponding dependency index additions; one skipped, zero failures.

V2.7 appends new EntryPoint records to a newly allocated contiguous array; original indices and order are unchanged. Rebuild EntryPoint DIC using the independently verified radix builder. Explicit mode accepts an existing event index or null, generates sorted locally reachable SubFlow indices, and creates no default variables. Template mode copies an existing root, preserves its dependency indices plus any newly reachable indices, copies variable DIC and raw 16-byte default records into independent allocations. Reject template directly bound to a dynamic Actor. Existing actor indices and binding metadata remain unchanged. This does not prove the new root is valid in a new execution scope (e.g. Argument references or indirect dynamic Actor use). No new native registration, EventFlowInfoProduct.byml update, arbitrary variable-definition creation or runtime execution.

Old entry array and dictionary bytes are retained but their pointer slots retired; append names to STR, update header and RELT. Validate complete graph, exact original parameter records, original entry headers excluding physical record address, copied default bytes, new dependencies, actor bindings, complete pointer classification and exact reversal using layout receipt. CI samples empty entry plus explicit nonempty root and template where available, prioritizing a template with defaults. No original file modified. Test is structural only.

Plan example:
```json
{"schema":"acnh-eventflow-entry-plan-v1","source_sha256":"<actual hash>","entries":[{"name":"NewRoot","main_event":0},{"name":"NewAlias","template":"Root"},{"name":"Empty","main_event":null}]}
```
```
python Scripts/acnh303_eventflow_entry_builder.py append --input original.bfevfl --plan plan.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_entry_builder.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
python Scripts/acnh303_eventflow_entry_builder.py audit
```
Names/indices above illustrative. Next: independent variable definition editing, Actor and Action/Query declaration expansion, native scope/signature checks, Product BYML synchronization.
