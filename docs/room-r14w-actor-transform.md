# R14W — actor size and scene-bound lineage (static, CI pending)

Baseline R14V accepted run 46349679589. Research branch / draft PR #129 only.

## Actor size
01473944 reads actor+288/+28C into a temporary instance object, resolves ID using 0277D6C4, checks two cached row tables (04BB43C0 owner+57E58 and 04BC0428), stores valid row pointer at temporary+10, invokes 01AFB1A0. Output initialized with vptr PTR_DAT_04BB2E18+10 and zero dimensions. 01AFB1A0 (f6b6daebc5e4ff8f87f3426d4379b4cc2a77ba24) calls 01AEE3B4, reads ItemSize hashes 16B8F524/BCB13DAF, writes output+8/+C. A valid size row with absent instance row yields 2x2; early invalid-table exits can leave zero, so do not generalize fallback. 01AEE3B4 (c386cc1c11c913b4b26b553d9b160037d5bb95b2) has conditional bit2/3 and A4/A6 branches, dynamic row lookup when bit3 set. 0277D6C4 (5b75dfb5c3b94f70bf9d26e18fb4935646fb1a47) has identity path when byte3 low2=0, special IDs 16A1/3100, and remapping otherwise. No universal identity claim.
0153DFAC and 0153E274 compute u=(anchorX+width/2)*5, v=(anchorZ+height/2)*5 before 0153E6B0. No orientation swap in this size call itself. Both submit vector to child+68 virtual +100; E274 additionally submits angle via +160. Do not label concrete vtable target or world transform until pointer provenance is recovered. Static catalog dimensions and raw anchor are conditional candidates, not observed Actor fields.

## Scene bounds
01A4FA00 returns scene+38, so +14 corresponds to scene+4C. 017F7A50 and 017F7884 (c7e90acf6378dee6ac3041d06268ed039e5cace4) both write bounds output+10/+14/+20/+24. 017F7884 sorts dynamic pairs DAT_05292338+D88/D98 and D8C/D9C, with null-owner fallback 0..16 and unrelated-hash fallback 26..37. 017F7A50 has multiple static/dynamic paths; +14 is minimum of second coordinate pair in dynamic path. If output alias is scene+38, +14 is scene+4C, but direct producer-to-scene alias remains unproven. Need caller dataflow, active scene hash and any other writers. No fixed B applied to all rooms.

## Height
0093A950 iterates provider +30 under mutex and selects maximum returned height, with -500 empty/sentinel. This does not yet establish indoor tabletop provider, collision resource or parent-specific Y. Do not use sentinel, mesh AABB top or prior request collider -30/100 as support height.

## Reproducible next evidence
Script e27d0c55eded448a64a6294045ae0531e0559fad, workflow af8065de5bcd008c3310d9ad93d09bfeab154255. Authenticated NSO/ELF, aligned direct B/BL encoding scan for eight targets with byte-matched windows; relocation pointer candidates are not class attribution. Pinned R14V wall_inputs and R14T catalog; conditional size-aware centers preserve npc/ordinal, reject markers and unsupported profile, keep native_xyz null. CI results not yet accepted. No new actual heights (0/110), native wall xyz (0/608), rendered GLBs or production changes. Next use actual call windows to prove output alias and actor vptr; trace height caller into layer1 transform, resolve model collider source.
