# EventFlowCore V4.5 — player demo transition and snapshot candidates

V4.4 run 46578058586 artifact 15453382790 success, all 33 workflows. 40 scene branches: 9 bit, 11 symbol, 20 other/composite. Helpers 148+113+113=374 instructions, zero local gaps. GOT resolved stage index RVA 04B487D4, classification RVA 054C11C8, symbol object RVA 054CDAF8. The full 2048-byte classification table was not file-backed in the audit; do not treat it as a recovered database.

## Original scripted transition evidence

Actual C exports read this turn: [023ba8fc](../derived/3.0.3/ghidra12.2/c/a8/023ba8fc.c), [03ebb160](../derived/3.0.3/ghidra12.2/c/b1/03ebb160.c), [0071c8d0](../derived/3.0.3/ghidra12.2/c/c8/0071c8d0.c), [02514944](../derived/3.0.3/ghidra12.2/c/49/02514944.c), [02514a24](../derived/3.0.3/ghidra12.2/c/4a/02514a24.c), [016fcf10](../derived/3.0.3/ghidra12.2/c/cf/016fcf10.c). These are decompiler interpretations, not all statements dual-source verified yet. V4.4 downloaded request CFG confirms VA 2538424 calls resolver, actor+70+280 current behavior check, actor+60 or fallback receiver vfunc+100, conditional low-bit gate, VA 2538558 calls builder. Request return 1 means submission path, not free input.

Builder clears temporary actor+1980..19D9, copies four QWORDs +18E0..18FF to +1960..197F, converts two three-coordinate groups to packed fields (+1980/+1984/+1986 and +198A/+198E/+1990), chooses +1994 category, copies 0x7A bytes in chunks from +1960..19D9 to +1860..18D9, invokes state transition 03EBB160 with state ID 0x16. C export of transition shows current/previous state and callback invocation; do not invoke it externally. Historical PlayerBehaviorStates.json (base branch, not present in feature branch) names ID22 cDemoMove, slots +10/+20/+30 VA 02391998/023919CC/02391A68. Independent C exports for those callbacks not found; V4.5 walks raw machine instructions. Record resolver checks handles, flags, type and context; not unique SelfActor binding. Fallback receiver constructor C suggests vtable VA 049BCA08; audit tests relocated +100 slot, without claiming this is dynamic player's vtable.

## Snapshot and scope

Existing reader: root RVA 053F5738, eight selector DWORDs +D68+4*i, record stride D0 with two 68-byte records from +6E8. Existing owner constructor allocates 23E8; C initializer explicitly clears QWORDs at +D68/+D70/+D78/+D80. New full text scan finds scalar unsigned immediate stores to selector offset range and ADD immediate D68/6E8. Exclude SP-base direct stores. Counts are candidates only: same offset occurs in unrelated objects, derived-address, pair/indexed, memcpy and interprocedural writes not covered. No claim of real producer or publication ordering. Output raw instruction evidence, no player data. Read-only static analysis, no live calls, no production changes. V4.5 CI pending.

[[ACNH303_EVENTFLOW_SCENE_MOVE]] · [[ACNH303_EVENTFLOW_CONTROL_CONTEXT]] · [[Native-Pointer-Research-3.0.3/跨岛飞行与远方岛屿抵达判定]]
