# EventFlowCore V2.9 — independent node construction

V2.8 actual CI 46549129078 artifact 15439563081: 869 applicable files passed, 869 actors, 871 existing actor expansions, 1671 action and 1527 query additions, 6 skipped, zero failed. Catalog has 20 primary names and 2258 actor-operation pairs.

V2.9 builds new 40-byte v3 Action/Switch/SubFlow records from explicit plans without copying any template node or parameter bytes. Old event array copied to preserve indices; new node bytes start at zero. Supports all six observed parameter tags 0 Argument, 2 Int, 3 Bool, 4 Float, 5 String, 12 ActorIdentifier; new floats must be finite. Independently builds DIC, parameter items and external Pascal strings. Existing Actor and operation declarations required, key/tag shape must match corpus-derived V2.8 observed evidence. Query case values must be observed in the same source for that primary actor/operation; external or local SubFlow target and shape must be observed in source, local entry names checked. These conservative constraints do not prove ABI, argument scope, full query return domain, external resource availability or runtime validity. Caller-supplied catalog is not authenticated. New nodes detached from existing roots; use V2.6 for linking and dependency maintenance.

STR and RELT regenerated; full expected graph, typed records, entry/actor metadata, pointer coverage and SHA256 undo checked. Original files never overwritten; receipt and output are separate, not crash-atomic. CI chooses first representable example per type from each original file as semantic input (not raw template bytes), then independently constructs new records and reverses. Sampling, not exhaustive combination testing.

Plan example (illustrative):
```json
{"schema":"acnh-eventflow-independent-node-plan-v1","source_sha256":"<actual hash>","nodes":[{"type":"ActionEvent","name":"NewEvent","actor":0,"operation":"EventFlowActionExample","params":[{"key":"Count","tag":2,"value":5}],"next":null}]}
```
```
python Scripts/acnh303_eventflow_independent_node.py audit
python Scripts/acnh303_eventflow_independent_node.py append --input original.bfevfl --plan plan.json --catalog observed_declarations.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_independent_node.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
```
Next: Fork/Join builders, complete-file serializer, global query/subflow evidence, native scope checks and Product BYML integration.
