# EventFlowCore V3.8 — native published registry and VTable candidate reconciliation

V3.7 CI 46558079215 / artifact 15444341659: all 26 workflows passed. Downloaded actual index: 2137 names, 2135 unique candidates, 2010 distinct factory records, no observed name collisions or ambiguous candidates, 54729/55535 calls covered, 19 historical anchors. Missing: ExitFlowchart (805 calls; historical special handling) and ReleaseVersionFile (1 call, unknown).

Focus from actual V3.7 artifact (Ghidra VA = RVA + 0x100000, not ELF base):
|Name|Hash|Record RVA|Constructor Ghidra VA|Calls|
|---|---|---|---|---:|
|IsMyVillage|21369DC3|487FF60|0114A400|303|
|NetDemoNextStep|AAD092DC|487DEC0|0112B604|8|
|NetDemoLock|E63CB81C|487F140|0113CBAC|9|
|NetJoinSessionVillage|E23F617C|487EFD0|0113B4A0|3|
|NetLockFailReason|4A87CA48|48809A0|01153030|3|

The existing R101 scanner derives 1255 Action and 959 Query entries, seven categories each, from static publisher stores (main RVAs 6BB6C4/6BB6E8, 6BB798/6BB7A4). Reuse R101 rather than infer registry boundaries from V3.7 sparse contiguous matches. CI runs the R101 scanner against authenticated original NSO/ELF (Ghidra C exports optional for this audit), checks publisher instruction bytes and traced values, validates all 2214 records' raw bytes, hashes, constructor relocations, and category membership, then joins pinned V3.7 candidates by record RVA + kind + hash + constructor RVA. Distinguish no registry candidate, unique/multiple/no VTable candidate. Re-check each R101 VTable candidate's actual x0 offset-zero store instruction, relocation dispatch slots and callback instruction bytes against both sources. R101's straight-line constant trace is not complete object dataflow or CFG; even a unique candidate is not a proven business callback or callable ABI. Focus report includes bounded 0x100-byte instruction windows, not function bounds. No modified resources or game runtime access.

Reference: [[ACNH303_EVENTFLOW_NATIVE_FACTORY_INDEX]], [[Native-Pointer-Research-3.0.3/37-EventFlow动作工厂与消息业务桥接]], [[Native-Pointer-Research-3.0.3/38-原版Query别名与消息动作完成条件]], Scripts/acnh303_r101_factory_records.py. Exact new registry coverage and callback addresses pending CI.
