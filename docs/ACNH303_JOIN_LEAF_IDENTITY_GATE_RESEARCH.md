# ACNH 3.0.3 — SearchRecordIdentityCore V7.5

## Independent V7.4 acceptance
[46824548652](https://github.com/969981/ACNH_Resources/actions/runs/46824548652) completed success, head f6284af4d23796dab6a8f406ba183a44712585af, job143266269387. Downloaded [artifact15576742525](https://github.com/969981/ACNH_Resources/actions/runs/46824548652/artifacts/15576742525), 22848 bytes, ZIP testzip returned None, computed SHA256 c14e63b493236db73676e53fb57b4f95cfe4409726bf4c634f3266c3bf967495 matches published digest. Actual JSON: three range hashes60B, six source blobs, three wrapper tables with eight slots each,37 direct edges and nine helper windows. Table neighborhoods are not full table boundaries. Main RVA=Ghidra VA-0x100000.

## ARRIVAL-395B/C: wrapper-to-leaf binding
Actual wrapper +10 slots:
| Discriminator | Wrapper vptr | +10 method | Returned subobject |
|---|---|---|---|
|0|4742098|144760|wrapper+50|
|1|4748A40|1CC044|wrapper+8|
|2|4740970|12D6E4|wrapper+8|
Each complete 8B method is ADD X0,X0,#offset; RET. Actual leaf constructor machine-code windows:209F4C uses GOT4ACEAE8 at209F60, ADD10 at209F7C, installs at209F94;14CF50 uses GOT4ACD5C8 at14CF6C, ADD10 at14CF80, STR at14CF84;140814 uses GOT4ACD4A0 at14083C, ADD10 at14084C, STP at140858. Cross-check earlier local artifact15479834324 (computed SHA256 95d3ce6f1c64a085cf411608d6feaeef0fa99e721b54d56c4f218a1ada1d6335, ZIP clean) table-neighbor actual relocations, and freshly fetched C exports:
| Backend mode | Discriminator | Leaf vptr | +18 slot | Target | U32 field |
|---|---|---|---|---|---|
|0|1|474A460|474A478|20A228|+0C|
|1|0|4742DF0|4742E08|14D6A4|+A64|
|2|2|4741C90|4741CA8|141220|+14|
[0030a228.c](../derived/3.0.3/ghidra12.2/c/a2/0030a228.c) blob0e1594c23e160e79fc163263cd6bafae0aa0cd49; [0024d6a4.c](../derived/3.0.3/ghidra12.2/c/d6/0024d6a4.c) blob44c44e240a3fee2d70efe509a41397b131a02895; [00241220.c](../derived/3.0.3/ghidra12.2/c/12/00241220.c) blob250e76c369b1813c87ea5d6e1bd9014ba565860a. Each simply returns its U32 field. Same three getters previously identified in source-container history deduplication. They are mode-specific record keys, not established as island identity. New CI checks exact getter encodings and all three GOT->vptr bindings rather than inferring from matching offsets.

## ARRIVAL-395D/E: native ABI and unresolved receiver
Actual full handoff [377A470,377A590) 288B: MOV X21,X0 at377A48C captures wrapper, MOV X19,X8 saves result storage. 377A4AC..C4 loads global slot via GOT4ACB8B8, X20=P(slot), X0=X20, X1=X21, X8=SP, BL19A934. Full submit gate [19A934,19AA20)236B saves X8, X21=X1 wrapper, X20=X0 interface, X22=interface+110. At19A9DC..EC loads X0=P(interface+30), X8=result storage, X1=X22, X2=X21, BL1938CC. On result zero invokes1211BC(receiver,0) and sets interface+140=4.
Full lower dispatch [1938CC,1939FC)304B: X21=X2 wrapper and X22=X1 state pointer, X20=X0 receiver. 1938FC..904 invokes actual receiver virtual+60 with X1=wrapper, X8=SP+10. On zero result, 193944 saves state pointer at receiver+58. 193958..960 calls wrapper+10; 193964..96C calls returned leaf+18; 193974 STR W0,[X20,#114]. Then resets state fields, dispatches receiver+10 with W1=1, sets +130. This proves native forwarding and exact field source, not business name of +114 or identity equality. Root GOT4ACB8B8 actual relocation and interface+30 producer remain to be resolved, so no concrete virtual+60 target claimed. Lower interface is separate from prior SearchManager and composite owner. Static evidence cannot prove the actual dynamic receiver, complete request lifetime, immutable generation or arrival.

## New extraction
[Script](../Scripts/acnh303_join_leaf_identity_gate.py) commit79c3f09227cf6c35c47e5359ae00950c54e0331d; [workflow](../.github/workflows/acnh303-join-leaf-identity-gate.yml) commitfc835e7180a1f7ae50480e1d3bd33c034a94ff32. Exact remote readbacks. Pins nine native ranges1064B (three wrapper bodies, three complete lower helper ranges, three leaf constructor prefixes), three C source blobs, three wrapper slots/three leaf GOTs/three leaf slots, three expected getter encodings. Resolves lower root and inventories bounded address formations with a positive handoff control. Candidate reference windows do not prove receiver provenance or liveness. New CI not yet checked. Next bind global lower interface publication and its +30 receiver constructor/VPtr, resolve concrete virtual+60, inspect actual payload direction and +114 consumers. No production changes or live testing; no actual identity values. runtime_verified=false; production_eligible=false.
