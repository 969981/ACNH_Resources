# ACNH 3.0.3 — AppStreamingBroadcast V3.7

Related: [[ACNH303_ARRIVAL_PLAYER_CONTROL_RESEARCH]] ([V3.6](ACNH303_ARRIVAL_PLAYER_CONTROL_RESEARCH.md)).
Evidence baseline c6e46f85c7df87b77c0106ecb07e3d3c47c42ccd. [CI 46581664488](https://github.com/969981/ACNH_Resources/actions/runs/46581664488) job 142417469513 success. Artifact 15455387534 downloaded, 4947345 bytes, SHA256 independently matched 5d88c2ecca68b5da8927c0a85e4d0e3ba660fcf9935590a9bbe2703754b90621. Read arrival_map_reset_provenance.json: 532 send and 609 receive instructions. Names are inferred semantic labels, not recovered native symbols.

## ARRIVAL-312 / 313 — dispatch direction
- Send-side RVA 1B833F0: 1B83650/654 compares manager+0 with record+0B, requires record+8==1, chooses callback by manager+C4 (<23 else slot0), calls vslot48 with w1=0 at 1B8368C or w1=1 at 1B8372C, clears manager+C0. 1B83A5C calls lower send helper RVA1B7440 (VA002B7440) with manager+C8 source, record+4 length and manager+C4 ID; zero result enables vslot40 at 1B83A78.
- Receive-side RVA 1B83C40: 1B83E44..1B83E60 and 1B83EE0..1B83EFC compare manager tag with record+0B and require record+8==2; vslot30 receives failure 0 at 1B83E88 or success 1 at 1B83F24 with record+0A ID. Clears record+8 and manager+0 then manager+1 at 1B83F4C. Success notification is not by itself proof of map load or current-session ownership.

## Receive request path
1B84228..1B844D0 scans eight peers, excludes local peer, calls peer mapping validity RVA1B94E4C and further virtual checks. Requires remote record+8==1, rejects equality of record+0B with manager+1A0[peer] at 1B84384/388, requires local bit in remote mask at 1B84394/398. Selects callback by record+0A (<23 else index0), tests vslot10 bit0, calls vslot20 with record+4 length, peer index pointer, ID. Return 0 proceeds to vslot28 buffer getter and helper RVA1B6E98 at 1B84434; return 1 instead sets local record+8=3 and calls vslot38 (alternate semantics unresolved), other nonzero results skip. Accepted branch records peer at local+9, local state2 at +8, ID+0A, tag+0B, length+4; stores tag in manager+1A0[peer] at 1B84464, manager+0 at 1B84470, ID+2 and busy+1 at 1B84478/480. Failed peer mapping path 1B844D4..1B84514 calls vslot30 with failure.

## ARRIVAL-316 — wrapping tag
1B83B5C..1B83B70 increments wire byte+0B, truncates to eight bits, replaces zero with 1. Per-peer last-tag slots can be zeroed at 1B84218. Neither tag nor peer index is a global connection epoch or VillageIdentity. Manager +0 active tag, +1 receive busy, +2 receive ID, +8 callback table (23 slots), +C0 send state, +C4 send ID, +C8 source, +D0 length, +D4 peer mask, +1A0 eight last tags, +1A8 progress/result-related (full semantics pending).

## ARRIVAL-314 / 315 — lower transport
- [002b6e98.c](../derived/3.0.3/ghidra12.2/c/6e/002b6e98.c) blob 3eef3541e6b1fa3a57abb8f7e00182b3430144ad validates destination, length, ID != FF; initializes +88 destination,+90 length,+78 state4,+B9 ID,+C8 peer; clears +BC/+D0/+D2 and other fields.
- [002b7440.c](../derived/3.0.3/ghidra12.2/c/74/002b7440.c) blob 11e4096390b5af3091020545a556b7b62bbcc215 validates source, length, upper bound +B4, valid ID and registration; sets +80 source,+90 length,+78 state1,+B8 ID; clears +BC/+D0/+D2.
- [002b73bc.c](../derived/3.0.3/ghidra12.2/c/73/002b73bc.c) blob c4979c10816205df6f3b111341c67fdf4522ffbb checks mapped peer's +94 ID.
- [01c84c50.c](../derived/3.0.3/ghidra12.2/c/4c/01c84c50.c) blob c9c2a44faa1e4c79d13683a03c5a02e45d24f85a iterates eight participant bits, validates peer mapping and lower transport ID; on one path requires peer record state3 and matching peer ID before toggling bit. Not proof of payload CRC or byte coverage.

## Gates
312/313 static dispatch recovered; 314/315 lower transport chunk accounting and success producer open; 316 partial; 317 target VillageIdentity unresolved; 318 research-only detector. Runtime verification false, production eligibility false. No CHS changes. Do not treat eight-bit tag, callback success or nonzero map as sufficient arrival. Require fresh session, verified target island, complete data, map load and player control as separate gates.

## Reproducible artifact replay
[Scripts/acnh303_verify_streaming_dispatch.py](../Scripts/acnh303_verify_streaming_dispatch.py) replays 45 exact instruction anchors and validates contiguous 532+609 instruction windows. Local run against the above SHA256-pinned ZIP passed 45/45, 1141 instructions. This is replay of archived native evidence, not a new ELF extraction or runtime test. New scanner integration and CI remain open.

```sh
python Scripts/acnh303_verify_streaming_dispatch.py github-actions-artifact-15455387534.zip --expected-sha256 5d88c2ecca68b5da8927c0a85e4d0e3ba660fcf9935590a9bbe2703754b90621 --out arrival_streaming_dispatch_replay.json
```
