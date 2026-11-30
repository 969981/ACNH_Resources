# ACNH 3.0.3 — Arrival PlayerControlReady V1
2026-11-30. Static partial; runtime_verified=false; production_eligible=false. Only normal play on own or consenting islands. No game calls, state writes or network message construction.

## ARRIVAL-098: character behavior registration
Read [02387054.c](../derived/3.0.3/ghidra12.2/c/70/02387054.c), blob 63a307ae923a6e06d7fac35fb225ae5fa1f23bfd. Parsed all 329 State:: registrations with explicit numeric argument to FUN_03ebaf40 and callback assignments puVar4[2/4/6]. IDs 0..0x148 consecutive, 329 unique names, 987 nonempty callback addresses (not necessarily distinct). [Complete CSV](Native-Pointer-Research-3.0.3/player_behavior_states_303.csv), commit 222266a793aa2e195d0d0625d00434ef15945b49. Ghidra VA=Main RVA+0x100000. Do not assume callback roles.
Registration receiver P(actor+70)+278; capacity child+2A0, record pointer child+2A8, stride 0x40, wrapper VA 04A80828, receiver actor at record+8. [0231910c.c](../derived/3.0.3/ghidra12.2/c/91/0231910c.c) blob c4d45d0d36702c418e42cd42c6cddfa0fdec6fa0 reads child+280 and bounds by 0x149. Historical original instructions RVA 2219134..2219140 are LDR X8,[X19,#70]; CBZ; LDR W9,[X8,#280]; CMP W9,#148. See [28-ACNH-3.0.3-Native-Pointer-Research](28-ACNH-3.0.3-Native-Pointer-Research.md). Consumer can write other fields; do not call as a getter. Local actor root and lifetime unverified.
|ID|Name|Callback VAs (slot1/2/3)|
|---|---|---|
|0|cHide|0238F0E0/0238F188/0238F290|
|2|cWaitNoController|0238F588/0238F5B4/0238F62C|
|5|cWait|0238F9D8/0238FA18/0238FAB4|
|6|cWaitAfterWarp|0238FC10/0238FC4C/0238FCE8|
|0xC|cMove|02390734/02390770/0239080C|
|0xD|cTurn|023908E8/02390928/023909C4|
|0xE|cRemoteMove|02390A94/02390AD0/02390B6C|
|0x15|cDemoWait|023917F8/02391854/023918CC|
|0x16|cDemoMove|02391998/023919CC/02391A68|
|0x19|cMenuWait|02391EF8/02391F38/02391FD4|

Candidate observation U32(P(self_actor+70)+280), not a production pointer. Null, stale, out-of-range, mixed epoch => Unknown. cWait/cMove/cTurn are candidate normal behavior states, not verified input permission; cRemoteMove is not local input. Separate movement and item interaction permissions.

## ARRIVAL-099: actor and demo registration
|Original name|Registration VA|Size|Descriptor VA|
|---|---|---|---|
|PlayerActorMgr|023599D0|278|05495B88|
|PlayerActor|02329EB0|22D0|0548FF70|
|DemoMgrActor|00A7A5A0|278|04DA4AE8|
Source [023599d0.c](../derived/3.0.3/ghidra12.2/c/99/023599d0.c), [02329eb0.c](../derived/3.0.3/ghidra12.2/c/9e/02329eb0.c), [00a7a5a0.c](../derived/3.0.3/ghidra12.2/c/a5/00a7a5a0.c). Descriptors are not dynamic roots. [00a7a280.c](../derived/3.0.3/ghidra12.2/c/a2/00a7a280.c) allocates 0x278 and installs VA 0492E7C0. Separate [00a7130c.c](../derived/3.0.3/ghidra12.2/c/13/00a7130c.c) allocates 0x7A8, initializes and publishes DAT_04DA4AB8 (RVA 04CA4AB8). [00a74b78.c](../derived/3.0.3/ghidra12.2/c/4b/00a74b78.c) reads nine entries (stride 0x28, type +610, active +614, player +5F8); null/no match returns 0x13, certain types return without player match. This is not a global demo idle predicate. [01dacb50.c](../derived/3.0.3/ghidra12.2/c/cb/01dacb50.c) and [01dab520.c](../derived/3.0.3/ghidra12.2/c/b5/01dab520.c) reset an owner via GOT VA 04BB6270; alias to 04DA4AB8 pending original relocation check. No raw identities collected.

## ARRIVAL-100: graph fork caveat
[Demo_IdrAirPortArriveVisitor](../UnPack/1/EventFlow/Demo_IdrAirPortArriveVisitor.json) fork index7 runs branch8->20 (WaitFrame30 then cArriveVisitor) in parallel with index9 NpcRailMove, joins at22. Thus next=null on branch20 is not global demo completion. [Demo_MainFieldLandingNet](../UnPack/1/EventFlow/Demo_MainFieldLandingNet.json) also contains separate forks/joins and cArriveVisitor. No terminal action alone establishes control.

## Next gates
Resolve local actor via manager, verify input consumers and their blockers, verify active scene identity, correlate actual control during normal play. Same process/connection/session/actor/scene epoch, verified target, visitor state, verified scene ready, demo idle and input permission all required. Unknown => no delivery. Test home idle, airport dialogue, loading, arrival cutscene, other visitor arriving, menu, saving, disconnect/rollback, incorrect target and pointer reuse. Include cWait with input blocked and movement allowed with item drop disallowed. No bag probe. New ELF verification and live captures pending. Production robot unchanged.

## V1.1 — ARRIVAL-101/102 actor index evidence and CI isolation (2026-11-30)
[Run 46455067276](https://github.com/969981/ACNH_Resources/actions/runs/46455067276) completed/failure, job 141975684547. Actual decoded log: py_compile and hash selftest passed, 122 flow records, 31 autosave names, three CurrentField query factory candidates; then ValueError backend selector caller count drift at line 1065. The original Mode3 callers list was overwritten by the subsequent state4 lifecycle callers list; fix [5b7368d](https://github.com/969981/ACNH_Resources/commit/5b7368db0d3f74b057dee3dc9c126745d696fa09) reads mode_report["direct_callers"] instead. The strict expected count 32 remains. [Run 46455528424](https://github.com/969981/ACNH_Resources/actions/runs/46455528424) in progress at observation; player control output not yet validated. Do not infer new success from uploaded partial artifact.

### Player index and identity context
Read actual [02467c08.c](../derived/3.0.3/ghidra12.2/c/7c/02467c08.c) blob 4c4e434c946830a63f304decd3b7cbf31bd0f63d: actor+1EE8 byte is compared with context-selected index; valid range 0..7; out-of-range normalized FF. DAT_04CD19D8 (RVA 04BD19D8) is a dynamic context pointer; its +15C u32 condition selects +158 byte instead of default DAT_0548E140 (RVA 0538E140) / GOT 04BB32E0. Do not treat this as an unconditional local identity rule. [023ddd7c.c](../derived/3.0.3/ghidra12.2/c/dd/023ddd7c.c) blob 24c6f11c3185afc35d500bd8b722f050fc97fe32 independently reads actor+1EE8 and context via GOT 04BB39B0, and actor+70 -> child+280. [02418a58.c](../derived/3.0.3/ghidra12.2/c/8a/02418a58.c) blob b0961cbc4a11895c0da7e1fcbfff4539858df7bf reads same index/state and position components from separate child actor+68 -> +278/+280. Never confuse the latter float coordinate +280 with state u32 in child+70. GOT aliases require original relocation check. No raw identity values collected.

[0231e70c.c](../derived/3.0.3/ghidra12.2/c/e7/0231e70c.c) blob 4f50d5ff8ac379843296e54a75ed64343aa7c272 returns null for actor+178==1; otherwise checks actor index, calls 02582D8C, tests presence bytes in a 0x13F0-stride record table, conditionally returns record+4F8. This is not an actor instance resolver. [02582d8c.c](../derived/3.0.3/ghidra12.2/c/2d/02582d8c.c) blob 2dc1983aa872f570e9c21f189179fc0cd54ffe96 explicitly writes index cache at DAT_055021A0; do not call it as a read-only getter. [025830c0.c](../derived/3.0.3/ghidra12.2/c/30/025830c0.c) blob 73891b82cf3c1867d5ed7a51a8455d208b4b2888 resolves player/save records, not actor objects. [023e7ed4.c](../derived/3.0.3/ghidra12.2/c/7e/023e7ed4.c) blob ef0d31780a56575c99bb5e471217768a804cdfef uses actor+178==0 and actor+1EE8 to select per-player state and position. No official type for +178 yet.

### Acceptance
A local actor candidate must be discovered by verified actor manager or equivalent typed registry, then matched using current context/role and lifecycle (not first nonnull, not index zero, not saved player record). Treat actor+70 and +68 as different children. Invalid index/duplicate match/unknown role => Unknown. cWait/cMove/cTurn remain candidates only. Actual control consumer and active field identity still missing. Production logic and runtime_verified=false unchanged.
