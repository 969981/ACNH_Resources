# EventFlowCore V1.3 raw parameter evidence

The existing JSON conversion uses isinstance(obj, str), which can erase the distinction between evfl Argument (a string subclass) and a literal string. JSON arrays do not preserve element type for empty arrays. JSON floats and booleans do not preserve binary payload bits.

This reader extracts each actor and Action/Switch/SubFlow parameter directly from original BFEVFL v3 little-endian files, with local owner index, parameter ordinal, raw type byte, count, container and item offsets, complete 16-byte item header, raw payload bytes, and decoded value. For pointer-valued items, payload_hex is the pointer array, not the pointed-to string bytes; decoded strings and the original source SHA allow recovery of source bytes. Unknown or unsupported tags are errors, not silently normalized. This is a parameter evidence sidecar, not a complete lossless serializer.

Type IDs follow upstream evfl enums and container implementation:
https://github.com/zeldamods/evfl/blob/9e33dbadfc76516e7f87c5d8f4d98874b393e3e2/evfl/enums.py
https://github.com/zeldamods/evfl/blob/9e33dbadfc76516e7f87c5d8f4d98874b393e3e2/evfl/container.py

Actor container pointer +40 in a 56-byte record; action/switch/subflow parameter pointer +16 in a 40-byte event record. Independent original byte reading is reconciled against existing decoded JSON by owner, key and value. Original SHA256/size are checked before extracting. Tags 6, 11 and 13 are not supported by this v3 reader; if encountered they are reported as failures. Observed types are resource encoding, not native C++ ABI or full enum domains.

Reproduce:
    python -m unittest discover -s Scripts -p test_acnh303_eventflow_raw_types.py
    python Scripts/acnh303_eventflow_raw_types.py

Output: parameters.jsonl, operation_types.json, summary.json. Separate CI artifact; no overwriting V1.1 validated corpus or V1.2 candidates. A failed full-corpus check retains diagnostic output. Next: integrate actual type tags into candidate CSV, preserve argument semantics, investigate compiler round-trip differences.
