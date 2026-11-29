# VTP-007 R2 / VTP-008 — wardrobe record, filtering and staging-to-resident edge
2026-11-29. Extends VILLAGER_WARDROBE_TRANSFER.md at 42ed129. Source-grade static Ghidra C export and upstream NHSE cross-check only. No fresh NSO machine-code or physical network execution.

## 1. Record layout (native constructor)
NHSE NHSE.Core/Structures/Item/VillagerItem.cs blob 589ad7451b14668e36fe3ffdca1022ff2f71fe02 names extra fields U08...U28, not known meanings. Original 027d2090.c blob db444a42bd2a1840750b320e3185c3c0eef7c853 supplies exact writes:
|offset|width|observed|
|---|---:|---|
|00|2|raw item identity field|
|02|1|item byte copied|
|03|1|item byte copied, conditional comparison in 0277d7b4|
|04|4|item parameter word copied|
|08|28|source metadata block; clear when first u32=0, otherwise copy 28 bytes|
|24|4|param4/source-state code; 7 occurs in default room initialization|
|28|1|param5|
|29|1|DAT_05453f1c|
|2A|1|not assigned by this constructor; unknown|
|2B|1|param6 & 1|
The 8-byte item prefix can be normalized for internal category 0x49. 026b3eb8.c blob d037e1e27ac1f1c25544cf36277512e9818a91fa inserts through 0268f390 then copies fields into selected stock slot, including +24/+28/+29/+2B. 026b38f0.c blob 759d9f232e567cef0e142c77506e20ada95aff49 checks item matches but differing metadata (selected +08..+1F fields); full 28-byte metadata semantic unresolved. No arbitrary template-writing recipe.
## 2. Native stock routing and source-state
0268f390.c blob 705ec215d4d2db1c27c56e382e2a2b722ad6cd25 calls 026b39a0 then chooses wear count24 (return1), furniture count32 (return2), rejects other returns. Actual constructor 027d2090 called for selected slot.
026b39a0.c blob 15947c4443189b758a61cfe99162458f8faf691d reads runtime kind remap DAT_05326ec0/DAT_05326ec8, validates ItemParam and switches:
- wear: 9,10,13,14,15,16,17,18,19,20,24,25,28,50
- furniture: 0,1,2,73,86,105,106,107,114,116,117,119,164,165,166,167
- default: reject.
ItemKind.csv row-order candidate for wear (NOT verified runtime enum mapping): Tops, OnePiece, Bottoms, Socks, Shoes, Cap, Helmet, Accessory, Bag, Umbrella, FishingRod, Net, Watering, FierworkHand. This is storage routing, not actual NPC visual compatibility or gift acceptance. Do not join CSV UniqueID to runtime index. 14 and 16 switch cases confirmed; exact labels require runtime remap producer.
0268c7a0.c blob 38b61e861a6ba82a73a7b25e68e5174a2c0791b4 uses 0268f390 with code7 for several default initialization item paths, and code0 for other selected items. 026b26a0.c uses code7 for default NpcRoom items. 01b37320.c blob d032638b50429d79c889e227491fc4a60d46b799 uses code6 with contextual metadata; do not call code6 gifted until event caller is proven. Codes0/6/7 observed, enum incomplete. Code7 is strong default-origin candidate, not a universal rule.
## 3. Filter identity semantics
0277d7b4.c blob b7c430ebf42db52f791d269cc145bfbe52d426aa first compares canonical IDs via 0277d6c4; when both records meet 01b032d0 and nonzero 0x03000000 flags, also compares byte+3. Otherwise same canonical ID can compare equal. Not a memcmp of full item or wardrobe slot; color/freeparam equivalence not established. 02699290 uses this comparison only under relevant BirthType, resource validity and +24==7 for selected NpcRoom-derived items. Repeated matching entries may be removed; then compaction; no blanket clear proved. Compare canonical items plus raw parameters in tests.
## 4. Close receiver staging-to-resident edge
01dabb40.c blob 8af8975f55058f236df33c6baad365cae9203a93 lines 310–357 reads InducedNpcNum, iterates three global staging slots beginning DAT_05407648, verifies valid identity. If 026b0f90(record)==1 (InducementAtMovingDay in prior source research), calls 027e9ff0(save_payload,record); success skips pending insertion. Otherwise or on insertion failure copies to save payload+0xbf670+slot*0x13230 then calls 02690d60 and 026b0ab8. Fourth global DAT_05440cd8 handled in pending branch. Clears all staging objects and count. This proves direct static callback-storage to consumer edge, not unconditional success or actual network reception. Prior 020d87d4 writes these exact global objects.
02690d60.c blob 2e299ebb78a55c40ca1f4ed6fae0220e36b24311 (correct directory 0d, prior attempted 90 returned 404) clears selected memory/event fields; resets phrase region [10768,1094c) (length1e4), invokes 029071fc, resets date +12670. Region ends exactly at wardrobe start; no direct wardrobe or furniture writes in this function. Called both pending insertion and 027e9ff0. Downstream callees require audit; cannot guarantee all fields persist. 027e8410.c blob 33a86264514af32ab65b72f085580e1c62299359 also copies a candidate resident, updates MoveInCompletion, calls 027dc31c/027dc460; caller 027d3750 observed. Relation to pending slots needs more work.
## 5. Gates and next tests
VTP-007E upgraded partial -> direct staging-to-resident static edge verified (conditional success). VTP-008 slot layout widths and writes confirmed, enum meaning partial. VTP-011 native routing candidate established, exact runtime kind mapping and visual eligibility pending. VTP-007D actual network transport invocation and VTP-007F physical destination save/reload unchanged. No product authorization changed. 
Next: trace 01b37320 caller to actual gift event and all code producers, locate DAT_05326ec8 population, examine 020d8174 vtables 04a5a608/04a734d0 against relocation data, audit 027dc460/027dc31c and 029071fc. On backed-up test islands record control/one gift/multi-variant/accessory and 24-slot boundary; compare ID + parameter multiset, metadata and active outfit separately; no actual live test performed here. Do not bypass collab restrictions.
