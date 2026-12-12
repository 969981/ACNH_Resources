# R14O — wall transform initializer and support-grid data lineage

Baseline e18025f16cee8caf7fab5ed4b68728f6a80ced18, PR #129 draft. Static analysis; no new CI, no original binary replay, no new GLB or verified heights.

## 1. Wall transform table initializer

0153F450 (_INIT_4692), C blob f7e5c7f205a8b1fbabd542f0cbf538cb1c95adcf, explicitly initializes 22 of 36 consecutive candidate float32 cells at VA 05214C70..05214CFC. Actual JS parsed assignments, converted 3F800000/BF800000/0 to +1/-1/0; unknown cells remain null. Four rows stride 0x24 in memory order (not yet confirmed mathematical matrix convention):

| Type | VA | Nine float cells in memory order |
|---|---|---|
|2|05214C70|1,0,null,0,null,0,null,-1,0|
|3|05214C94|null,0,-1,0,null,0,null,-1,0|
|4|05214CB8|-1,0,null,0,null,0,null,-1,null|
|5|05214CDC|0,null,1,0,null,0,null,-1,null|

0153E900 blob ffb10b9f40a7eab37976318cbb1914b8c98e7b53 is another consumer of +0/+4/+8 coefficients and 0153ECC4 boundary origin. For type2..5, computes projected component dot(input-origin, first three floats) + minRoomAxis*5. Type3/5 select second horizontal bound. Some ABI artifacts remain in C; do not silently fill unknown cells or label compass directions. 0153E6B0 uses the same base and stride but different coefficients. 0153ECC4 already documented R14N. Raw NSO/ELF not locally available this turn; initializer writes are not a raw table dump. Existing CI workflow is push-filtered to default branch or workflow_dispatch; no dispatch tool available. No changes to default branch to force it.

## 2. ItemSize dimensional field lineage

01AFB1A0 (f6b6daebc5e4ff8f87f3426d4379b4cc2a77ba24) calls 01AEE3B4 and reads table DAT_0532A770, BCSV hashes 16B8F524 and BCB13DAF as u8 fields, outputs +8/+C. 01AFB7FC (13e5664fd9182271290dec3f38d5c7fee81ec72d) calls dimension getter and 01AFB8E8, forms inclusive bounds with max dimension minus 1; swaps orientation when applicable. 01AEE3B4 (c386cc1c11c913b4b26b553d9b160037d5bb95b2) returns dynamic enum <0x1c from multiple row caches. Do not equate raw ItemSize ID to runtime row index. 

Actual complete ItemSize.csv (47426a5706883547d5728acb163657c4972a4407) and metadata (f18f1f457bd870475244c2c745cdb40b2aef242a): 28 rows, 28 unique IDs, 28 unique resource labels, width 80 bytes, 8 fields. 16B8F524 at +14 and BCB13DAF at +15 (decimal), each one byte. Actual JS check for all labels parsed N_0 or N_5 horizontal dimensions, compared 2*label size against both raw dimensions: 28/28 match, 0 mismatches. Normal 10, Wall 8, Rug 9, Pillar 1. Examples 1x1=2x2 half-cells, 2x1=4x2, 1.5x1.5=3x3, 0.5x0.5 pillar=1x1, 5x5 rug=10x10. No claim these dimensions equal mesh bounding boxes or tabletop support footprint. No new join against all 110 support candidates.

## 3. Independent consumers of support footprint

- 022ACC00 (86817ca5d86180135fe20a456bbd463fa8b24ae8): reads lower layer0 item and anchor via 01A5033C, scans requested upper-layer cells through 01A50240 and rejects occupied cells, checks parent type range1..6, calls 01500520 and compares requested child rectangle against inclusive support rectangle; optional second parent lookup must resolve same anchor, then submits through 022AB010 -> 01392F28 -> 01395654. On successful request also calls 022AB224. These are request/grid paths, no direct actor transform yet.
- 01388CF0 (c3ed57f7d45e76dbd590416d52f93bf3aadc3551): scans room layer0 pointer +D0 and layer1 pointer +E0; queries upper record, resolves lower record through 012E4F58 (including anchor), calculates support bounds with 01500520 and child rectangle via 01AFB480. Invalid cases call 012E5AF4 on upper layer. This is a separate record maintenance/cleanup consumer; do not assert all callers are room loading.
- 02696300 (5f2beceda8850b7112323e41850067cc497fa92f): loops 0x1B0 bytes with stride0xC = 36 records; output stride0x30. When input record +1F=0 and metadata type1..6, invokes 01500520 using record +1C/+1D signed grid and +1E rotation. Actual support bounds populated in output; +28 metadata enum <21. Do not claim 36 is maximum room items.

## 4. Placement request lifecycle and distinct collision list

01392F28 / 01393290 / 013930E4 -> 01398524 (53091fa1e2cf8e0eb6c640048b7fa0055d91d876) serializes short grid bounds and flags; 01395654 (78010bd33701a48220198f6a59163f62fa0a4808) uses record stride0x518, state +2C, copies request into +58 pointed object and calls 01395DD4 (8d3cfc4032429bc417e2366e19ceb0bda1ea2919), 013961B0, 01396358. 01395DD4 creates request at +108 or stack, calls 0138DFC8 and 0138F8C0; latter performs planar rectangle/point validity checks and falls back to 0138EF70. 0138E1E0 (1f5ca683b73a4bf577b327a7b45f070656e7d76d) derives rectangle width/depth=(max-min+1)*5, center=(min+max+1)*2.5; writes constants -30/100 in collider-shaped fields, registers nodes on DAT_04CFAE30+70, protected by mutex +50. These values do NOT prove actual furniture support height. 0093A950 height provider registry is a separate list at DAT_04CFAE30+28+50 = +78, mutex +28+28=+50. Same owner and mutex do not imply same providers. 0094F034 (cd6ebfe49c387eefd542adf3bfe09dc207301291) initializes separate collision-related subobjects; virtual slot targets unresolved.

## 5. Next

R14P: resolve actual layer1 actor/model transform independently of placement request; locate 0093A950 +78 list registration (not +70 request collider), identify vtable+30 provider; recover 14 unknown wall coefficients via binary initializer instructions; associate 110 support model keys with original ItemParam metadata and distinguish runtime enums from BCSV IDs. No native support heights verified (0/110). No changes to GLB or store, keep PR #129 draft.
