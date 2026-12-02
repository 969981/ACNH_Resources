# ACNH 3.0.3 — SearchRecordIdentityCore V6.7

## Independent V6.3 acceptance
[46800126023](https://github.com/969981/ACNH_Resources/actions/runs/46800126023) completed success, head46031a88ca90e9ec094dcc83c834f3028365ecc4, job143184118952, updated2026-12-02T03:43:48Z. Downloaded [artifact15566829710](https://github.com/969981/ACNH_Resources/actions/runs/46800126023/artifacts/15566829710), 152484 bytes, ZIP testzip returned None, SHA256 d6531cfabc70bfcafbb95684445f486c9c0e3548ab51844bfe54382f58f0ce3a equals GitHub digest. JSON: two range hashes2128B, seven opcode anchors, three source blobs,19 verified slots,318 address-formation candidates (313 distinct use/target pairs;185 GOT,133 direct-root candidates),191 have nearby offsets, five native windows. These counts include unrelated field offsets, GOT load instructions themselves, repeated address formation and possible overwritten-register pairings. Not 191 proven request consumers. V6.4 run46801217615 remained queued on initial inspection; no new complete JoinSession body asserted. Window labels connect/wait_entry/entry/join_game in V6.3 artifact predate the V6.4 correction; use numeric RVAs and corrected state registry.

## ARRIVAL-330E root and alternate publisher
Actual relocation GOT4AB21D0->5258908. Main1B89068 ADRP X8,#4AB2000;1B8906C LDR X8,[X8,#1D0];1B89070 LDR X1,[X19,#8];1B89074 LDR X0,[X8];1B89078 BL1B9CC70. Independently [01c87f18.c](../derived/3.0.3/ghidra12.2/c/7f/01c87f18.c) blobc90ef438d9a6b7bfe20be0ec9eb0c5fc02969db7 lines859–873 invokes FUN_01c9cc70(*(undefined8 *)PTR_DAT_04bb21d0,...). This binds request-owner global slot to SearchManager initializer, not a separate immutable target object. V6.3 alternate publisher native1CC5040..5114 loads same GOT and X22 owner, checks signed receiver index against count, copies conditional two auxiliary QWORDs and zeroed fields, writes index/count at1CC50FC. This independently supports prior C evidence. No semantic claim for auxiliary QWORDs. Negative candidate1500C68 is actually ADRP followed by GOT offset200, then nested object+70/+1D0; not root4AB21D0. Candidate1B99D68 loads SearchManager but later +1D8 is a different GOT load, not request index. Offset matching alone does not prove ownership.

## ARRIVAL-330G reset lifecycle
Historical verified artifact15457452675 (SHA256 ba55f8c64905f10e63d69262505a7abfd7bf9f72e2835b48ea70315cb32a686b) and new artifact independently replayed:
| Manager state | Slot1 | Request flag clear | Result count clear | Valid flag loop store |
|---|---|---|---|---|
|0 cIdle|1B9E150|1B9E17C|not newly asserted|not newly asserted|
|8 cFindSession|1B9EE10|1B9EE68|1B9EE74|1B9EE94|
|13 cFindFriendsSession|1B9FA60|1B9FBDC|1B9FBE0|1B9FC04|

Native receiver X20 captured from X0 at1B9EE24/1B9FA84. For state8, Manager+78==6 branches through1B9EE58..5C, sets+FF0=1 and skips the displayed reset block; !=6 path1B9EE60 sets+FF0=3 and clears request byte+1D0, collection+20 and record flags+103C with stride1040. For state13, after friend-record iteration and lower request3AFA7B0 with W1=7, clears the same fields. New artifact covers beginning of loop but not every tail instruction. Do not equate request byte zero with cancellation or successful consumption. This is static invalidation evidence, not proof of interleaving with a pending join, actual generation counter or native race reachability. cIdle earlier observation independently replayed. Correct state ownership checked from original registry record indexes0/8/13.

## Local regression
[Script](../Scripts/acnh303_join_request_reset_replay.py) commit877c1ec6bb17e424dacf5f62b31997b0383e1ef3, exact remote readback, Git blob c4c22053513c878e11d76c642f39c0a20446bcc9 matches local. Local execution verifies both artifact digests, ZIP integrity,19 exact instruction text anchors with byte-conflict check, three state records, root alias. Script SHA256 15fae02e3528bdc0bf92f6c4f4f99cfebdc00096595ab48caf4c69bc4b71d716; output SHA256 2e21277e7d671afef02e0b3ed07ddff4a66ee13afe6373dacba1d5798c40eeb7.
```sh
python Scripts/acnh303_join_request_reset_replay.py github-actions-artifact-15566829710.zip github-actions-artifact-15457452675.zip --out arrival_join_request_reset_replay.json
```
No additional workflow created. Next verify V6.4, actual SearchManager state10 consumer and connect descriptors. Root and reset paths do not establish independent target snapshot or active-field equality. No live testing, live identity values or production CHS changes. runtime_verified=false; production_eligible=false.
