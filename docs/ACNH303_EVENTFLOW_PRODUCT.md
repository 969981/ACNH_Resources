# EventFlowCore V3.5 — Product dependency generation and restricted BYML writer

V3.4 CI 46553865046 completed ordered semantic reconstruction for all 875 files, exact native DFS order 5827/5827, 9154/9154 resolved calls, 9152/9154 name coverage, eight dynamic bindings. Final assertion incorrectly expected six nonascending Switch nodes; actual full corpus 34/15731. Six *entries* differ under sorted DFS, not six total nonascending switches. Correct the guard to 34, preserve all actual exceptions. V3.4 report artifact 15442751860.

V3.5 loads original Info/EventFlowInfoProduct.byml and BindInfo.byml, both little-endian BYML v3. Independently encodes restricted map/list/string values, sorted UTF-8 key/value tables, 24-bit counts, 32-bit offsets, aligned containers, validates with existing parser. Duplicate BindInfo rows and original array order retained. No claim of byte identity, arbitrary BYML types, runtime compatibility or native alias generation.

Product audit uses raw-case-order semantic IR, verifies every entry's original ordered SubFlow indices by DFS, resolves target entry, computes direct, DFS closure, BFS closure, direct-first recursive closure and ascending-name candidates; compares exact ordered lists and sets, records missing/extra dependencies and all differences. Original expected 875 flows, 5827 entries, 8000 dependencies, BindInfo 127 rows. Outputs semantic re-encodes of original tables separately from candidate BYMLs. Only a candidate matching all ordered lists is marked exact; no candidate automatically replaces original resources. CI status pending. The older DB excluded Fork join continuation; this experiment includes it.

CLI:
```
python Scripts/acnh303_eventflow_product.py audit
python Scripts/acnh303_eventflow_product.py encode --input table.json --output table.byml
```
Next: use actual comparison results to refine ordering and build transactional BFEVFL/Product regeneration, validate BindInfo native aliases separately.
