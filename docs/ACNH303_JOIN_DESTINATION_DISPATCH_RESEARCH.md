# ACNH 3.0.3 — SearchRecordIdentityCore V7.8

## Independent V7.7 acceptance
[46832913793](https://github.com/969981/ACNH_Resources/actions/runs/46832913793) completed success, head116e84c3a947c8f2509fe6192972ef1b3c5ae48e, job143294183530. Downloaded [artifact15581540214](https://github.com/969981/ACNH_Resources/actions/runs/46832913793/artifacts/15581540214), 15387 bytes, local ZIP testzip None, computed SHA256 db0c6e031a874a50ed9d8001386d910abf57a27f91a80d1e88ffde392bf369c5 matches GitHub digest. Actual JSON contains five range hashes168B, six source blobs, three configuration tables of seven slots, ten direct edges and 21 relative references. Main RVA=Ghidra VA-0x100000.

## ARRIVAL-395H3: Configuration factories
Configuration native constructor windows independently verify vptr installation at1CED18 ->4748E20,14485C ->4742100,12D70C ->47409C0, following shared/base constructor calls. All 21 selected slots resolved:
| Mode | +1B0 | +1B8 | +1C0 | +1C8 | +1D0 | +1D8 | +240 |
|---|---|---|---|---|---|---|---|
|0|1CF2E4|1CF340|1CF39C|1CF3F8|1CF454|1CF4B0|1CF68C|
|1|144B3C|144B44|144B4C|144B54|144B5C|144B64|144C5C|
|2|12DCB4|12DD10|12DD6C|12DDC8|12DE24|12DE80|12E068|
Actual 48B mode0 factory [1CF3F8,1CF428) SHA256 5193411ad8292e7254a0b14bdceeb97f6fc4d2c5075289c1f79a359d4748bb4a: allocator helper11F454, size180(hex), allocation185D10, null guard, ctor1EF268 at1CF418, return allocated pointer. Mode2 [12DDC8,12DDF8) 48B SHA256 2cf4f7cd5c86ea4fa1038f0430891a26f69436e8831f96d441235e1321482d37 analogous size158, ctor1346B0 at12DDE8. Mode1 slot144B54 is one B instruction to154524, SHA256 6d950f5c7794e71f093415234eb0dd08a9d927367aec3cc696f89804c764a32f. Independent C export 00254524.c blobf5017fb718c1f95aa581fe8c1f0b44b81ab76789 establishes allocation148(hex), null guard, ctor15576C receiving global DAT_04c603b8. Full mode1 native factory remains to be extracted. All three slots are factories, not merely getters. This verifies configuration-to-factory static binding, not a particular runtime instance.

## ARRIVAL-395L: derived receiver constructors
[002ef268.c](../derived/3.0.3/ghidra12.2/c/f2/002ef268.c) blobe59a311eb620791830718999c8269b6997fad009 calls FUN_0029382c, initializes +138/+140/+148/+150 QWORDs, +168 DWORD, +16C byte and +170 QWORD, installs Ghidra4849D08 (RVA4749D08).
[0025576c.c](../derived/3.0.3/ghidra12.2/c/57/0025576c.c) blob34aa47e3388375a24eb082d3744166f7d3ed1d58 calls same base, sets +138=0/+140=parameter2, installs Ghidra4843CD0 (RVA4743CD0).
[002346b0.c](../derived/3.0.3/ghidra12.2/c/46/002346b0.c) blob0d2922c6d986d9436c3f72cf2363ef3490df79ad calls same base, sets +138/+140=0,+148 DWORD0, constructs error variant at+14C, installs PTR_DAT_04bcd120+10 (GOT RVA4ACD120, final address point pending actual relocation).
[0029382c.c](../derived/3.0.3/ghidra12.2/c/38/0029382c.c) blob11197635a277a68f17edc592987fa4bfb982b66b calls base initialization, clears +58, initializes +60 and +90 subobjects, clears +110/+118/+120/+130, constructs error variant at+124, installs PTR_DAT_04bcdec8+10 (GOT RVA4ACDEC8). This provides common base constructor evidence for all three derived receiver types, consistent with JoinSessionJob lifecycle exports; no assertion of actual runtime vptr until native constructor evidence. Historical local artifact search did not yield the requested derived+60 relocation slots. No target address guessed.

## New extraction
[Script](../Scripts/acnh303_join_destination_dispatch.py) commit04ad6b97d662576fc202c4d08ba1501a82b438a2 and [CI](../.github/workflows/acnh303-join-destination-dispatch.yml) commitc31e810590b47f74ebf0afeff117962e43a92e7e, exact remote readback. Pins five C blobs, three machine-code ranges100B, all 21 previous configuration slots, three factory controls and constructor-to-base edges. Extracts 16-slot bounded neighborhoods for three derived vptr candidates and common base, emphasizing +60 methods, ctor and factory windows. New CI not yet verified. Next confirm actual final vptr stores and concrete +60 semantics; determine whether source records are copied, referenced or transformed, and whether any identity has independent generation binding. No production changes, live tests or live identity data. runtime_verified=false; production_eligible=false.
