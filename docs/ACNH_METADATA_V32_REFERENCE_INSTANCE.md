# MetadataCore V3.2 · Reference instance evidence

[[ACNH_METADATA_V31_CALENDAR_DISPATCH]] · [[ACNH_METADATA_V30_REFERENCE_OUTFIT]] · [[ACNH_METADATA_V27_VILLAGER_PREFERENCE]]

## META-093 · 原版目录 ID 投影

0277D6C4 reads little-endian u16 and byte3. Raw IDs 16A1/3100 bypass all flag branches. Low two bits: 0 raw ID; 1 table 04177938 indexed by bits2..5; 2 fixed 1180; 3 subtype15 uses entry16 of 04177938, other subtypes call 01B03610. The latter compares 0532A75C/0532A760/0532A764 in order, returning 1/2/3 or 0. Nonzero selects 04101D00; zero maps subtype10 to 0306, subtype11 to 3A19, other to 1225. Native table values must be extracted from pinned NSO, not guessed. Runtime globals remain unresolved.

0277D7B4 compares projected IDs, not raw words; if equal, a mismatch in byte3 rejects only on the valid catalog branch when both 01B032D0 predicates and both byte3 low-two-bit tests hold. The offline model returns unknown where runtime predicates are not supplied.

## ItemKind field consumers

Existing metadata/item-field-dictionary.json identifies 90BC0855 CanFtr, 4C9BA961 MultiHoldMaxNum and 06012035 CanGift. 01AFCA60 checks CanFtr and 01AE7A70 before setting item byte2 bit3. 01AF0020 checks signed MultiHoldMaxNum >=2, then 01B032D0 and byte3 low bits; 0277F248 conditionally clears byte4 while preserving byte5. 01B032D0 checks CanGift after additional rejection paths (01AFCFA0/01AFD600 flags and secondary category49/01AEB510); CanGift alone is not the whole predicate. 01AEA570 sets word at item offset6 low two bits only for secondary categories12/13 with CanFtr; 01B058C8 sets item offset4 u16 for category B1, projected ID16A2 and a runtime bitmap gate. None of these proves a universal eight-byte normalizer.

## META-094 · Calendar raw bytes

Direct read of original SeasonCalendar.bcsv: 53 rows, 24 bytes per row, 20 columns. Rows 0..42 are strictly ascending end-date records, last 12/31; rows 43..52 are all 1/1 with every one of 18 output bytes zero. In a fully eligible ascending prefix the trailing rows are unreachable, but runtime active-row flags / pointer entries remain to be proven. Observed raw domains for mode0..8 in both hemispheres: 0..3,0..6,0..2,0..4,0..2,0..3,0..6,0..2,0..5 respectively. Mode names, hemisphere names and consumer mapping remain unproven.

## Verification

Scripts/acnh303_reference_instance_evidence.py exports pinned NSO tables, BCSV layout, field domains and source hashes. Synthetic cases exercise projection and conditional comparison, not real console state. META-088 nine exponent call sites unchanged; no promotion to complete NativePreferenceScorer or VillagerPreferenceCore V2, no Studio sync.
