# ACNH 3.0.3 — SearchRecordIdentityCore V6.6

## CI blocker
V6.3 [46800126023](https://github.com/969981/ACNH_Resources/actions/runs/46800126023) and V6.4 [46801217615](https://github.com/969981/ACNH_Resources/actions/runs/46801217615) both queued at inspection. No additional CI workflow created. Downloaded independent parallel [artifact15563559735](https://github.com/969981/ACNH_Resources/actions/runs/46797732656/artifacts/15563559735), ZIP testzip passed, SHA256 c20d3a3694465118781adefb55c5ad901c5291bc54831b213946e4a4e4ef9602 matches prior parallel research record. 101 archive entries. Its JoinSession and Connect instruction coverage is identical to earlier artifact15457452675 for the three target windows.

## ARRIVAL-330E cross-artifact bounded request-owner audit
Locally executed new standard-library [script](../Scripts/acnh303_join_archive_audit.py), commit c9ab1072ebbaf143c591bc0839cc8fed61d27c6a. Exact remote readback, local Git blob hash4160c584ca210dfb9f50887095cc94bc886a3578 matches remote. Local script SHA256 456e6fa390b703697f319eadb0a1c4d77953026937d0ad283d1dd43bef2d2db1.
25 archived ZIP files all passed testzip; parsed JSON instruction records give 428933 unique RVA addresses, zero conflicting bytes. Digest inventory recorded in output; only individual prior independently verified digests are claimed against GitHub, not all archive digests freshly verified remotely.
Bounded scan of ADRP4AB2000 + LDR offset1D0 within 8 subsequent instruction words yields 33 candidates. Requires contiguous instructions, stops on branch/call/gap, follows GOT global-slot dereference and simple register copies, invalidates tracked operands on unknown instruction. No cross-CFG analysis or exhaustive operand semantics. Stops: 17 control-flow, 10 provenance lost, 6 gaps. Only one candidate has direct owner-base accesses at the selected request offsets: publication1C4CC08, GOT load1C4CC10, owner X28. Seven observed accesses:
- 1C4CC30 load owner+228
- 1C4CC34 pair store +1E8
- 1C4CC3C pair store +1D8
- 1C4CC40 pair store +1F8
- 1C4CC48 store +208
- 1C4CC50 store +210
- 1C4CC54 store +218

Same GOT-load evidence is present in four separately downloaded archives (15455387534,15457452675,15563559735,15564771781); repeated extraction of the same binary is corroboration of consistent extraction, not four independent behavioral observations. This bounded scan stops before later publication flag and text capacity accesses already recovered in V6.3; do not confuse limited audit with full function analysis. Other nearby-offset references may address other objects or GOT slots. No new consumer proven; absence within archived instruction windows is not absence in original ELF.

## Coverage unchanged
| Range | Available / expected words |
|---|---|
|1B9F1C0..1B9F4CC|1/195|
|1B9F4CC..1B9F6A0|13/117|
|1C4493C..1C44ABC|63/96|
The pending original ELF extraction remains the actual blocker. Do not infer selected record identity, generation binding or active field identity from missing bodies. No new native semantics asserted.

## Reproduction
Run against the 25 archived files enumerated by local output archive manifest:
```sh
python Scripts/acnh303_join_archive_audit.py github-actions-artifact-*.zip --out arrival_join_archive_audit.json
```
Local output SHA256 8b727f7b9ce3e83c055e898781e859015f389b3fe70cb4fe1c44b7c3e11343d0. Reproduction with a different archive inventory will yield different coverage. No production changes, live testing or real identity collection. runtime_verified=false; production_eligible=false. Next review pending two artifacts; do not repeat archive scans unless additional evidence becomes available.
