# MetadataCore V3.6 · Reference outfit filter core

[[ACNH_METADATA_V35_REFERENCE_CALLBACKS]] · [[ACNH_METADATA_V34_REFERENCE_INITIALIZER]] · [[ACNH_METADATA_V27_VILLAGER_PREFERENCE]]

## V3.5 verified inputs

CI 46580744249, job 142414359036 success. Five native RELR slots: 04A77090 -> 0220CBB8 (110 instructions), 04A77068 -> 0220C970 (110), 04A77018 -> 0220C75C (7), 04A77040 -> 0220C808 (57), 049FF448 -> 01A46128 (100). 384 linear disassembled instructions; no indirect transfers reported in those bounded bodies, not a transitive no-write proof.

## META-102 · native predicate reconstruction

0220CBB8 and 0220C970 read native enum from DAT_05326C20/28, default 0 on invalid row; accept if enum <21 and the context mask includes it, then tail-call 021E0360. Both functions appear structurally identical in decompiled C. 0220C75C is a seven-instruction argument adapter: loads context +8, then scoring pointer +8 and flags +10h/+11h; tail-call 021E0360. 01A46128 compares native ItemKind-like enum DAT_05326EC0/EC8 to requested category, fallback BC or zero depending on path. It is the category predicate passed to bitmap builder, not the bitmap writer itself. 0220C808 returns inverted 01AD9CB4; that predicate is true for secondary enum DAT_05327190/98 == 0x10A and kind 9 or 10. A null item metadata row returns zero in 01AD9CB4. Native enum initialization and item joins remain to be verified.

021E0360:
1. Catalog invalid -> false.
2. If flag3 bit0 set and AITag rank(candidate, score_context+4) == 4 -> false.
3. If tag30 rank !=4 -> true.
4. If flag4 bit0 set and all eight ranks of tags22..29 ==4 -> true.
5. Else read personality index at score_context+28h. Map 0..7 to tags22..29 and return rank !=4. Out-of-domain personality leaves tag30 (which was already absent on this branch) -> false.

007B0EA4 checks rank S,A,B,C in order, returning 4 if no hit; code 4 is absent, not a tag name. Existing AITag bit domain must be independently joined by native relocated strings, not BCSV physical order. The recovered predicate reads scoring fields +4/+28h; local guard initializes static eight-tag table; transitive call mutation still needs machine-code audit. Do not promote nine exponent values to zero yet.

## Conditional database

New script independently validates 5 relocations, 8 decompiled anchors and raw ItemParam/AITag, produces 11178 compact item profiles (51-bit presence union, 8-bit personality mask, tag30 flag, conditional normal/relaxed truth vectors), 51 native tag labels, source hashes and SQLite integrity check. This is a static tag-only model assuming valid catalog and resolved rank record; normal/relaxed vectors assume flag3 disabled. Candidate category mask, special secondary exclusion, real NPC contexts and runtime catalog are not integrated. actual_preference remains unknown. CI includes original source validation and synthetic tests; new run not yet verified.
