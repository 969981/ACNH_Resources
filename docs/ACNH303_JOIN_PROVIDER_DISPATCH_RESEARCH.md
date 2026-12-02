# ACNH 3.0.3 — SearchRecordIdentityCore V8.1

## Independent V8.0 acceptance
[46840624797](https://github.com/969981/ACNH_Resources/actions/runs/46840624797) completed success, head02651c750b3dcfcfdabb68d4a99c7a2081cef135, job143320007258. Downloaded artifact15585195208, 11550 bytes, local ZIP testzip None, SHA256 a6472fce6c82211bdcb6d5ad0cdb5478527517ccaf4883b525273dedb311bf42 matches published digest. JSON eight C hashes, two native ranges272B, nine configuration slots, 61 direct edges,13 relative refs, eight helper windows. Main RVA=Ghidra VA-0x100000.

## ARRIVAL-395P3 concrete provider factories
Actual native complete factory ranges through RET:
| Mode | Configuration+238 slot | factory | bytes | allocation(hex) | ctor call |
|---|---|---|---|---|---|
|0|4749058|1CF630|48|588|1CF650 ->1D3720|
|1|4742338|144BE8|72|7220|144C1C ->14566C|
|2|4740BF8|12E00C|48|2010|12E02C ->12FD68|
All call allocator185D10 and null-check its result. Mode1 additionally loads global4B603B8 and passes value in X1 to ctor. Native config+1A8 returns1 for mode0 at1CEDA4, mode2 at12D790. Mode1 1448D0 tails1541CC; independent 002541cc.c blob1b8c054cbe0b71d4f1619a15dea99f3885624c7a returns0. Thus conditional second provider path is enabled for modes0/2 but skipped for mode1, barring allocation or initialization failure; not runtime allocation proof.
Three independent ctor C exports:
- 002d3720.c blobe6a58209a9c4e1e55be98c8a54b0f3b12eff1c0b installs GOT4ACE918 target+10, constructs type1-like leaf at +2E0 via209F4C, initializes additional dynamically allocated objects.
- 0024566c.c blob66f3cfab027bdf02ec13b968fd5fe5ab316619a6 installs GOT4ACD548 target+10 after base152D8C; initializes 25 blocks of stride488 with 480 bytes zeroed after VPtr; allocates BE8-byte leaf via14CF50 and stores pointer +558. This is not the Mode2 inline layout.
- 0022fd68.c blobcca583c2d838ffd318b5366c730fdf59af1302e5 installs GOT4ACD2C8 target+10. Calls140814 at provider+18,+900,+1718. First two leaves install derived address points from GOT4ACD2D0 (+10 and +A8 for secondary VPtr); third remains base constructor form in this export. Initializes provider+2000=0. Calls reset140B90 on first two leaves. Actual native final VPtr installations and provider +50/+150 targets await new CI, no target addresses guessed.

## ARRIVAL-395S3 reset and three embedded leaves
Independent 0022ff0c.c blobe74e5b22d4d25767d0e5444fc7c2e00dd5e26136: conditionally handles pending fields+16D8/+16E0/+16E8, resets leaf+18 and+900 via140B90; resets subobjects+11E8/+1450 through vslot18 and calls dependency+40 at provider+16C0; clears +16C8,+16D0,+8,+16D8,+16E0,+10,+2000. It does NOT directly reset leaf+1718. This is a stale-copy risk candidate, not proof that the third leaf survives all lower calls or a particular runtime reset. 0022fe88.c blob9c3c258209c6f1fa75400974f26263b0adb15863 tears down all three leaves using140AA0 and other subobject destructors. 002915e4.c blobf7fb5ba8598e1bfe549f8d4c2aa667f2163edb79 initializes common base; 00252d8c.c blobb46b6c930a013534edad2822a1f5432f3846caae provides mode1 intermediate base.
Accepted native edges:12FB18 and13348C ->132D28 refresh; 1305E4 and13F400 ->13094C refresh;13B5EC and13F3EC ->132D58 getter. The prior C conditional bit0 check has matching direct edge sites but full branch proof remains pending. Neither duplicate content nor update byte alone establishes identity or arrival.

## New extraction
[Script](../Scripts/acnh303_join_provider_dispatch.py) commitdc9ad5adcb119867409ddad9efe45de5878e9d5f; [CI](../.github/workflows/acnh303-join-provider-dispatch.yml) commit3a735fa156fad26888f7f6aafe4311111520a95d. Exact remote readbacks. Pins 3 factory hashes168B, eight C hashes and seven branch controls, verifies mode1 zero-return gate and three factory slots; resolves three provider GOT address points, extracts 45 selected slots (strict mode1+150, modes1/2+50 only), bounded helper windows and direct/relative references. Retains raw/nonlocal slot metadata. New CI not yet accepted. Next analyze actual provider dispatch, complete reset function and its callers, third-leaf validity and independent target/active-field generation. No live values, live tests or production changes. runtime_verified=false; production_eligible=false.
