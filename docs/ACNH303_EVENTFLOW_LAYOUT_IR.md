# EventFlowCore V1.9 — fixed-layout reversible BFEVFL IR

V1.8 actual run 46455754713: 595 strict matches, 776 normalized matches, 181 newly explained by guarded tail-call expansion, 99 remaining; no strict regressions. Original 5827 entry index sets, 5681 exact, 146 extra-only, 411 extra indices, zero missing and duplicate. This reinforces the need to preserve original subflow metadata rather than deriving it only from the simplified graph. Normalization is diagnostic, not runtime proof.

RELT format based on pinned upstream evfl util.py and compiler bfevfl/relt.py. Directly inspected original AI_NPC_AirPort (RELT 0xD10, 10 entries), SNPC_dod_21_Airport_InetVisitor (0x5138, 64 entries), 00_Demo_Fade (0x76F8, 107 entries). All have one section. Header +0 RELT, +4 self offset, +8 section count, +12 reserved. Single section +0 alternate u64, +8 base u32, +12 data end u32, +16 skip u32, +20 entry count u32. Each 8-byte group stores base offset and bitmask; each set bit identifies a pointer slot at base + 8*bit. Preserve group order, reserved fields, and trailer. Validate bounds, duplicates and pointer targets. Unsupported section variants fail explicitly.

V1.9 separates pointer slots and values, relocation groups, and all non-pointer data spans into a serializable JSON IR. Rebuild checks exact coverage without gaps/overlaps and reconstructs the table from fields rather than copying the whole original file. Each resource must byte-match and SHA256-match its original and reparse successfully. This is a layout-preserving writer, NOT an independent graph-to-new-layout serializer; nonpointer spans intentionally preserve unknown data/padding. No arbitrary insertion/deletion or runtime relocation supported. No original resources overwritten. Next phase: semantic classification of relocation slots and known blocks; address-independent layout builder and explicit unknown-span handling.

Run:
    python -m unittest discover -s Scripts -p test_acnh303_eventflow_layout_ir.py
    python Scripts/acnh303_eventflow_layout_ir.py

Output layout_ir.jsonl and summary.json. CI fails if any of 875 original resources fail the roundtrip.
