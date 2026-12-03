# ACNH 3.0.3 — ParserChildDispatch V8.5

Parent evidence: [record payload parser](ACNH303_JOIN_RECORD_PAYLOAD_PARSER_RESEARCH.md), accepted run 47002317559. Four C exports re-read: root allocation 0x28 aligned 8, ctor initializes +0x18 to NULL, root publication and teardown, header normalization +9 -> 0x14 if zero. No additional native verification claimed at authoring.

ARRIVAL-396F: enumerate root vptr candidate 0x4743390 slots 0..0x40 with relocation resolution and extract bounded native windows plus first-level direct call targets. Inventory candidate stores to +0x18 and pair-store candidates at +0x10. These are not proven writes to the root object; next establish receiver provenance and child vptr publication.
ARRIVAL-396G: resolve concrete child type before interpreting its +0x1E0, +0xA8, +0x98. Do not treat the root vptr as the child vptr.
ARRIVAL-396H: prefix byte +9 is normalized to 20 only when zero; no fixed-length header or business field name assumed.
ARRIVAL-396I: compare independent destination identity and current field identity after native provenance; preserve the separate departure, map-load, airport arrival and control-restored gates.
New evidence script pins four previously unpinned C blobs, compares native windows between NSO and ELF, checks root relocation and required root slots. Linear windows may cross function boundaries. CI pending; no confirmed child type, transform algorithm, live verification or production changes.

- runtime_verified=false
- production_eligible=false
