# ACNH 3.0.3 — SearchRecordIdentityCore V7.7

## Independent V7.6 acceptance
[46828611940](https://github.com/969981/ACNH_Resources/actions/runs/46828611940) completed success, head89a0b478769c8efd3c57cda69bf40237a5d85ad2, job143279805709. Downloaded [artifact15577669270](https://github.com/969981/ACNH_Resources/actions/runs/46828611940/artifacts/15577669270), 23617 bytes; local ZIP testzip None, SHA256 997f8af06ba9ab1734db14da9d3aac47b8e6836462fde6fe42381b18f2c1b50b matches GitHub digest. Actual JSON contains eight source hashes, six anchors, 30 direct edges, three relative references and ten windows. Parallel 46828522818 success. Main RVA=Ghidra VA-0x100000.

## ARRIVAL-395G native receiver publication
Actual range [198F54,198F74) 32B: LDR X9,[X8,#30]; CBNZ X9,198E58; LDR X0,[X20]; LDR X8,[X0]; LDR X8,[X8,#1C8]; BLR X8; LDR X8,[X22]; STR X0,[X8,#30]. Thus conditional virtual getter supplies interface+30, not a directly allocated object at that site. No claim of runtime receiver type yet. 377A040 entry STP X0,X1,[SP,#10] at377A050;377A0B8 ADD X0,SP,#10;377A0BC BL198AF4. This preserves configuration pointer as first input member, with separate X8 return buffer.

## ARRIVAL-395H three configuration sources
Actual three direct call sites to377A040: 3773B24 with X0=X19+400 (formed3773AF8), 3778C0C with X0=X19+268 (3778BFC), 3781808 with X0=X19+40 (37817F8). Correspond to prior static owner type1/type2/type0 layout. Bounded caller windows do not alone prove full enclosing CFG or X19 provenance. Independent previously pinned Owner constructor exports corroborate the same offsets and calls:
| Backend mode candidate | Owner ctor | Embedded configuration | Configuration ctor | Installed address point from C |
|---|---|---|---|---|
|0|37727A0|+400|1CED00|4748E20|
|1|37812E0|+40|144844|4742100|
|2|3778390|+268|12D6F4|47409C0|
038727a0.c calls FUN_002ced00(param_1+0x80) with undefined8* owner; 038812e0.c calls FUN_00244844(param_1+8); 03878390.c calls FUN_0022d6f4(param_1+0x4d). Independent 002ced00.c blobd86eef3c46c44ee57d3a6eb2c997b462dcce6544 installs Ghidra4848E20 after FUN_002a1004; 00244844.c blobc01d1e52a026569face063af11509b72d979708b installs4842100 after FUN_00254174; 0022d6f4.c blobc90853441a4bb8f64d517468892a3ae33326bbc0 installs48409C0 after FUN_002a1004. These are distinct embedded configuration subobjects, not the 73C8 selected-record composite. Actual +1C8 targets and downstream returned object vptr remain pending. Local historical archive exact-slot search for4748FE8/47422C8/4740B88 found no matching recorded values, so no target guessed.

## ARRIVAL-395I additional job references
Accepted JSON relative references4746610->1948FC,4ACD398->193BC8,4ACD3A0->1939FC. They corroborate named job-related source exports; do not assert full job table membership or map readiness.

## New extraction
[Script](../Scripts/acnh303_join_configuration_receiver.py) commit6f8e224535e9ae9abb13e629cfa6454a26acfa6e and [workflow](../.github/workflows/acnh303-join-configuration-receiver.yml) commit116e84c3a947c8f2509fe6192972ef1b3c5ae48e, exact remote readback. Pins five original ranges168B, six C blobs, four positive direct edges, extracts seven selected configuration methods per type (21 slots), three ctor windows and direct/relative references. No complete function boundary claim for bounded windows. New CI not yet accepted. Next inspect concrete +1C8 methods, returned receiver constructor/VPtr and +60 implementation. No independent target identity proof, generation binding or runtime arrival testing. No production changes or live values. runtime_verified=false; production_eligible=false.
