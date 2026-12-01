# MetadataCore V3.7 · NPC reference filter crosswalk and enum cache access

[[ACNH_METADATA_V36_REFERENCE_FILTER]] · [[ACNH_METADATA_V33_REFERENCE_CONTROLFLOW]] · [[ACNH_METADATA_V29_PREFERENCE_EXPONENT]]

V3.6 CI 46581270389 success, job 142416144867. 11178 static tag profiles, 97 tag30 matches. Native labels verified: TempCreate_BO/HA/KO/ZK/FU/GE/OT/AN at bits22..29, IDs129..136; TempCreate_All bit30 ID137. These are temporary outfit creation tags, not general preference. V2.9 CI 46563632809 confirms personality domain Boy_normal, Boy_active, Boy_pride, Boy_snobby, Girl_normal, Girl_active, Girl_pride, Girl_big_sis (63,58,57,37,64,54,58,26 NPCs respectively).

New script rebuilds personality crosswalk from native NSO relocated strings, original NmlNpcParam CRC field 04F52F6A, and V3.6 static filter database; validates every ItemParam row hash, SQLite integrity and FK constraints. Compact lazy view exposes 417*11178=4661226 logical NPC-item pairs, normal and relaxed tag-only truth values, actual_preference NULL, runtime_verified=0. Does not bind actual caller flags or prove full candidate eligibility. Rebuild V3.6 from original source in same job, avoiding stale artifact dependency.

META-107 domains identified from native consumers: 05326C20 count/05326C28 pointer (enum bound21), 05326EC0/05326EC8 (bound189), 05327190/05327198 (bound318). Reuse bounded ADR/ADRP scanner with all six slots, capture access candidates and nearest preceding decompiled function; no complete global-writer coverage or enum mapping claim. Existing ItemResource V3.8/3.9 includes separate native outfit category domain of117; do not conflate it with these three runtime arrays. New CI pending.
