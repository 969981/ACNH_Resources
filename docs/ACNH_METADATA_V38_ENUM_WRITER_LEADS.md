# MetadataCore V3.8 · Relocation-backed enum writer leads

[[ACNH_METADATA_V37_NPC_REFERENCE_FILTER]] · [[ACNH_METADATA_V36_REFERENCE_FILTER]] · [[ACNH_METADATA_V33_REFERENCE_CONTROLFLOW]] · [[ACNH_METADATA_V24_SEASON_GENDER]]

## Verified V3.7

Run 46582900264 / job 142421611670 success. Artifact 15455971183, SHA256 3a4a76ae1caef6b5d76b9f5bae5e9fc0927dc8f6be5cfaf2e7826885282c44a3. Database SHA256 b06ff88c8cfb42fcf9dd9634b7d0979695a65b58e875203d4764f492f57fa451. 417 NPCs, 11178 item profiles, 4661226 logical pairs; normal tag-only 73437, relaxed tag-only 4593300, actual_preference always NULL. Integrity and FK checks passed.

## META-107 direct scan limitation

941 bounded direct address access candidates: filter count 12, kind count 819 and pointer 11, secondary count 94 and pointer 5; all load candidates. No direct store candidate in the V3.7 scan. In particular, this is not proof of read-only arrays: the loader may use relocated descriptor aliases and indirect element stores.

## V3.8 approach

Prior season/gender work confirms 04BC01B0 relocates to season descriptor 053271B0, loader access 01A81B14 and STRH 01A81B34. Use this as positive control. New script searches RELR/relative RELA aliases to each count/pointer slot (05326C20/28, 05326EC0/C8, 05327190/98), then bounded ADRP+ADD/LDR address-forming pairs across executable text. Detailed writer leads restricted to loader neighborhood 01A50000..01AD0000; collect raw instructions, possible STRH stores, nearby direct calls and candidate 32-bit field hash materializations using all known hshCstringRef fields. Preserve owner as nearest preceding decompiled function, not proven ownership. The old ItemResource V3.8 outfit domain 117 is separate. Native ItemKind field CRC 5270EB75 is a candidate to verify, not an array binding proof.

Output: enum_writer_leads.json (relocations and summarized windows), enum_alias_accesses.json (all bounded accesses), enum_loader_windows.json (opcode windows). No automatic assignment of field or enum from proximity. The known season control must be rediscovered. New CI submitted; enum writers, source-to-cache dataflow, full item mapping, final scorer and Studio integration remain open.
