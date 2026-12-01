# EventFlowCore V2.1 — independent DIC lookup and tree builder

V2.0 actual CI 46458913042, artifact 15396259682: 875 original files, 541568 RELT slots all classified, 0 unknown and 0 known unregistered nonzero pointers. 109338 pooled string records including empty entries, 44135 external string targets, 51114 DIC dictionaries, 155818 nodes including roots, 104704 nonempty keys.

The V2.0 artifact was downloaded and independently tested before this commit. All 104704 nonempty keys resolved to their exact original node index; independently rebuilt all 51114 dictionaries in original key order and compared bit indices and both child indices: all 51114 exact. This was a local prototype test, not yet the new CI result.

Algorithm: UTF-8 key bytes interpreted as unsigned big-endian integer, bit indices numbered from the least significant bit. Root sentinel 0xffffffff represents -1. Start from root child0; choose child by indexed key bit while bit index increases; terminal candidate must match full key. For insertion use the least significant differing bit between key and candidate, descend until that bit's insertion point, create a threaded node (one branch points to itself, the other to existing subtree), and retain insertion-order indices. Reject duplicate keys and invalid traversal. The builder is independent of upstream evfl's Tree implementation. serialize() writes DIC magic/count and 16-byte records using caller-supplied absolute string offsets. It is not a complete resource allocator.

The new CI consumes the exact V2.0 pointer-semantics artifact rather than silently changing the baseline. It additionally checks empty-root lookup, negative lookup, and byte equality of the serialized DIC records at original string offsets. Original DIC node fields and string offsets come from V2.0 extraction. This checks reconstructed records, not runtime behavior or independently allocated whole BFEVFL layouts. No original files modified.

Reproduce:
    python -m unittest discover -s Scripts -p test_acnh303_eventflow_dic.py
    python Scripts/acnh303_eventflow_dic.py --input baseline/pointer_semantics.jsonl

Next: object/section allocation, pointer role graph, safe scalar and variable-length string modification, then graph-to-new-layout writer.
