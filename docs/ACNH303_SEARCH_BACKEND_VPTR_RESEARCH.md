# ACNH 3.0.3 — SearchRecordIdentityCore V5.7

Related [[ACNH303_SEARCH_TASK_LIFECYCLE_RESEARCH]], [[ACNH303_SEARCH_READY_DISPATCH_RESEARCH]], [[ACNH303_SEARCH_CALLBACK_POLICY_RESEARCH]].

## Independent V5.6 evidence
[46777953552](https://github.com/969981/ACNH_Resources/actions/runs/46777953552) completed success, head7e9b0c9d6c94b12cfb0faadabbc897f199f73200, job143108281434. Downloaded [artifact15555930631](https://github.com/969981/ACNH_Resources/actions/runs/46777953552/artifacts/15555930631), 14971 bytes. Local ZIP testzip passed; SHA256 f07b72dfdb03ae42e80c01be1e9297ef412200d283fb441966f504f05ab68271 matches published digest. Actual JSON has five verified bodies (1080 bytes), 16 state entries, 24 wrapper neighbor slots (not all belong to same table), two initializer neighborhoods, five direct edges and five matching relative references. Parallel native XREF46777333146 completed success.

## ARRIVAL-375 named state map
Actual table at Main40E84E0, 64 bytes, SHA256 b2899351ddc8083edc4a1d18a48e34cfebdf00eca1d089d36bc2e8a0c5917ad0. Raw DWORD vector [26,26,26,26,8,9,10,11,26,26,26,26,26,26,26,26]. Only indices0,1,2,4,5,6,7,15 selected by cFindMatchDone mask0x80F7. Original [03bfad3c.c](../derived/3.0.3/ghidra12.2/c/ad/03bfad3c.c) blob0b4c8495ae8ceab4eef6668ae310e78ea2bc6d28 has 35 State:: names in order. Selected entries0/1/2/15 ->26 cDisconnect;4->8 cCreateMatchReady;5->9 cJoinMatchReady;6->10 cFindMatchReady;7->11 cFindParticipantMatchReady. Unselected entries do not establish a transition from this function. State29 cError,30 cSilentError correspond to alternate branch; state name does not prove game arrival.

## ARRIVAL-377 wrapper reconciliation
Actual relative slots:
| Address point | +0 | +8 | +10 |
|---|---|---|---|
|4A7C468|3B01BF0|3B01C4C|5D4C74|
|4A60280|3776484|37764E0|5D4C74|
|4A7C9C0|3B09A50|3B09A80|3B09B20|

Ordinary and participant dispatch bodies are byte-for-byte identical, 92B each, SHA256 867f6720e2ba6592693fe2dba8e59058833f065effafc5cdf7c8120060aad71c. Result wrapper dispatch is 48B, SHA256 52b4377681b3ac0186608aaff0c0852304b4b5a88565658d0947bdfce7bee404. All use captured receiver+8, function/member+10, encoded adjustment+18. Ordinary/participant null path returns zero; result wrapper simply returns. +8 methods allocate0x20 and copy capture words, then restore respective vptr; +10 methods return1. Other neighboring slots are not asserted to belong to the same tables. Wrapper types and captured members remain distinct even when instructions match.
Direct edges 3773880/3774068/3774070/3774078/3774080 ->3773890. Actual participant thunk377407C sets W1=4 then branches3773890. Bounded shared window [3773890,3773B90) shows initialization of receiver+2A0/+2A8/+280, registry+A4 bit0 set/wait, gate calls via registry+60 slots30/38, receiver slots10/28, and call377A040 with receiver+400 and composed parameter. In this bounded range no result callback execution is proven. Remaining tail required; no claim full CFG or runtime waiting semantics.

## ARRIVAL-376 backend candidate table boundary
Actual initializer neighbors have identical 23 contiguous relative function entries at 47F98E8..47F9998 and4A7C288..4A7C338 inclusive, vector starts5BFDF8,5BFE00,3AFAC80 and includes initializer3AFAD3C at index16. Following two qwords are zero at each location; preceding boundary was not captured. Two independent relocation locations for initializer do not by themselves identify vptr address point. Do not assign +40 to any target until constructor writes or dynamic receiver proven. Fourteen attempted C exports of candidate functions are unavailable (404/not retrieved), so next step is native extraction rather than inferred semantics. Complete vector is pinned by new scanner.

## New extraction
[Script](../Scripts/acnh303_search_backend_vptr.py) commit fd86d3106d623dc4d3ad440958579b18d80c08f8 fixes 16 map values, 35 original state names via pinned source, nine core wrapper slots, three full body hashes (232B) and both copies of 23-slot vector. Scans ADR and bounded ADRP+ADD/LDR forms against 80 aligned candidate address points in two neighborhoods and all relative GOT aliases, emits preceding/adjacent slots and method windows plus participant and matching tails. Candidate addresses and register proximity are not proof of a store into receiver vptr; all indirect execution still unverified. [CI](../.github/workflows/acnh303-search-backend-vptr.yml) commit c647de9e005512229e6c3f5d511f78c0a1450fc9. Exact script/workflow readbacks done. New CI not yet confirmed. Next verify constructor stores and vptr, identify actual Backend+40, then trace result callback consumer, host advertisement identity creation and CurrentField binding. No live identity data, production modifications or live testing. runtime_verified=false; production_eligible=false.
