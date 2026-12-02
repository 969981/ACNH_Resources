# ACNH 3.0.3 — SearchRecordIdentityCore V6.5

## Evidence and CI blocker
Runs [46800126023](https://github.com/969981/ACNH_Resources/actions/runs/46800126023) (V6.3) and [46801217615](https://github.com/969981/ACNH_Resources/actions/runs/46801217615) (V6.4) remained queued on inspection. No new ELF artifact or completed consumer body claimed. No additional workflow created this round. Replayed actual archived [artifact15457452675](https://github.com/969981/ACNH_Resources/actions/runs/46586793164/artifacts/15457452675), SHA256 ba55f8c64905f10e63d69262505a7abfd7bf9f72e2835b48ea70315cb32a686b; ZIP testzip passed. The replay checks for conflicting instruction bytes/disassembly at selected RVAs and refuses a changed artifact digest.

## ARRIVAL-389 evidence coverage
The archived search manager state registry independently confirms state10 cJoinSession, registration1B9D210, callbacks1B9F1C0/1B9F4CC/null. No callback ownership inferred merely from nearby name registration. Historical instruction windows give:
| Bounded RVA range | Available / expected instruction words |
|---|---|
|1B9F1C0..1B9F4CC|1/195|
|1B9F4CC..1B9F6A0|13/117|
|1C4493C..1C44ABC|63/96|
These are range coverage counts, not CFG completion percentages. Missing addresses emitted explicitly. Pending V6.4 extraction is required before semantics of the actual join consumer can be assigned.

## ARRIVAL-330F native evidence versus proposed model
Eleven observed instruction anchors checked in archive: ordinary and alternate readers access count+20, use stride1040, test record validity; reset clears count and flags; publication stores source index+1038, publishes valid flag, increments count. The ordinary/alternate readers also test signed index<count and unsigned index<capacity with nonnull data pointer (see full reader windows). This is evidence for indexed access and mutable collection publication, not for a generation counter or runtime race. In particular a valid index does not itself specify immutable identity.
The offline synthetic model deliberately abstracts to an index/valid-bit gate (not full native decoder), opaque labels A/B, external generation and ordinary-format eligibility. It assumes replacement can occur between selection and consumption and does not establish native reachability or scheduling. Ten cases pass: stable, reused index with different record, same identity with new generation, reset invalidation, negative index, capacity exceeded, friend-only, unknown generation, unknown identity, alternate format. Only stable case is comparison-eligible in this deliberately conservative model; no case is designated actual arrival success. Unknown generation must not be fabricated from native task ID or selector. Neither the identity label nor generation is an actual game value.

## Offline execution and submission
[Replay script](../Scripts/acnh303_join_generation_replay.py) commit25881c044729a73620b2e2537a7c22621d573022, exact remote readback. Local execution against archived artifact passed 11 anchors, one state-record check, ten synthetic cases. Local script SHA256 5b29ff266cdf394d5eaed1df7a36f0f4728b8913af0399220842fa2ca1f65a65; generated arrival_join_generation_replay.json SHA256 8359e765058e08f0ffe9dd099b93502b33114e198a85358b352fed8e8ec9bf61. Reproduce with Python 3 standard library:
```sh
python Scripts/acnh303_join_generation_replay.py github-actions-artifact-15457452675.zip --out arrival_join_generation_replay.json
```
No new CI initiated. Next inspect pending V6.3/6.4 actual artifacts for root consumer, full JoinSession callback windows and Connect descriptors; resolve whether selection is independently retained. No production changes, live tests, actual identity values, or verified native generation. runtime_verified=false; production_eligible=false.
