# EventFlowCore V3.7 — original native factory candidate index

V3.6 CI 46556737558 / artifact 15443143136 succeeded. All 25 workflows succeeded on 3d94c6f. Overlay test retained 5827 original ordered dependency lists, added 2 entries and 173 dependencies, cycle fixture 8002 dependencies, stale plan rejected. No runtime verification.

## Native evidence sources

- [[Native-Pointer-Research-3.0.3/22-EventFlow名称对账与PocketMenu命令分发]]
- [[Native-Pointer-Research-3.0.3/37-EventFlow动作工厂与消息业务桥接]]
- [[Native-Pointer-Research-3.0.3/38-原版Query别名与消息动作完成条件]]
- Scripts/acnh303_r101_factory_records.py
- Scripts/acnh303_r100_nso_decode.py

Historical documents establish MurmurHash3 x86_32 seed 0, the Receptor Action table fields +2C8/+2D0 and Query +2D8/+2E0, and canonical alias lookup. Query canonical GeneralChoice hash 7CB4E1B6, record RVA 4881670, constructor VA 0115DCD0, vtable +30 callback VA 00FBADAC. CheckSubflowResult hash 48CE8C2B, record RVA 4880930, constructor VA 01152AA8, callback VA 00FC9A38. The runtime global table fields are not file-backed and cannot be read as static tables. These are historical static evidence, not a new runtime result.

## V3.7 inventory

Read every original BFEVFL and BindInfo; collect declaration counts and actual 55535 Action/Query calls, preserve duplicate alias rows, include canonical targets. Decode authenticated NSO and ELF using existing R100 decoder. Scan all 380793 original relocations for non-text 8-byte-aligned records with observed Murmur3 hash, zero reserved u32, +8 RELR/RELATIVE relocation to aligned text address; cross-check 16-byte record and constructor first16 against ELF bytes. Report collisions across observed names, multiple/no candidates, call counts, and exact 19 historical anchors from R22/R37/R38/R101. RVA distinct from Ghidra VA; use actual ELF base. One-hop canonical binding only. Candidate records do not prove factory registration, constructor CFG, vtable address, actual dispatch, or native parameter ABI. No live process access or modified game data. CI pending.

```
python Scripts/acnh303_eventflow_native_factory_index.py --root . --out artifacts/eventflow-native-factory-index
```

Next: classify contiguous factory record regions and recover real publication paths; trace constructor object/vtable stores and exact callback slots only with dual-source instruction evidence. Product order 190 unresolved entries remains separate.
