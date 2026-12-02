# ACNH 3.0.3 — SearchRecordIdentityCore V5.8

Related [[ACNH303_SEARCH_BACKEND_VPTR_RESEARCH]], [[ACNH303_SEARCH_TASK_LIFECYCLE_RESEARCH]], [[ACNH303_SEARCH_READY_DISPATCH_RESEARCH]].

## Independent V5.7 CI
[46779768244](https://github.com/969981/ACNH_Resources/actions/runs/46779768244) completed success, head c647de9e005512229e6c3f5d511f78c0a1450fc9, job143114555905. Actual [artifact15555912039](https://github.com/969981/ACNH_Resources/actions/runs/46779768244/artifacts/15555912039), 29390 bytes, local ZIP testzip passed. SHA256 762c79b511d3eec7231442e43df5c5f3f2648475d5a3e9ae04c39d979a8e3471 matches published digest. Read actual arrival_search_backend_vptr.json: 16 state entries, 9 wrapper slots, 3 wrapper hashes, 23 identical vector slots, 18 address-formation candidates, 2 GOT aliases. Parallel native XREF46779642101 completed success. All addresses Main RVA except Ghidra C export VAs.

## ARRIVAL-376B constructor address points
Actual 5BF55C..564 ADRP+ADD+STR writes 47F98B8 to [X19]. [006bf3f0.c](../derived/3.0.3/ghidra12.2/c/f3/006bf3f0.c) blob5f21c9e35c2bb07b8a64406050f70d97558d15fa confirms 0x438-byte allocation, initialization and final vptr store PTR_LAB_048f98b8. Second construction window3B033C4..342C allocates0x438, preserves X20, loads GOT4AD2D20 at3B0340C (relative target4A7C248), adds10 at3B03424, STP X8,XZR,[X20] at3B0342C. Thus two actual constructed address points47F98B8 and4A7C258. Each has 29 contiguous relocated code pointers, preceded/followed by two zero QWORDs in extracted neighborhoods. 26/29 slots identical; differences at +8/+10/+18 (A5BFBE8/5BFC48/5BFD98; B3B0189C/3B018FC/3B019F4). Both +B0 initializer3AFAD3C. Previously identical 23-slot vector starts at+30. Exact construction writes established, exclusive runtime object ownership not established. Other candidate hits include stale ADRP register pairings after a second ADRP, e.g.17C35D4/17C35E8; exclude those. GOT4AD2CE8 ->4A7C208 at3B02A94..AA4 constructs separate eight-byte object with address point4A7C218 and stores at owner+3D0, not backend vptr.

## ARRIVAL-376C actual predicate correction
Both address points share:
| Slot | Target | Behavior |
|---|---|---|
|40|3AFAC80|U32(receiver+38)==4, cLogIn|
|48|3AFAC90|U32(receiver+38)==6, cLocalInit|
|50|3AFACA0|U32(receiver+38)==12, cFindMatchDone|
|58|3AFACB0|tail-dispatch registry P(Main+59E6A60)+68 object's vslotA0|
|60|3AFACCC|U32(receiver+38)==24, cFixed|
|68|5BFE08|U8(receiver+1A)|
|70|5BFE10|U8(receiver+1B)|
|78|3B09B70|tail-dispatch registry+68 object's vslot48|
|80|3AFACDC|vslot58 gate, receiver+E8 mask5, then state mask0x1CFFFF or state>22|
|98|3B09C88|tail-dispatch registry+68 object's vslotA8|

Four state equality functions are each16 bytes, same LDR/CMP/CSET/RET structure; 3AFACB0 and 3B09B70/3B09C88 each28 bytes. Full machine code hashes pinned in new extractor. Original state names independently recovered V5.7 from 03bfad3c.c. 3B09B8C at+88 is mode-conditional dispatch; no full business name assigned.
Prior ordinary job member3B02264 (LDR vptr, LDR vslot40, BR X1) is, for these two address points, a cLogIn predicate, NOT a network search task executor. Revise previous label “backend job executor” to “job predicate thunk”; actual scheduler interpretation of return value and captured receiver runtime binding remain open. Upper cFindSession's backend+50 test corresponds to cFindMatchDone for these constructed address points. It proves only a lower state, not network success, result callback execution or arrival. Actual map identity still independent. Do not substitute state12 for remote identity.

## New extraction
[Script](../Scripts/acnh303_search_backend_predicates.py) commit f906de5c63e26835076bf96c12cd49efc062b755 pins 58 slots, 11 body hashes, two constructor byte sequences, factory C blob and GOT relocation. Inventories direct/relative refs to six targets, root59EC400 aliases and immediate STR Xn at offset3D8 candidates; emits bounded windows for both construction paths, predicate thunk and differing +10 methods. STR displacement alone does not bind owner. [CI](../.github/workflows/acnh303-search-backend-predicates.yml) commit a678209d67fec48ae15b22d73867482f5e21ac27. Exact readbacks completed; two initial workflow create attempts returned409 due to parallel updates, retry succeeded without overwriting other work. New CI not yet checked. Next trace differing virtual methods and actual root publication, locate job predicate consumer and distinct result-callback execution, then host advertisement producer and CurrentField identity. No live testing, live identity data or production modifications. runtime_verified=false; production_eligible=false.
