# ACNH 3.0.3 — SearchRecordIdentityCore V6.3

## Independent V6.2 verification
[46797775754](https://github.com/969981/ACNH_Resources/actions/runs/46797775754) completed success, head f68c789dbe2d9d84a671cd83184b5328e2dc419c, job143176022118. Downloaded [artifact15564771781](https://github.com/969981/ACNH_Resources/actions/runs/46797775754/artifacts/15564771781), 26770 bytes; ZIP testzip returned None; SHA256 abf67b1e81aace7faa2e3bc83e19907839e9f401a29031d5fa1f3f151799ada8 matches published digest. Actual JSON contains seven source blobs, four anchors, 19 resolved table slots, 25 direct edges, 19 relative refs, six windows. Parallel run46797732656 success. All addresses below Main RVA unless explicitly Ghidra VA.

## ARRIVAL-330C join dispatch semantics
Actual 19 contiguous relocated table entries and code windows yield the following:
| Table | Target vector | Behavior |
|---|---|---|
|4959748|1C50D94,1C50D9C,1C50DAC|return0, U8+106==1, U8+120==1|
|4959760|1C50DBC,1C50DC4,1C50DFC|return0, validate/store short extended fields, validate/store long extended fields|
|4959778|1C50E34,1C50E3C,1C50E44|return0, U8+106, U8+120|
|4959790|1C50E4C,1C50E54,1C50E64,1C50E74,1C50E84|return0, two short predicates U8+106==1, two long predicates U8+120==1|
|49597B8|1C50E94,1C50E9C,1C50EA4,1C50EAC,1C50EB4|return0, two short getters U8+106, two long getters U8+120|
Complete contiguous code range [1C50D94,1C50EBC) 296 bytes SHA256 563568d61fa5e45575d215aaf4007d9485bf71c99d0f719d8a36447b51aa741a. 17/19 functions do not write memory. Two 56-byte functions 1C50DC4 and 1C50DFC read respectively +110/+111 and +130/+131; first U8 must be <=2, stored as DWORD Session+658, then second U8 must be <=3, stored DWORD Session+65C and returns1; failure returns0. First field can be written before second fails, so not transactional. None of these 19 functions copies 24-byte island identity or writes request attachment QWORDs. Do not infer active selector from this inventory.

## ARRIVAL-330B join publication negative evidence
Actual native [1C4C680,1C4CDA8) 1832B including terminal trap call, SHA256 c404b6048c6763ba8a087325bef1649cc820f7a9071ea583b1a0fe65c071e15f. At1C4C6D4/6D8/6EC/700 four STP XZR,XZR initialize 64B of stack request attachments (FP-70..-31 hex). 1C4C7F8 stores selected index W1 and computed count W8 (at least1) at FP-78. Readers1C4C814 BL1CBE988,1C4C8E4 BL1CBE5E4 receive separate SP+8 temporary output. Mode3 TBZ failure1C4C818 goes return-failure epilogue1C4CADC; ordinary TBZ1C4C8E8 goes directly to publication1C4CC08. At1C4CC08..54 loads request owner via GOT4AB21D0, copies index/count and eight stack QWORDs to owner+1D8..218. 1C4CCFC writes owner+1D0 byte1; 1C4CD18 stores Session+3E0 requested completion state,1C4CD40 invokes transition3DBB160 with state10. C export01d4c680 and complete 19 table bodies provide no explicit selected identity write to attachments; unknown external callback effects are not assumed. This closes the examined table-copy hypothesis, not an exhaustive proof that no other native path captures identity. Ordinary invalid reader path alone disproves the use of request flag as a valid identity gate.

## ARRIVAL-330D independent request publisher
[01dc5020.c](../derived/3.0.3/ghidra12.2/c/50/01dc5020.c) blob179f28b00ff71030f5ff95595da31916870ba78a. Receiver+8 must equal13, compares receiver+C4 index against request-owner search count P(owner+28)+20 (signed comparison, no independent negative-index gate in this C export). Publishes same request owner: +1D8 index,+1DC=1,+1E0/+1E8 two QWORDs from conditional separate global object +140/+148 (or zero), +1F0..218 zero, empty text, +1D0=1. Clears flags in separate record collection and transitions its own state14. This is an alternate publisher, not proof of an identity snapshot or arrival. Do not assign semantics to auxiliary values until actual consumer reviewed.

## Named session state callbacks
[01d41828.c](../derived/3.0.3/ghidra12.2/c/18/01d41828.c) blob042eaad9d045be6ce7073873dc8d61fb0fde9f44 registers:
| State | Ghidra entry/update/exit candidate pointers |
|---|---|
|10 cConnect|01D44764 / 01D447A8 / 01D448EC|
|12 cWaitEntry|01D44AE0 / 01D44B20 / 01D44C64|
|13 cEntry|01D44C68 / 01D44C6C / 01D44D28|
|15 cJoinGame|01D44FE8 / 01D450FC / 01D45244|
The first/second/third member slots are observed; lifecycle names entry/update/exit are hypotheses until execution is inspected. These provide concrete next extraction targets, not proof of request consumer.

## New extraction
[Script](../Scripts/acnh303_search_join_request_consumer.py) commit5152d38ba45ed9181e43e4eda97b618c34bb5eed; [CI](../.github/workflows/acnh303-search-join-request-consumer.yml) commit46031a88ca90e9ec094dcc83c834f3028365ecc4. Exact script/workflow readbacks passed. Pins two native ranges totaling2128 bytes, seven instruction sequences, 19 table slots and three C source blobs. Resolves request owner GOT and scans bounded root address formation candidates with nearby request offset accesses, one positive control at1C4CC08; emits five state/alternate publisher windows. Candidate offsets do not prove receiver liveness or ownership. New CI not yet checked. Next bind actual request consumer to selected search record, prove generation preservation and independently compare active field. Original content writer C138 remains open. runtime_verified=false; production_eligible=false. No live testing, actual identity data, or production CHS modifications.
