# R14M — native wallpaper-to-window selection and side-wall module evidence

Baseline c24b6d0ead5baf3b47477fbc6afa94abb0d657e2, PR #129 draft. Static research only; no GLB rebuild or independent CI in this round. Previous local 110 furniture / 60 shell GLBs unchanged.

## Native window shape data flow

- `017ce2f0` (blob 807d043eb09bbce0492bf73a1278400bd3a0e4f7) reads RoomWindowParam field CBC01F0D (signed immediate -0x343fe0f3), maps CRC32 of the embedded ASCII None/Square/Circle/Arch to 0/1/2/3 and writes per-row ushort cache DAT_05293000. The other field C90AB4C4 has distinct values; do not substitute it for shape.
- `017c1ba0` (e869882a75e41adb868513b0c67d166da4cf3b62) and `017c0c70` (ad9a30948b911cca13bbb12143f5e50e2e4981d4) read RoomWallParam field E3A28616 (-0x1c5d79ea) as ushort foreign ID, resolve via table base +0x600/count +0x5e0/pointers +0x5e8, compute row index, and read DAT_05293000 with bound DAT_05292ff8 and value <4. Invalid paths return 0.
- `017839b0` (8137d3a4512b2da7084f4360e9a0725b4f044a48) switch maps 0 empty string, 1 Square2m, 2 Circle2m, 3 Arch2m.
- `017f827c` (dea1337c2790e0d6bb1c1f6b2658ef6812d26896) returns zero if context +0x1cc bit1 is set; otherwise calls 017f1348 for direction-selected wallpaper and 017c0c70. `017f1348` (96999b78a62b1114e2237633cdcd4d4678256dbc) chooses +0xf4 item descriptor when +0xfe flag and +0x100 direction match, otherwise +0xd0; additional validation and fallback paths present, not assigned semantic names.
- `0176e6b0` (0799a95a7026df58a8bcb95479dee0cbb98070d8) converts +0x170 raw angle into directional index (possible remap at +0x6e8), calls 017f827c, and selects Square/Circle/Arch 2m or 4m resource strings according to bVar17. Case 0 with bVar17 true clears both names and submits two ordinary walls via 007402e0 at +/-10 offset; writes returned IDs at +0x700/+0x704. The false branch is different; do not generalize the two-wall substitution. This is a window-module resolution path, not yet a proven full consumer chain from record callback LAB_0178f13c.

## Side wall records

0179f0d0 (a797ed106a7d0b44333240a10acdb73fee538c71) and 017a1380 (385117e769b44a144220ea686b9ba6d02120129b) generate mirrored side walls with x=160 +/- width*5. For depth 4/6/8/10, initial square window width is respectively 4m/2m/4m/2m, all at z=160. Other segments are ordinary 2m walls; exterior record separately. Window XYZ candidate written to +0xf28/f2c/f30 or +0xf34/f38/f3c, selected by x <= state +0xd74; Y=15.0 in all branches. This is a window state position, not proof of mesh-center or furniture support height. 018081d0 and 01808c00 call 0179e460 with entrance enable (iVar6==0) after hash/state predicate; 01809630 always passes zero. All three call 0179f0d0, 0179f740, 017a1380. Ant00 actual scene caller and entrance mode remain unresolved.

## Actual CSV join replay

Read full UTF-8 CSVs at baseline, parsed header names, checked row widths and unique IDs. CRC32 computed using standard reflected polynomial 0xEDB88320, init/final XOR 0xffffffff. 313 wallpaper rows / 24 window rows; 313 unique wall IDs and 24 unique window IDs, no unmatched foreign keys or unknown shape hashes.

| Enum | Name | CRC32 decimal | Window configurations | Wallpaper associations |
|---:|---|---:|---:|---:|
| 0 | None | 3751981041 | 1 | 162 |
| 1 | Square | 3394203039 | 17 | 140 |
| 2 | Circle | 3541786703 | 3 | 5 |
| 3 | Arch | 1478528372 | 3 | 6 |

CSV blobs: UnPack/1/Bcsv/RoomWallParam.csv f923b24deb1ab2bc7991ea06acfc5849c7f8210a; UnPack/1/Bcsv/RoomWindowParam.csv 53d7eea0f04000d66ddd00489152aa18463a7457. Minimal Python reproduction from repo root (equivalent to executed JS CSV/CRC audit, Python snippet not independently run):

```python
import csv, zlib, collections
def load(name):
    with open('UnPack/1/Bcsv/'+name+'.csv', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
walls, windows = load('RoomWallParam'), load('RoomWindowParam')
enum = {str(zlib.crc32(n.encode())): i for i,n in enumerate(('None','Square','Circle','Arch'))}
idx = {w['hash_54706054']: w for w in windows}
assert len(idx) == len(windows) == 24
assert len({w['hash_54706054'] for w in walls}) == len(walls) == 313
assert collections.Counter(enum[w['hash_CBC01F0D']] for w in windows) == {0:1,1:17,2:3,3:3}
assert collections.Counter(enum[idx[w['hash_E3A28616']]['hash_CBC01F0D']] for w in walls) == {0:162,1:140,2:5,3:6}
```

Ant00 V4/V5 wall candidate RoomTexWallMoss00: row 164, config ID 217, raw 58AFF4FB=5458, E3A28616=6; RoomWindowParam row 0 ID 6, CBC01F0D=3751981041=None, empty model name. No-window V5 is consistent with selected wallpaper source; actual room selection, runtime mode, and entrance remain unverified. No new GLB delivered.

## Furniture support next evidence route

Re-read earlier state registrations 03454a44 (51187e3d9498a892fe34894f985cdefe1c93c3fe), state 2 cPutFtrForInterior LAB_03456ea0/03456eb0; 03189918 (0e0f3fce3f1bf974d4fb44976a7fbedade75951a), state 11 cPutItemForInterior LAB_0318f4bc/0318f534. These are callback labels, not established function entries; prior research already identified these. Trace placement parent/child actor and collision/locator transform before claiming any desktop height. Zero verified native support heights, no changes to FurnitureGeometryCore. Next R14N: extract callback containing functions / ELF, trace y calculation; independently replay shell geometry CI when local scripts become available. Keep draft PR #129 and default/store unchanged.
