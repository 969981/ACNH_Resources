# ItemResourceCore V1.5 — scoped GOT / FreeParam evidence
[[ITEM_RESOURCE_CORE_V14]] · [[ITEM_RESOURCE_CORE_V13]] · [[ITEM_RESOURCE_CORE_V12]]

V1.4 integration CI 46544869636 completed successfully; input artifact 15437812226 (ZIP SHA256 d5cb9a029c1bff60d8d61f98b18bbb8d570f715b826b7accf6c2eeddb71793f5). V1.3 candidate evidence artifact 15398721059. V1.5 does not modify the V1.4 database or promote semantic guesses into original names.

- IRC-015A/B/C: three original offsets 0x8C/0xAC/0x48, all four bytes; export raw u32 per original item and distribution by original base kind. Expected 33,534 associations. Names remain NULL.
- IRC-015D: scan relocation-backed relative pointer aliases of candidate tables, bounded ADRP/LDR and ADRP/ADD/LDR data flow, stop at branch or register overwrite; record possible BL argument/BLR edges and original instruction bytes. Not a complete GOT/symbolic/vtable analysis; not proof of field binding. Synthetic tests verify overwrite rejection.
- IRC-015E: preserve conditional ordinary quantity, denomination ID lookup, separate 16-bit remake-word masks 0x0018/0x1FE0/0xE007. Remake word offset inside record remains unproven here. Preserve all other bits. Reuse reference codec and successful-path vectors.
- IRC-015F/G/H: tool durability, fences, ladder, phone, flower genes/water remain unresolved; explicit NULL masks rather than default quantity interpretation. Classify original kind/type/model counts to target further consumers.
- IRC-015I: geometry retained from V1.4; no new runtime proof.
- IRC-015J: Studio persistence is a separate gated task after verifying actual V1.4 and V1.5 payloads; never upload an empty placeholder as a database.

Outputs: item_resource_v15_evidence.sqlite3, got_enum_candidates.json, manifest.json. Expected row counts are assertions, not results before CI. No game memory, save, or map writes. Artifact retention is a dependency; missing input fails.
