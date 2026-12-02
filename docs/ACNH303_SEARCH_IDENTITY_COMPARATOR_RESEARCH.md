# ACNH 3.0.3 — SearchRecordIdentityCore V6.1

## Independent V6.0 verification
[46793750073](https://github.com/969981/ACNH_Resources/actions/runs/46793750073) completed success, head98f3a9796cbdaec8245bbd403929888c10fe5a42, job143162523291. Actual artifact15562693368 downloaded, 36357 bytes; local ZIP testzip returned None. Independently computed SHA256 f1b9fb6b65e3a9ba81aec0d15f471af44ad0d3f0c5f711231bc44a4394f6f9fe equals published digest. Actual JSON: ten range hashes, 2280 pinned bytes, six source blobs, eight verified slots, four anchors, 779 direct-edge candidates, three relative refs, two overlay neighborhoods and five windows. Parallel native XREF46793683288 success. All addresses Main RVA unless explicitly Ghidra VA.

## ARRIVAL-384A native identity-comparison compatibility
Independent [020b7510.c](../derived/3.0.3/ghidra12.2/c/75/020b7510.c) blob2f881a07084e5664f341988d38f4f82b6f1fd036 lines45–70 obtains descriptor through FUN_026eec4c(DAT_05574040,*param_1), acquires optional descriptor+28 guard, loads descriptor+8 and +10, calls FUN_0265e130(iVar17,B+0xC138). [0265e130.c](../derived/3.0.3/ghidra12.2/c/e1/0265e130.c) blob388b4b0a1f86093091cf1f83cc1becae12e9ec2e passes this exact pointer to FUN_026692d0; chooses a different lookup path depending on result. [026692d0.c](../derived/3.0.3/ghidra12.2/c/92/026692d0.c) blob2eb0a9ee5a3d2dca0ed199a34701db1807228b09 is the previously studied map identity comparator: if source DWORD+1C or DWORD+0 is zero it returns true; otherwise gets active storage via SaveDataMgr+453 bit0 and descriptor+E7270/+E7278 summed identity pointer, compares DWORD+0 and, when both U16+4 are nonzero, all 20 bytes at+4..17. If either text starts with zero, only DWORD+0 is compared. Active CommonSave identity offset+1E3828 is the prior descriptor binding result, not a newly observed direct store here. Therefore B+C138 is natively comparison-compatible with the island identity prefix, not just a size match. It is NOT a proof of the equality of an arbitrary received search result, selected target and active field, nor a strict comparator because of permissive fallback.
Additional [027e11d0.c](../derived/3.0.3/ghidra12.2/c/11/027e11d0.c) blob08cf47d94fd3983d032e1610eb5566b79a1d57a1 passes descriptor+B+C138 to [026698a0.c](../derived/3.0.3/ghidra12.2/c/98/026698a0.c) blobd7c7ee5800afaa542cf31e3fce53d14307d0eef4. This scans eight local saved player descriptors, compares source+1C DWORD and +20..33 20 bytes with candidate at descriptor+17B90/+17B98 summed base, then compares island prefix using 4/24-byte fallback and returns index or -1. Distinguishes island prefix and player-associated fields; no assertion of all field names.

## ARRIVAL-381A typed descriptor binding
[027366c0.c](../derived/3.0.3/ghidra12.2/c/66/027366c0.c) blobf3f1d75d716696314a54f51d44048ca8e844f2a4 line53 calls FUN_02719548 on a descriptor member with base pointer player data+C138. [02719548.c](../derived/3.0.3/ghidra12.2/c/95/02719548.c) blob9637e1df820edaf1769aea679e28107ca74e4e12 binds separate subobjects at +0,+4,+18,+1C,+20,+38 of the passed pointer. Thus typed binding supports separate island prefix fields and additional player-associated fields. Not a content writer; actual original content assignment and literal class name still open. C evidence pinned in new scanner, native edges pending new CI.

## ARRIVAL-382A overlay behavior
Actual V6.0 artifact contains eight relocated neighboring slots from4943148 and eight from4943188; their full boundary and live selector are still unknown. For first neighborhood:
| Slot | Target | Observed behavior |
|---|---|---|
|4943148|1B74C0C|clear header+0..17, category+18=2|
|4943150|1B74C34|same clearing then generated 32-bit high-bit-set value at+0; nested dispatch at4943160 indexed by input+2C; category low byte from input+30|
|4943158|1B74D30|same clear as index0|
|4943160|1B74D58|copy 20 bytes from input into header+4..17|
|4943168|1B74D7C|conditional text conversion into header+4 using helper2806C90, no full-ID write observed|
|4943170|1B74E48|return0|
|4943178|1B74E50|return input DWORD+4|
|4943180|1B74E58|return input DWORD+0|
The last three are neighboring getter-like entries, not asserted valid outer overlay indices. 1B74C34 has 252 bytes including trap path, initializes a new value via helper3F030C0 and arithmetic, not proof of persistent village ID. Nested 1B74D58 and 1B74D7C change text; no proof of which selector is active. Variant1 must remain separately classified; zeroed or generated identity must not be treated as the same as an authenticated target. No algorithm for impersonation or credential manipulation, no live values collected.
Second neighborhood starts4943188: first four targets1B74E60/E68/E70/E78 return0, input DWORD+8, input DWORD+4,0 respectively; remaining slots49431A8..C0 point to E80/E9C/EA4/EAC, not asserted as one getter table boundary. E80 observed writes an input DWORD to nested destination and returns1; do not assign a pure getter semantic to all neighbors.
12 machine-code ranges total628 bytes pinned (including first eight neighbor bodies and first four second-neighborhood bodies). 16 raw relocation slots pinned. This is static behavioral analysis only.

## New CI
[Script](../Scripts/acnh303_search_identity_comparator.py) commit37f0dc3375344603dfd33471e247ff8ec6d4310e, [workflow](../.github/workflows/acnh303-search-identity-comparator.yml) commit1fbbc2406b23545b124e3c440a8e83e62b27d052. Exact readbacks completed. New CI asserts seven C blobs, 12 range hashes, 16 relocation slots, four bounded direct caller controls, emits native windows and reference inventory. New CI not yet verified. Next find actual content writers via typed binding, confirm active selector for Variant1, and close search selection/transport/field identity binding. runtime_verified=false; production_eligible=false. No production CHS changes or live testing.
