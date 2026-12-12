# R14Q — relocation-backed height provider slots

Baseline c023877b619dc431cb7b7adcfb915362b54aece8. PR #129 research only.

## Recovered evidence
Downloaded prior R100 GitHub Actions artifact 14881442847, zip SHA256 6113436624d54b104071b4aecbeaaae1d64c4f33fa8843c5448e359d1d1f03a4; extracted acnh303_relocations.sqlite3 SHA256 017b781d66077284aa8881a7b919966af249fa894e1ec2b11d01fa9b33656da1. Local PRAGMA quick_check=ok, COUNT=380793. Metadata source NSO SHA256 68c7fbeda353f8e4a283eac6a9b99e713e72a327048214bf6a4e7214616b87c1, ELF SHA256 145903c25d37a7c90e8818440bcf462b3dca490e11e45cf435605ab00d709664, slide 0x100000. Actual SQLite and archived ghidra_relr_references.csv crosscheck 32/32 (2 alias slots and 3x10 code slots), 13/32 exact C export fields. Two representations of same source, not independent binary captures.

| Alias slot | Relocated target VA | Object vptr |
|---|---|---|
|04BB5CB0|0492A760|0492A770|
|04BB5C98|0492A6F0|0492A700|

| Offset | 0492A770 | 0492A700 | 0492A868 |
|---|---|---|---|
|00|009612C8|00960C84|00974D18|
|08|009613B0|00960D08|00974E04|
|10|00960E20|00960AA0|00961CFC|
|18|00960F34|00960B54|00961E88|
|20|00961030|00960C7C|00960C7C|
|28|00960F98|00960C48|009626FC|
|30|00960F9C|00960C4C|00962700|
|38|00960FAC|00960C5C|00962FD8|
|40|00960FB8|00960C68|009636D4|
|48|00960FC4|00960C74|00963BB0|

All table slots above RELR, target region text; offsets measured from stored vptr, not RTTI header. 0492A868 is a vptr token observed in 00961CFC, slot +30 is exact same entry as prior grid query 00962700 (do not infer ABI from decompiler signatures); concrete +38 entry newly located. Five of six +30/+38 targets lack exact Ghidra C exports; connector direct fetch returns 404. Tiny contiguous entries may be stubs or wrappers; not yet disassembled. 01394080 (bf665cf34d60f6223608e62bbba9b0579f067d01) uses 04BB5CB0+10 at owner+160, 0222F130 (91ea1e51e23c49cfe0f9d7056fdb9c83f83b4331) at owner+280; 0375D604 (286f5ddc85ee2ffe783b6f7f28f35f79f6b34ae5) also references same alias, corroborates R14P's six embedded providers. No original class name inferred.

## Targeted CI
New Scripts/room_r14q_native_height_windows.py commit 60238797bdf28e0728c08f2662ae2896b3b7ae28, workflow .github/workflows/room-r14q-native-height.yml commit 52283cbab1040ee00d4835bab9c581e629c7a764. Workflow restricted to research branch push/path, sparse checkout, read-only permissions. Run https://github.com/969981/ACNH_Resources/actions/runs/46343845684 observed in progress. Script uses existing authenticated NSO/ELF decoder, requires raw byte agreement, validates relocation slot targets, exports small disassembly windows and direct branches, entire initializer 0153F450..01540040 (R100 init ordinal 4692, next entry). Checks if original wall table file-backed (BSS remains null). Full ItemParam CSV original SHA pin, BCSV row ID and resource name byte checks for all 110 model keys; exports ambiguous and missing separately; scans candidate size fields by domains but never marks semantic_verified. CI not yet accepted; no new results claimed from this script. R14P 39/110 identity baseline remains until actual artifact.

## Status
Height slot addresses recovered; no original runtime traces, verified support height 0/110, wall coefficients 22/36, no new room GLB. No merge to base or store. Next: inspect verified raw instruction outputs, resolve stub targets and wall stores, complete ItemParam identity join then size selector and actor transform.
