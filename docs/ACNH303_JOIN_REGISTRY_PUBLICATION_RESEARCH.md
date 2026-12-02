# ACNH 3.0.3 — SearchRecordIdentityCore V7.1

## V7.0 independent acceptance
Run [46813592061](https://github.com/969981/ACNH_Resources/actions/runs/46813592061) success, head 1d981c46918a2e3d688594e6aef157890c0279ba, job143229601369. Downloaded [artifact15572581434](https://github.com/969981/ACNH_Resources/actions/runs/46813592061/artifacts/15572581434), 444829 bytes; local ZIP testzip returned None, computed SHA256 6e02e802aaba22a10b8f4dafbc48bfdc0fccf7aec9941dd465676733a8e23ca2 matches published digest. Actual JSON: seven range hashes544B, six C blobs, 18 direct edges, 641 address-formation candidates, 17464 generic STR X field-offset candidates, four 16-slot neighborhoods, one relative root reference and nine windows. Generic candidates are not confirmed object references. Main RVA=Ghidra VA-0x100000.

## ARRIVAL-394B registry publication
The actual edge windows give three distinct allocation/constructor/store paths:
| Owner factory candidate | Allocation | Constructor call | Publication |
|---|---|---|---|
|377E994|1D80|377EA0C ->37727A0|377EA10 STR X21,[X19,#38]|
|377EA24|428|377EA9C ->3778390|377EAA0 STR X21,[X19,#40]|
|377EAB4|410|377EB2C ->37812E0|377EB30 STR X21,[X19,#48]|
Factory arguments use input+268/+270/+274 respectively. In all three windows X21 holds allocation return value before constructor call; the final store is to receiver X19. Second and third windows explicitly show X19=X0 before allocation. First factory's full entry prefix remains to be extracted. Registry ctor native377E214..220 installs4A60680 in receiver+0, 377E228 forms59E6000 page,377E25C STR X0,[X8,#A60] publishes root59E6A60. Actual ctor clears +38/+40/+48 through paired zero stores.
Owner ctor native VPtr installs:37727E8/EC forms4A60168,3772814 STR X9,[X19];37783CC/D0 forms4A603B0,37783E4 STR X8,[X19];3781318/1C forms4A60968,3781320 STR X8,[X19]. All four address points have 16 actual executable relocation targets in artifact. Registry+78 resolves377E994 (first factory candidate). Thus one direct virtual table connection exists; +80/+88 are outside the accepted neighborhood and not yet asserted. No independent C export for 0387e994/0387ea24/0387eab4 available (404). Native next extraction must check first entry prefix and extend Registry slots. Candidate mapping mode0 -> type1, mode1 -> type0, mode2 -> type2 is now supported by publication offsets and owner constructors, but final all-three registry receiver binding remains pending.

## ARRIVAL-393E state reset call sites
Corrected SearchManager registry from V6.4 assigns state8 cFindSession slot1 1B9EE10; state9 cCreateSession slot1 1B9F084; state11 cRandomSession slot1 1B9F6A0; state13 cFindFriendsSession slot1 1B9FA60.
- cFindSession: 1B9EE20 MOV W1,1; 1B9EE2C BL1BA5000. This precedes Backend command6 at1B9EE48 and manager+78 ==6 test at1B9EE4C..54. Even the branch that skips result-container reset has already invoked composite reset configuration. Not evidence that a prior selected record is preserved.
- cCreateSession: 1B9F094 BL1BA52A0 (unconditional reset path), then Backend command4 at1B9F0AC.
- cRandomSession: 1B9F6B8 BL1BA52A0 followed by W1=0 at1B9F6C0 and BL1BA5000 at1B9F6C4 (skip that helper's conditional reset block). Later mode-specific composite selection is visible but full consumer not recovered.
- cFindFriendsSession: 1B9FAFC MOV X0,X20,1B9FB00 MOV W1,1,1B9FB04 BL1BA5000, before friend-record enumeration.
These are static call sites in named state callbacks; no proof of actual overlap between Join and new search, generation ID or cancellation. Prior V6.7 conclusion about special mode6 result-container reset applies only to that later reset block, not the earlier composite reset. Do not equate a live search record with a surviving destination copy.

## New extraction
[Script](../Scripts/acnh303_join_registry_publication.py) commit c73be812331dfe43a7ab8fd139bd2bb1363da6ef; [workflow](../.github/workflows/acnh303-join-registry-publication.yml) commit61b126530d68eb1b37ad3b34a600b09b6a86671e. Exact remote readbacks. Eleven machine-code ranges392B from verified artifact, 64 pinned relocated slots, 128 bounded neighborhood slots (not established full table boundaries), three factory windows, direct/relative references and bounded method windows. New CI not yet verified. Next close remaining registry dispatch and inspect actual read-side methods for identity payload consumption and lifetime. No production changes or live testing, no actual identity values. runtime_verified=false; production_eligible=false.
