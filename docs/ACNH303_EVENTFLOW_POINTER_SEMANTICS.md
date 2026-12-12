# EventFlowCore V2.0 — pointer semantics, STR and DIC evidence

V1.9 actual run 46456350712, artifact 15397107085: all 875 files reconstructed byte-identically from serialized fixed-layout IR and reparsed; 13,894,544 bytes, 541,568 RELT slots (10,484 null), 43,414 groups. This is layout preservation, not an arbitrary-layout serializer.

V2.0 walks known original BFEVFL structures using independent bounded reads. Classifies relocation slots by pointer source field: header, flowchart, actor, action/query arrays, event parameters/cases/forks/subflow targets, entry metadata, DIC keys, container items and literal string references. Unknown slots and known nonzero pointers absent from RELT are explicitly retained and counted, not silently classified. STR offset is EVFL header + relative u32 at +4; STR header 20 bytes, nonempty string count at +16, followed by empty string plus counted Pascal UTF-8 strings with NUL terminator and two-byte alignment. Direct sample AI_NPC_AirPort: EVFL 144, STR 2688, nonempty count 35, RELT 3344. DIC entries are 16 bytes: bit index u32, two child indices u16, key pointer u64; retains root and original node order and checks child index bounds. Does not claim lookup algorithm validation. Strings outside STR are separately recorded. File header name is u32 pointing past Pascal length, not RELT. References: pinned evfl flowchart.py, dic.py, event.py, util.py at 9e33dbadfc76516e7f87c5d8f4d98874b393e3e2.

Run:
    python Scripts/acnh303_eventflow_pointer_semantics.py

Outputs pointer_semantics.jsonl and summary.json. Full audit requires all 875 files and baseline 541,568 slots; unknown classifications are diagnostics, not errors. No original data changed; no semantic relayout or native runtime verification. Future work: address-independent object IDs, DIC lookup/rebuild validation, safe fixed-size scalar edits, then arbitrary layout.
