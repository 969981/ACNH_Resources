# EventFlowCore V2.8 — actor and declaration array builder

V2.7 verified CI 46547648888 / artifact 15438659523: 875/875 passed, 2623 new entries (875 empty, 874 template, 874 explicit root), 55 with defaults, 81 default records copied, 1017 with dependencies, 5685 indices, exact reversal.

V2.8 builds a corpus-derived catalog of primary actor names, Action/Query declarations and observed parameter key/tag shapes with call counts. This is observation, not native ABI, return-domain or scope proof. The catalog is produced from the original corpus in CI; CLI accepts a caller-supplied catalog and does not certify its authenticity. Append static actors with observed primary names and unique secondary names, no actor params, no dynamic binding; concurrent_clips=1 following pinned evfl actor.py. Existing actors may append declarations observed for the same primary name across files. Existing actor and per-actor interface indices remain unchanged; total action/query counts and actor array count updated. Copy old actor array, replace selected declaration arrays, retire old pointer slots, extend STR and rebuild RELT. No new event references these declarations in this round; arbitrary new secondary identifiers may not be meaningful at runtime. No dynamic actor creation, runtime or ELF signature validation. No original files modified.

Validate full parsed graph except intended actor declarations, exact original parameter records, entry metadata and original actor bindings, new static binding fields, all pointer roles, and exact SHA256 reversal. CI samples one static actor per applicable file plus available missing observed declarations for existing actors. Report catalog and summary. 
```
python Scripts/acnh303_eventflow_actor_builder.py audit
python Scripts/acnh303_eventflow_actor_builder.py edit --input original.bfevfl --plan plan.json --catalog observed_declarations.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_actor_builder.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
```
Plan schema acnh-eventflow-actor-plan-v1, source_sha256, actors [{name,secondary,actions,queries}], expand [{actor,actions,queries}]. Next: template-free event construction using declared indices and observed parameter shapes; dynamic binding and native validation remain separate.
