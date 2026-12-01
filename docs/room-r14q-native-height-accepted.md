# R14Q — CI acceptance and actual native instruction results

Supersedes pending-CI status in room-r14q-relocated-height-vtables.md.

## CI and source integrity
Run 46343845684, head 52283cbab1040ee00d4835bab9c581e629c7a764, completed success. Artifact 15342962793, downloaded zip SHA256 8564bb3d80c5cc46aabfaa1c2f48f1a6b777007dd0ec8565cc3b0e18d6ab86b5 matches GitHub digest. Actual artifact contains native_windows.json (905c9d15b155b86ff135c4d89629875bd6c877f5d7052394630df1d7c94080bc), report.json (b1877b495587aa1a7c80915aee2a2096654e867db3698cd0ade60591a9fb4e72), size_field_candidates.json (01b3b951c5063fe4f3b0fd5690cbf4013499270876089a2467b19eb8086b2aa7), support_item_identity.json (507fd42b88a1eb89cbd5a8d6678cdf05caad86012c0fd85b96158cb624cf4808), wall_table_initial_bytes.json (851945e4500faee0372d507567635438361106a0e2b2a0eec05e37c438a71170). Nine original NSO/ELF byte-matched windows, 1396 instruction records, including bounded windows and padding, not 1396 distinct functional instructions. Raw ELF/NSO SHA match R100; ItemParam BCSV SHA 9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609; CSV SHA ff4637555a07a649070b19677b3c633c853d3ada7c784bb4de4cf35ca5ba26f0.

## Provider classification
0492A770 +30=00960F9C and 0492A700 +30=00960C4C: bytes 487fb852 9f000039 0001271e c0035fd6. mov w8,#-0x3c060000; strb wzr,[x4]; fmov s0,w8; ret. 32-bit bits C3FA0000 = -500.0. +38 at 00960FAC / 00960C5C returns same sentinel without the strb. These are null height implementations, not actual tabletop heights. 0492A868 +30=00962700 actual grid height, +38=00962FD8 actual grid coordinate/width/depth handling in 0x200-byte window. 00961030 clears object +18/+58 and returns. Do not infer concrete class names or full ABI for other implementations; 00962FD8 window is not full function coverage. Actual actor transform is unresolved.

## Wall table initializer replay
File-backed initial wall bytes unavailable (null, not assumed zero); actual initializer 0153F450 ordinal4692, next initializer 01540040. Tail establishes x8=05214C70, w9=3f800000, w10=bf800000 (zero-extended x10), then consecutive str/stur/stp stores at 0153FFE0..01540028. Local Python decoded the actual instruction operands and wrote little-endian 4/8-byte registers, asserted no overlapping writes and full byte coverage (144/144). SHA256 33a9a7d9111a79bc56c1c76213b9511be17b7344fc58d7e81dccf3a7073bc8b7.

Type2 [1,0,0,0,0,0,0,-1,0]
Type3 [0,0,-1,0,0,0,0,-1,0]
Type4 [-1,0,0,0,0,0,0,-1,0]
Type5 [0,0,1,0,0,0,0,-1,0]

All 36 cells initialized, 14 missing in prior Ghidra scalar view are now proved zero by combined stores. No runtime observation and not a general 3x3 rotation matrix. Exact interpretation with 0153E6B0/0153E900 and origin 0153ECC4 remains separate.

## Original support metadata
109/110 unique exact model-name -> ItemParam records; 0 ambiguous. Missing FtrPatchworkTableM, nearby FtrPatchworkTableL icon exists but alias unverified. All matched records validated against original BCSV row ID and name bytes, original row SHA and 107 raw fields retained in artifact.
Candidate E06FB090 at byte offset 200 (0xC8): 109/109 values match CRC32 of original ItemSize labels; 46 x 2_0x1_0, 45 x 1_0x1_0, 18 x 2_0x2_0. Example FtrWoodenChest ID2560 2x1; FtrCardboard ID3672 1x1; FtrIronTableM ID3560 2x1. This is exact static label-domain evidence, not proven runtime enum selector. Candidate 805CDABB has five raw values (0:65,16:24,2:12,11:7,1:1); no semantic claim. Need runtime mapping and actual 01500520 support type; not equal to occupancy grid. 0/110 verified native support heights, no new GLB or production changes.
