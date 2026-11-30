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
