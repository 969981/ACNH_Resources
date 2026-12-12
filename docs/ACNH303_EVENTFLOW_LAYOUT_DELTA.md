# EventFlowCore V3.2 — pinned layout delta and compact literal allocation

V3.1 verified CI 46551040009 artifact 15440688228: 875/875 semantic rebuilds, 2107 actors, 66521 nodes, 5827 entries, 97863 parameters, 139 variable records, 12272 dependency indices. Original 13894544 bytes; baseline 13756368 bytes; 138176 bytes smaller (~0.99%); no byte-identical files. Runtime unverified.

V3.2 compares original resources against the exact downloaded V3.1 artifact, checking both SHA256s from its summary, semantic IR equality and default compiler byte equality with the pinned artifact. Decomposes size into pre-STR, STR, pre-RELT gap, 40-byte RELT header, groups, trailer. Reports original pool sort conformance, pool set/order, unused original pooled strings, pointer roles, null slots, external string target count and value multiplicities, DIC and RELT counts. Region deltas describe where bytes differ, not exact attribution to every padding/object decision.

Optional compact allocation defers external Pascal literal placement into a contiguous two-byte-aligned region before STR. No deduplication, no shared new strings, no change to numeric payload bits or IR. Default writer stays byte-compatible with V3.1 outputs. Compact candidate must reparse to identical IR, have identical pointer-role counts, literal ownership and pool order, and be deterministic. Relocation group cost may outweigh padding savings; report both variants and best-of-two size per file, without making compact default. CI outputs diagnostic summary only, not a runtime compatibility claim. Original files unchanged.

```
python Scripts/acnh303_eventflow_full_writer.py compile --input flow.json --output compact.bfevfl --compact-literals
python Scripts/acnh303_eventflow_layout_delta.py --baseline artifacts/v31
```

Next: exact original allocation-order audit, fork/join reachability including continuation, native scope and Product BYML synchronization.
