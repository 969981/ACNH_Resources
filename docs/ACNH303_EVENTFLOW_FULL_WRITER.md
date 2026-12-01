# EventFlowCore V3.1 — independent complete-file writer

V3.0 verified run 46550609912 / artifact 15441177292: 874 applicable files, 2904 new nodes, 2949 parameters, 162 detached Fork/Join pairs, 1 skipped, zero failed. V2.9 query mapping defect fixed.

V3.1 introduces address-independent semantic JSON IR and an independent full-file writer. No source binary or third-party writer is used by compile_ir. Allocate header, root dictionaries, flowchart, actor/event/entry arrays, declarations, typed parameter containers, DIC, external Pascal strings, branch arrays, original ordered SubFlow indices, variable records, STR and RELT from empty bytearray. Keep scalar parameter raw payload bits and 16-byte variable default records to avoid loss of observed raw values, but do not retain original addresses or original container bytes. Preserve numeric actor and operation indices. STR sorting follows pinned evfl/util.py reversed binary UTF-8 integer order; new allocation order may differ from original. This is semantic reconstruction, not a claim of byte identity or unknown padding preservation. No game runtime, native ABI, external registration or parallel execution proof.

CI independently exports every original file to JSON, reloads JSON, compiles, reads resulting IR and compares exact logical structure (including scalar bits, ordered dependency indices and raw default records), checks all relocation roles, recompiles for deterministic output, publishes semantic IR and rebuilt binaries. Expected 875 files, 66521 events, 5827 entries, 97863 parameter records. Reports byte equality separately. All original files unchanged. Synthetic tests include from-scratch empty flow and fork/join fixture. Compiler CLI accepts explicit IR, not arbitrary high-level DSL; output must be a new file.

```
python Scripts/acnh303_eventflow_full_writer.py export --input original.bfevfl --output flow.json
python Scripts/acnh303_eventflow_full_writer.py compile --input flow.json --output rebuilt.bfevfl
python Scripts/acnh303_eventflow_full_writer.py audit
```

Next: validate full corpus, analyze size/byte differences and original pool ordering, native scope/parallel semantics and EventFlowInfoProduct synchronization.
