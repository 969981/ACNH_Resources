# R14N — interior placement request and support footprint

Baseline 1410131c466077e23220546838c652c50e20daab; PR #129 remains research draft. Static analysis only; no new GLB, runtime height or independent new CI.

## Authenticated prior artifact re-read

Downloaded artifact 14891729127 from CI 45332618441 and recomputed ZIP SHA256 a9b44e5a16415425aaa56b2bab75d157884d5ed998b6b4ad2d59470bc610c358, equal to previous recorded digest. Prior artifact contains 266 anchors, 35969 rows, 99 gaps per prior CI report. This round re-read two relevant JSON/MD files, not original complete ELF/NSO.
- 0318F4BC: 30 rows, 31 edges, 2 calls, 1 outside-bound gap; JSON SHA256 a9aeb9829b0ddff7333b0407691402e6d4a397b60177349f0063b7b91e7737f8.
- 0318F534: 33 rows, 34 edges, 2 calls, 1 indirect-branch gap; JSON SHA256 82d7cce25540ad56bb252c7a4a9f7721ec9c5ae830c1c395d1794d4a37afe253.
- 03456EA0 and 03456EB0 absent from this artifact and direct C path returns 404; no claim of their bodies.

Entry 0318F4D8 ldrsb w21,[x0,x8] with x8=0x1c514; 0318F4E4 calls 02672E00; 0318F504 calls 02677EA0 after validated index 0..39; fallback uses static record address. 0318F528 adds 0x2d0 to owner+0x1c000; 0318F530 bytes fa1a0b14 tail branch RVA 03356118, VA 03456118. Update 0318F554 calls 03EBB268(owner+1c2d0); reads owner+1c318 (embedded placement state +48); value3 returns, value1 calls 031956F8 with signed action index owner+1c514 then indirect tail via owner vtable +b0, other values publish pending request 3 only when selected owner+1f0+4*u8(owner+200) == -1. 031956F8 clears inventory/UI records, not a height calculator.

## Placement request generation

03456118.c blob 5408ecbad4f143e240d0696b25771a6044f8798c: identity byte +4c normalized to FF if >7; +48=3 on observed successful-request path; +50/+54 item descriptor; +58/+5c/+60 coordinate candidates; +64 type; +84 error/result candidate. On result9, calls 022CC1B0 or 022B4660 and only continues if returned bit0 set. X/Z grid-center formula 5*i+2.5; in non-wall branch type7 selects Y=40, other types Y=0. For type2..5 calls 0153E6B0; decompiler signature and float locals are inconsistent, so no exact wall-world XYZ mapping asserted. 03EBB160 receives state2 or4 on successful request path; error paths state8. Ceiling40 matches native shell ceiling Y=40, not proof of furniture attachment origin or actual rendering.

014E5418 (fb076d7de058de21efdfc475e2e96000b82a0de0) -> 014C8D6C (dc38f995c7d51e9b89c91b60880ecd51e6d24002); 014E55D8 (37e6973db9b61c6759240fc9488c8fabf3c981d9) -> 014C9038 (5fc46775699028086cf4870026dc5b1095d15de5); both call 0148A480 (1ae4ec11e45c219fa8d8aa1c42ee37525e6ea032). The latter reads player actor +A3C/+A40/+A44 and selects grid candidates from X/Z, direction and item bounds. 0148A480 searches up to 0x1000 iterations (not a maximum item count); calls 0148BF70 (2d66f539643eff0f334b8ea30d211220ed1c5cce) and 0148E51C (3e950cefe25fab4b6276a0ac6c0760d77d59a7f5). Return9 is accepted candidate in these branches, not global success enum.

## Layer1 support footprint evidence

0148E51C reads candidate layer at input +1c. For layer1, general branch checks 01AE7550 of placed item in {5,7}; retrieves layer0 item via 01A5033C at anchor, checks 0277E294, retrieves its rotation via 01AE98D0 and calls 01500520. Special item ID 0x2b56 has separate predicates, not generalized. 01A5033C (d18fe690187bb937c35c17eeacb4642f6299c84c) chooses layer pointer from room map +0xc8+layer*0x10, then 012E4F58 (d2d4fab7da57a063b4638600b9f0fb4d28c90faf). 012E4F58 resolves sentinel -3 via descriptor high bytes as backward x/z offsets, returns anchor coordinates optionally. This enables parent lookup for non-anchor occupied cells; still not a final actor-parent pointer.

01500520 (a6c500f4077cc3d8c575810d84a789d4b9f96b5f) accepts support candidate if 0277E294 bit0 and 01AE7550 result in 1..6; calls 01AFB7FC for oriented extent and 01AFB1A0 for dimensions. Returns integer min x/z at +10/+14, max x/z at +20/+24. Cases2/3/4 adjust support rectangle by rotation and half-dimension; case6 checks 01AEE3B4==2 and returns anchor+(1,1)..+(2,2). These values are half-grid coordinates, NOT vertical height. 0148E51C verifies full child rectangle fits, may search adjusted positions when input+36 allows it, and counts occupancy in layer1 via 01A50240 and 0277DA10; observed reject when count >3 in this specific branch. Not universal stack limit. 01490B64 copies accepted grid, item, layer and metadata (blob 7c2b1859ab6db58da7310787242c846471a8fa9a). 022CC1B0 also scans layer0 candidates and dispatches 022CCD80/022CCB20. Do not treat 01AE7550 enum as known label; dynamic branches and table caches not fully decoded.

## Height and wall projection separate

0153E6B0 (5ee2eedac5120a61a8fd9aec50757989efd2cd19) uses type2..5 transform rows of stride0x24 from DAT_05214C70 and calls 0153ECC4 (8cdc9238ad6e5717060c7c3cb10db3846d964411), which constructs wall-related vector from room bounds *5 and constants 40, -0.01. Raw transform values and ABI need actual ELF/NSO, not invented. 0093A950 (75daa3d36359331524b8a95d3b75001885f9efd0) under mutex enumerates providers and calls vtable+30, returns max height with -500 sentinel. 0148E51C compares sampled difference against +/-7 only in input+34 branch; no proof this is desktop height. 0/110 verified support heights. No new GLB or production changes.

Next R14O: extract four callback bodies/transform tables from authenticated ELF/NSO, trace layer1 actor transform and parent actor/locator, resolve 0093A950 provider classes separately, and compare 01500520 footprints with 110 model candidates. Keep original geometry packages unchanged until actual height evidence.
