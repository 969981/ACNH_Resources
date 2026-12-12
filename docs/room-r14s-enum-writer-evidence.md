# R14S — native place/size cache writers and fourth provider classification

Baseline 7a3ef98f178005c116abee702e5cbcf4fda050cb. Research branch PR #129 only.

## Source evidence
Prior ADB artifact 15291240823 from run 46213711173, zip SHA256 c3306264f88c854cf0c291b4efc5a255bc7cfd51003afba05837e6af378477d0 verified locally. Writer window 01A74804 confirms indexed STRH, row address divided by BCSV stride and bounds checked against cache count. ADB uses RVA branch operands, not Ghidra VA; new R14S decoder uses Ghidra VA.

R14S script commit 607b310c8453621b16d38a79f9f7c84fefeeaca1; workflow 27cde537999bdbc730847d763a5e2909dcbc3759; actual run 46345746873 success. Artifact 15343993013 zip SHA256 49d86dd86a0632811a07c34228528ba94053cefcfa2843d2bb52c6e22559573e matches server. 9 byte-matched windows, 1389 instruction records (including overlapping windows and padding); windows.json SHA256 35b51c2248038ef1af5d49827c39b4f8db0b2c35d626791a312fddbcd6abb488. Original ELF and NSO SHA pinned in script.

## Place type chain
01A74638/3C constructs hash 9DCEA17E; 01A746E0/E4 descriptor comparison, 01A74714 cached field offset, 01A7472C loads u32 into w0. Header byte +0B selects 01A88720 (flag nonzero) or 01A88C00 (zero). Both return enum or FFFFFFFF; 01A74754/6C bounds <15 else zero, 01A74778 spills w8, 01A74804 writes u16 at row_index*2 to array of GOT 04BC00D0 -> 05326DA0/DA8. 01AE7550 reads this cache for ordinary path, with other mode-specific branches. 01A88720 source blob 7b885f4f36b795bf24a19eda3d201bcf7ecd3a2f uses 15 strings at 04A1E430; 01A88C00 blob ea977042ce4987cf2f6fd3b53acca9d957b6a7d0 uses 15 at 04A1E5C8. Both CRC32 and preserve original string ordinal. R14Q raw item artifact 109 matched names distribution of 9DCEA17E: 4212168608:93, 339750165:5, 3470100381:5, 265275107:4, 2229571711:1, 3572420434:1. No label guesses.

## Size writer
01A7DA64 compares field hash (construction not present in first window), 01A7DA94 caches field offset; 01A7DAAC loads value; header byte+0B chooses 01A8DA80 or 01A8E060 (28 enum entries), invalid defaults zero; 01A7DB88 writes u16 to GOT 04BC0168 -> 05326E60/68. First function uses 04A2C6C0 28 pointers, second uses dereferenced 04BBFE50+108. Need confirm original hash construction and string tables; E06FB090 remains exact static candidate pending next artifact. 01A5A3E8 registers _ItemSize, manager+57E60, count 28, callback 01A5F4A0; 01A59500 aliases manager field to 0532A770. 01AFB1A0 consumes enum via 01AEE3B4 then reads half-cell width/depth fields 16B8F524/BCB13DAF.

## Provider and wall origin
0492A7F8 +30 00961720 raw mov w8,#-0x3c060000; strb wzr,[x4]; fmov s0,w8; ret. +38 00961730 returns same -500 without clear. Six null height functions across three vtables now verified. 0153ECC4 actual instruction window: successful 017BA710 returns four bounds from stack+18,+1C,+28,+2C; fallback normalizes two signed bound pairs or defaults 0..16. Wall origin Y=40, X/Z use 5 units and -0.01 offset for two edges; switch table at 04175ADF not in initial artifact, do not infer precise mapping until actual bytes.

## Patchwork
Full ItemParam.csv scan returned exactly one case-insensitive name containing PatchworkTable: FtrPatchworkTableL, ID13627, row10216, size CRC1857101634 (2x1). FtrPatchworkTableM is unmatched. No model alias claim without original model path/hash evidence.

## Follow-up CI
Script Scripts/room_r14s2_enum_labels.py commit 3dbb7688dd08f585362e3879edd573a00fd9696a; workflow 873857c4c175f49e836fb34e57297d601e2597e6; run 46346019549 observed in progress. Extract 15+15 place strings and 28+28 size strings from original relocation-backed NSO/ELF bytes, select original BCSV header flag, validate raw fields for 11178 rows, join 110 support names, read original wall jump table, export original enum results. No acceptance until actual artifact verified. All native heights unknown. No GLB or production changes.
