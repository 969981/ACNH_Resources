# EventFlowCore V2.4 — copy-on-write container editing

V2.3 verified CI 46542561116: 875 scanned, 871 applicable passed, 2839 edits (795 Int, 843 Bool, 335 Float, 866 String), 861 multi-parameter files, 858 mixed scalar/string files, 4 skipped, no failed. Full reverse SHA256 validated for applicable sampled transactions.

V2.4 supports structural edits to Action/Switch/SubFlow event parameter containers: rename key, delete key, add Int32/Bool/Float32/String, create from null, remove all (null pointer). Existing retained item records are reused verbatim; new container and DIC plus added items are allocated before STR. Old unreachable bytes are retained; retired pointer slots are removed from RELT. Reject shared containers/dictionaries/items and key collisions. New DIC keys appended to existing STR pool (original records/order kept; original sort order of added keys is not guaranteed); DIC constructed by V2.1 independent builder, with updated absolute pointers. Recompute file header name, STR relative offset, size, RELT offset and groups. No arbitrary layout/compaction or native runtime verified.

Validate complete parsed graph except intended parameter changes, all parameter tags/values, retained item offsets, new RELT slot map and pointer classification. Receipt contains original layout boundaries, original RELT bytes and overwritten fields, not the entire original file. Undo removes inserted regions and restores exact source SHA256. Both output paths must be new; receipt and binary are not crash-atomic as a pair.

Example plan (illustrative only):
```json
{"schema":"acnh-eventflow-container-plan-v1","source_sha256":"<actual hash>","event":0,"edits":[{"op":"rename","key":"Old","new_key":"New"},{"op":"add","key":"Test","tag":2,"value":42},{"op":"delete","key":"Unused"}]}
```
```
python Scripts/acnh303_eventflow_container_edit.py edit --input original.bfevfl --plan plan.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_container_edit.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
python Scripts/acnh303_eventflow_container_edit.py audit
```
CI samples one existing container per applicable file, tests rename/delete and four additions, separately deletes all keys and creates from a null container where available. All outputs are in memory; original resources unchanged. Unsupported tags may be retained but not newly added. New keys/parameters are test fixtures, not assertions that any native action accepts arbitrary parameters. Next: native signature validation, DIC pool ordering audit, reclaim old objects, create Action/Query/SubFlow nodes with validated indices.
