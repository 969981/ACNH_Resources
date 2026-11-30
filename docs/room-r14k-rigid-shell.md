# R14K — rigid rest geometry and native shell module records

## Independent validation

- R14J CI 46336922879 / artifact 15340701377: 4 models, 18 meshes, 4078 triangles, max native bounding-box error 4.76837158203125e-7. Artifact SHA256 3c30cd4acdc62c7e2db1ad797ece8085d02f8217359155ab1642fc22d957498c.
- R14K CI 46337470477 / artifact 15340607235: 12 rigid-only models, 13 meshes, 19577 triangles, max native bounding-box error 4.76837158203125e-7. 60 SHA-pinned room module BFRES sources (16 ceilings, 11 entrances, 4 outside, 23 window fittings, 6 window walls). Artifact SHA256 42edbd2e0d24fb65b28cbba21cdb6c588d5458379cb25e9ef341a72333dca67b.
- Local FurnitureGeometryCore V1.2 candidate combines verified 16 CI rest GLBs with 94 identity-root unskinned models; all 110 GLBs reloaded and triangle counts checked. 156 shapes, 146871 triangles, coverage 852/852 relations. Recomputed horizontal-plane candidates in exported model coordinates. 80 input manifest entries verified, final 116 output hashes verified. Local ZIP SHA256 f51dac96e8266094ed394fafe4748161fd43b5f46a10e40055d4c309f710ae2f. ZIP not published in GitHub. No verified native placement height, shader parity, animation or runtime state.

## 0x0179EEA0 module record submission

Decompiled source: derived/3.0.3/ghidra12.2/c/ee/0179eea0.c (Git blob 136a774bb3230caca4c922e6336bb92b39dde006).
Eight entries, stride 0x1A0, first-byte occupancy. Searches first empty entry and returns without a write if all eight are occupied. This is a per-buffer capacity, not a whole-room module limit.

| Destination relative offset | observed value |
|---|---|
| 0x00 | occupied=1 |
| 0x10 | source +0x04 (when owner non-null) |
| 0x14 | owner +0x230 if destination zero |
| 0x78/0x80/0x88/0x90 | callback table, self, callback entry, zero |
| 0xC8..0xF3 | exact copy of source +0x00..0x2B |
| 0xD0/0xD4/0xD8 | caller x/y/z float candidates from 0179e460 |
| 0x100 | preexisting string destination pointer |
| 0x108 | string buffer capacity |
| 0x190/0x198 | source +0xC8/+0xD0 copied as two u64 |
Resource string copied from source +0x38 pointer, bounded by destination capacity. Remaining copied scalar meanings are unverified.

Static direct call references located in six decompiled functions: 01790630, 01791750, 0179e460, 0179f0d0, 0179f740, 017a1380. No claim these exhaust all machine-code callers. In 0179e460 continuous-wall branch, width = 2*field_F64+4, depth = 2*field_F68+4, x=160-width*5+10, z=160-depth*5, module spacing 20; for width/depth=6, x 140/160/180, z 130. Entries carry raw paired flags (0,2), (2,4), (4,6) for this 6-wide branch. Other directional routines use +/-20 and window/entrance branches +/-10 offsets. Do not assign raw flags to door/window/UV semantics without consumer evidence.

Next: extract shell module geometry and material slots; trace room scene selection, slot consumer, window/entrance choices and UV transforms; verify placement height independent of mesh candidates. Keep PR #129 draft; no default/store changes.
