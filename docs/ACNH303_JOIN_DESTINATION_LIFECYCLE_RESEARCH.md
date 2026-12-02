# ACNH 3.0.3 — SearchRecordIdentityCore V6.9

## V6.8 independent acceptance
Run [46807959728](https://github.com/969981/ACNH_Resources/actions/runs/46807959728) success, head b1744c2d0cd308b531611723f22a44978972f37d, job143210632024. Actual downloaded artifact15569312802, 12626 bytes, ZIP testzip None, SHA256 f1309b8a996efbfb36904d86ad37c29649cfe4b06c104dd4038ef26baa4406db matches GitHub. Actual JSON: seven body hashes2040B, ten source blobs, four flow descriptors, 31 direct edges, eight bounded windows. Parallel run46802407246 success; older46802294810 failed, not counted as pass. Main RVA = Ghidra VA - 0x100000.

## ARRIVAL-393B composite layout
Actual native copy dispatch [3772304,377240C) 264B SHA256 5e3b995a4629c8067b44cdc89235497b572315b7bcfa1675b625832047f93bef. Receiver X19 saved at3772320, source X20 saved at3772318; discriminator read3772334. Discriminator0 forms X19+5130 at3772368, BL144758 at377236C; wrapper adds50 and tails14D44C. Discriminator1 forms X19+20D8 at3772354, BL1CC03C at3772358; wrapper adds8 and tails20A074. Discriminator2 forms X19+6438 at377237C, BL12D6DC at3772380; wrapper adds8 and tails140D34. Three 8B wrapper hashes pinned in new script. Effective destination base and payload layout from actual wrappers and V6.8 pinned leaf C exports:
| Discriminator | Wrapper offset | Leaf base | Payload offset | Capacity | Length DWORD offset |
|---|---|---|---|---|---|
|0|5130|5180|5BEC|170|5D5C|
|1|20D8|20E0|2110|200|2310|
|2|6438|6440|649C|180|661C|
All numeric offsets/capacities in this table hexadecimal. Layout is static, no actual identity read. Do not equate discriminator to Backend+10 mode without constructor caller evidence. 03870b80.c blob700e4491c0deb65221ba6eb1c4174dbe4d111745 sets first DWORD to input discriminator and constructs all three embedded subobjects, then invokes common reset.

## ARRIVAL-393D reset lifecycle
[03870d80.c](../derived/3.0.3/ghidra12.2/c/0d/03870d80.c) blob5f5fc25b854aba4efc6ba0c5a564ebeb6e2fb222 invokes 002cbfb0 at +20D8, 00244730 at +5130 and 0022d6ec at +6438, among other resets. Independently reviewed each wrapper and leaf:
- 002cbfb0.c blob97fc9c4e61199ebee0758b8566aa0bcc32cc2f27 -> 0030a004.c blob908de9db2e68c3b285ea1ee07a78a51d0fc50da7 at wrapper+8: memset leaf+30 length200, zero DWORD+230.
- 00244730.c blobf870f9b61ee9f898a8396411b335e35fc6235f12 -> 0024d5f4.c blobd8c14dd409eb67e0c343d66d04ff329de5a801b0 at wrapper+50: memset leaf+A6C length170, zero DWORD+BDC.
- 0022d6ec.c blob816db4f4b69bdc55d7228973b664fc463395bae1 -> 00240b90.c blob97471f8e57103907331d536f70c3040dcf8ba58e at wrapper+8: memset leaf+5C length180, zero DWORD+1DC.
Thus actual payload contents and length fields are reset; no immutable record guarantee. New native reset body extraction pending.
[03c09d18.c](../derived/3.0.3/ghidra12.2/c/9d/03c09d18.c) blobf8b0c4013a0f8416b64ad7a9f6117b5b3fb836da selects the same registry access paths as Join consumer (mode0 +38/+270, mode1 +48/+30, mode2 +40/+240), then calls common reset and initializes defaults. This is an independent reuse path, not proof that it executes during a particular Join or clears the actual selected instance. C code also has an unsupported-mode path; do not invoke native functions externally. Search results for common reset include 01ca5000 and 01ca52a0 (not yet complete caller audit). No actual generation counter or arrival binding established.

## New extraction
[Script](../Scripts/acnh303_join_destination_lifecycle.py) commit bf021990a27dda4a8b274769669f397984caaab2, [CI](../.github/workflows/acnh303-join-destination-lifecycle.yml) commit d5f5a2319717af49fa95062722205d2dc6dcd579. Exact readbacks. Pins four verified bodies (288 bytes), nine source blobs, five bounded caller positive controls, emits nine native windows and reset direct/relative references. New CI not yet confirmed. Next trace registry reset callers and actual selected copy consumers; distinguish lifecycle guards from identity comparison. No production changes, live tests or real identity data. runtime_verified=false; production_eligible=false.
