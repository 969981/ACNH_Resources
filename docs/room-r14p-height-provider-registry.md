# R14P — collision provider registry correction and native item identity pilot

Baseline f923ba4cda138831394d53bb51b3569f2f1ff739. Research draft PR #129. This supersedes the incorrect two-list interpretation in R14O section 4.

## One intrusive doubly linked list, not two

0093A950 (75daa3d36359331524b8a95d3b75001885f9efd0) operates on manager+28. Its relative +28 mutex = manager+50; +48 sentinel = manager+70; +50 tail = manager+78; +5C signed node offset = manager+84. Empty is tail==sentinel. Traversal subtracts offset from tail, invokes object vtable+30, follows node+8 (previous), terminates at sentinel-offset. 0138E1E0 inserts at manager+70 under same lock, sets new node.next=old head, node.prev=sentinel, and old head.prev=new node (including sentinel.prev/tail for first insert). 0138E0A0 (6768f4fe34c606d45cede37857138f34df412b23), 0138DD70, 00960AA0 (40c20babac48fd44505ea0180bc391deeacb6144), 00961560 (8c4c4809f939ee3cc1e9779a3533cb3ffe2201ff), 00961CFC (f8bf0cb3f0d0811548535c93709425ea7cdd2111) unlink both neighbors, zero node links, decrement manager+80 and invoke object+20 slot. Thus +70 and +78 are head/tail of SAME list; correction is based on address arithmetic and link writes, not runtime observation. No claim that every registered provider returns a valid furniture surface height.

0093AB70 (ff0687d539ea773d42eafb2107acb7d0bda744d7) traverses identical tail/sentinel/node offset and invokes vtable+38, chooses greatest height and copies associated detailed hit data. This supplies an independent path for future surface attribution. -500 sentinel when empty. No slot concrete target yet.

## Registration families

0375E404 (4ddf2bf03c09a648990d3188bd0f8215b79e6e2e) registers six embedded providers at owner offsets 68,258,448,638,828,A18, stride 1F0; each is linked only when its +8/+10 links both zero, manager present. Parameters use grid bounds*5 and constants -30/100; no verified furniture desktop height. 0375ECB0 (7868162842f28b7af530f2a4ee69ffc7334034ff) unlinks the same six, calls each +20 cleanup and zeroes geometry fields. These six are not a count of physical walls, furniture or support surfaces.

02048934 (98aad7d42b5f3d1c97f83ded3821b103ea2975f0) allocates 0x1F0, initializes vptr PTR_DAT_04BB5CB0+10, link offsets +8/+10, subtype records with PTR_DAT_04BB5BA8+10, registers on same list. Owner maintains pointer array +2C8, count +2C0, capacity +2C4. 020475D0 (82637e11e2e5c7e8983b4757381b1509d7152418) iterates that array, unlinks, calls +20 then +18 and clears count. Static vptr token identified; no raw virtual table values resolved. 00960E20 (f337d376f6cb8355f25adb52693eee0243a25d0c) uses PTR_LAB_0492A770 then base PTR_DAT_04BB5C98+10 and separate grid registration cleanup; do not equate these classes.

## Separate grid query path

0093B024 (5400fa311daf10b36f24e2f496f7b0e9cb85c432) uses submanager+80 = manager+A8, calls 00962700 (d2e37c358d8306c28ee18910736f236a65b278a9) with mode bit1. This routine maps X/Z into 5-unit grid, bounds checks width+38/depth+3C; out-of-bounds returns100, records stride34 from primary +50 and optional +60, selects four local triangular regions with height triples at 0/C/18/24 and type bytes 30..33. Branch uses normalized plane interpolation or direct flat height according to flags in +70 bit16/17. Not proven to be tabletop-specific; distinguish 100 out-of-bounds from -500 manager missing/no provider. 0094BA6C and 0094BC08 are other direct grid consumers. Do not equate grid interpolation with final actor model Y.

## Native item identity pilot

Fetched R14D SUPPORT list directly (110 unique names) and existing original ItemParam/ItemRemake cross-reference CSV (424a12e96fa4e9610aa5c0e72fd04f5499f165f0), actual JS exact string join: 39/110 unique name->ID and source row, zero ambiguous in that limited crossref; 71 unmatched in this subset only, not absent from original ItemParam. Examples FtrWoodenChest 2560 row1423; FtrIronTableM 3560 row1992; FtrIronwoodCupboard 3271 row1805; FtrIronwoodTableM 3194 row1753; FtrCushionJapanPile 7048 row4446. Full ItemParam.csv connector returned empty content even with line range; metadata (cae3ca7db886817dbd50a90c507caff275de5905) accessible, 11178 rows, 107 hashes, stride548. No complete size-ID join verified. CRC32 trial of 29 obvious candidate field names against schema produced no matches; do not infer unknown name. Existing ItemSize 28/28 dimension validation from R14O unchanged. Full 110 dimensions and support bounds not published.

## Next

Recover relocation-backed concrete vtable targets for PTR_DAT_04BB5CB0+10 and other registered providers, trace height+38 detailed hit record, locate actor-layer1 transform writer independently. Read complete original ItemParam/BCSV or verified compact export to join remaining 71 identities and locate size selector, then evaluate support footprint. 22/36 wall coefficients unchanged. 0/110 actual support height verified. No new CI, original binary replay, GLB, or production changes.
