# MetadataCore V3.1 · Calendar dispatch and normalization boundaries

[[ACNH_METADATA_V30_REFERENCE_OUTFIT]] · [[ACNH_METADATA_V29_PREFERENCE_EXPONENT]] · [[ACNH_METADATA_V27_VILLAGER_PREFERENCE]]

## META-094

Static decompilation of 00A8AE20 establishes an ordered first eligible row with end month/day >= effective date; runtime row availability is supplied through the two row access paths (+651B0/+651A0/+651A8 or +650A0/+650B8/+650C0). Do not sort/deduplicate or assume all 53 physical rows are active. 00A8C014 subtracts 86400 seconds from game calendar time before 05:00. Hemisphere selector +65204 is unsigned and values >1 select 0. The fourth parameter is a mode 0..8; semantic names and caller register provenance are not yet verified. The 18 output fields are independently dispatched.

| Mode | Hemisphere 0 | Hemisphere 1 |
|---|---|---|
|0|5B8BE707|F9F86845|
|1|4875E383|EA066CC1|
|2|66B4A4C1|C4C72B83|
|3|8B21A26B|29522D29|
|4|80E1DE38|2292517A|
|5|185D9096|BA2E1FD4|
|6|A155BC19|0326335B|
|7|61501334|C3239C76|
|8|B5A8FC2E|17DB736C|

The model in Scripts/acnh303_calendar_dispatch.py returns both the row and raw value, distinguishing no match from matched zero. It requires explicit active indices, not a default mask. Original BCSV layout checks and date edge cases are CI gates; no real-console validation.

## META-093

0277D4AC receives an eight-byte item. On the valid catalog path and native category A4/A6 it calls 01AFCA60(...,1) and copies byte2 back. Valid catalog path masks byte3 with 80h. All paths then call 0277F248. The latter early returns for FFFD/FFFE, has category A0/8D/71 special default-instance calls, calls 01AF0020 (conditionally zeroes byte4), handles second enum 12/13, hard-coded item IDs 1618/315A/3805 and 342F, category B1, and alternate global catalog path. Therefore generic byte3 masking alone is not a complete normalization algorithm. Retain both normalized words NULL for unsupported paths; do not blindly apply InitRemakeId. 0277D7B4 compares normalized IDs and can reject differing byte3 if both instance predicates and both 03000000h masks hold. It is not full 64-bit equality nor plain ID equality.

## META-088

021E0730, 021E2FB0, 021E4AC0 each pass &local_100 to 021E2300 at three sites in their decompiled sources. local_ec=0 is visible in each source, but the local variable's relation to the final X1+14h exponent must be verified with machine-code reaching definitions, including partial and paired stores, stack/frame aliases and calls. No constant is promoted from this evidence. V3.0 linear scan results remain candidates.

## Release status

This round adds the field dispatch model and its evidence; does not change the existing integrated SQLite, does not publish to ACNH_Studio, and does not assert runtime or CI success. Complete caller-specific mode and exponent dataflow plus exact normalization before promoting NativePreferenceScorer or VillagerPreferenceCore V2.
