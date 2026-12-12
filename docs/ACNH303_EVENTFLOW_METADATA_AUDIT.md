# EventFlowCore V1.7 — metadata and difference audit

V1.6 CI 46445655556, artifact 15390714950: all 875 decompiled, compiled and reparsed; 595 strict rooted graph matches and 280 differences. Three Actor retry files compiled, 2 matched strictly. Downloaded full/summary.json: first mismatch node label/typed parameter 273, edge 3, terminal 2, entry names 2. These are first differences, not exhaustive root causes.

EntryPoint record (32 bytes, v3 LE): +0 subflow index array pointer, +8 variable-name DIC pointer, +16 variable data pointer, +24 subflow count u16, +26 variable count u16, +28 start event u16, +30 reserved u16. Variable record 16 bytes: first 8 bytes initial-value storage, +8 item count u16, +10 type u16, +12 reserved u32. Upstream pinned decompiler _load_entrypoints identifies tags 2/int, 3/bool, 4/float. The audit preserves original raw record bytes, type and value bits. For floats compare bits; bool semantic comparison normalizes nonzero 32-bit storage, raw differences remain separate. Actor record: +16 argument string pointer, +52 entry index, +54 concurrent clips u16; compare binding entry by name instead of index.

New audit consumes exact compiled artifact rather than running compiler again. It reproduces V1.6 strict graph results and records all first divergent reachable pairs per entry, following matching edges until a mismatch. It distinguishes actor/operation/type/subflow/parameter presence/tag/value. Categories overlap by file. Entry default metadata, subflow target multiset, reserved field and dynamic actor bindings are compared separately. It does not claim complete relocation preservation, actor declaration equivalence, unreachable graph preservation or runtime correctness. Original raw metadata and detailed differences remain inspectable. Never overwrite originals.

Run after extracting the exact artifact:
    python Scripts/acnh303_eventflow_metadata_audit.py --baseline extracted/full
    python -m unittest discover -s Scripts -p test_acnh303_eventflow_metadata_audit.py

Outputs: summary.json, original_metadata.jsonl, differences.jsonl. CI fails on baseline mismatch or parse error; an audit report with differences is expected, not a successful lossless roundtrip.
