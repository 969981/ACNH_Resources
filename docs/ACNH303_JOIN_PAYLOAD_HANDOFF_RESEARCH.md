# ACNH 3.0.3 — SearchRecordIdentityCore V7.4

## V7.3 independent acceptance
[46817104379](https://github.com/969981/ACNH_Resources/actions/runs/46817104379) completed success, head f7f29f7847df78cb4abf4a4aacaa1aca5024e6fd. Actual downloaded [artifact15572634442](https://github.com/969981/ACNH_Resources/actions/runs/46817104379/artifacts/15572634442), 20599 bytes, ZIP testzip returned None, SHA256 f90eaf89f48c4706fb02aa3b2deaadf3439648f60644e304ab0dce8f9e02dd44 equals published digest. JSON seven source hashes, six positive controls, 69 register address candidates. Offset counts 20E0:18,2110:17,20D8:14,5130:8,2310:5,6438:4,5180:2,6440:1. Parallel XREF46816944116 success. Candidates are not 69 confirmed object readers.

## ARRIVAL-394G5 three owner handoff paths
Original artifact exact 20-byte ranges:
- 3773E24..34: LDR X8,[X19,#270]; MOV W9,20D8; ADD X0,X8,X9; SUB X8,X29,10; BL377A470. SHA256 58d9cda5fde16ee61b97af6b6af454cf3f0a4e20daf686f55f98a1e45a46ef54.
- 3778F04..14: LDR X8,[X19,#240]; MOV W9,6438; ADD X0,X8,X9; ADD X8,SP,30; BL377A470. SHA256 fab0acfdb1782e5869b011806e59efa4e399ab4e77595dfe28f85d5c05424cbf.
- 3781A2C..3C: LDR X8,[X19,#30]; MOV W9,5130; ADD X0,X8,X9; SUB X8,X29,10; BL377A470. SHA256 6329c1b222a20f9f3bc215b394fd4d09d91725de4c3444b023280d5cdf5aaf15.
Main RVAs, hex. These are consistent with previously verified owner/member/mode layout, but complete enclosing function entry and X19 provenance are not newly proved by these bounded windows. First two paths follow indirect BR branches, selection condition not recovered. Third is also conditional. Do not assume all execute on every Join.
X0 carries the subobject, X8 the separate result storage, consistent with AArch64 indirect result ABI. Ghidra parameter order is not the authoritative machine-level ABI.

## Lower submission and virtual gates
[0387a470.c](../derived/3.0.3/ghidra12.2/c/a4/0387a470.c) blob70255daa8ecb554112484ef449c6e162757b5e65: calls FUN_0029a934 with result, global interface and subobject; lower result processing and poll/SleepThread. Exact ABI forwarding to be checked in native windows, no operation name assigned.
[0029a934.c](../derived/3.0.3/ghidra12.2/c/a9/0029a934.c) blob59b8d1d89bf1229c0673f899d683fa05cdba4e8e: checks interface+110 !=1, resets pending+140 if nonzero, rejects null argument, requires +D0==1/+D4==0, submits FUN_002938cc with interface+30 and +110, sets +140=4 only after zero result.
[002938cc.c](../derived/3.0.3/ghidra12.2/c/38/002938cc.c) blob96f37a945647334c2ead59fbc3b0ff3039ca485d: checks nonnull parameters, invokes destination virtual+60 with source wrapper, on zero result sets state pointer at destination+58, initializes state, obtains object from source wrapper vslot+10 and invokes returned object's vslot+18; DWORD result stored destination+114. Additional state/tick setup. The vslot+18 value is not yet identified and must not be called island ID or identity equality.
Three wrapper constructor exports fix vptr installations: 002cbdf0.c bloba28596d0b7d587ef9df171e1477ed5442a552266 uses GOT Ghidra4BCE3A8+10, constructs leaf+8 via00309F4C; 002446f8.c blob9dc669c206eb949f23cc15bd2cc0aceddc30e282 uses GOT4BCD540+10, constructs leaf+50 via0024CF50; 0022d674.c blob7714f13f9aece28cc91235036281176e46d8f293 installs Ghidra4840970 directly, constructs leaf+8 via00240814. Actual relocated wrapper methods and destination+60 object provenance remain pending.

## New extraction
[Script](../Scripts/acnh303_join_payload_handoff.py) commit78a9ea22e992910f045ef260b2d7437ac2f79c9c; [CI](../.github/workflows/acnh303-join-payload-handoff.yml) commitf6284af4d23796dab6a8f406ba183a44712585af. Exact remote readbacks. Pins three native ranges60B, six C blobs, three direct-edge controls; resolves three wrapper address points and extracts 24 bounded slots, nine helper/constructor windows and direct edge inventory. New CI not yet verified. Next inspect wrapper+10 and leaf+18, recover destination+60 implementation and actual data direction. No proof of identity equality, immutable generation, actual runtime arrival, no live values or production changes. runtime_verified=false; production_eligible=false.
