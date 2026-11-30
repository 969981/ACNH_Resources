# EventFlowCore V2.2 — variable-length external literal edit

V2.1 CI 46459527856 artifact 15396569197: all 51,114 DIC records exactly regenerated at original string offsets, all 104,704 nonempty keys resolved; 51,114 empty-root and negative lookups each, no errors.

V2.2 edits one original Tag 5 String parameter by event index/key. Only an external Pascal string with a unique registered pointer reference is eligible. Reject aliasing, internal pointers, pooled strings, Argument/ActorIdentifier and unsupported formats. The replacement preserves suffix alignment by rounding the length delta upward to an 8-byte multiple. Shift original trailing bytes, relocate every registered pointer slot and target, rebuild RELT groups, update header filename offset, first block offset, RELT offset, file size and relative STR offset. Preserve original nonpointer bytes outside the replaced record and original RELT trailer. Validate against pointer-role audit and exact parsed graph (only selected value and relocated EntryPoint pointers may differ) plus every raw parameter tag/value.

This is a bounded edit primitive, not arbitrary graph serializer. It never overwrites the source. CI selects the first eligible literal per file, grows by 16 UTF-8 bytes then shrinks to the original string. Requires original pointer map and pre-RELT bytes restored except the derived file-size field. Full byte identity reported separately because original group packing can differ from regenerated packing. Files with no eligible literal are explicitly skipped. No modified resources are executed or committed. Runtime semantic validity of edited values not established.

    python -m unittest discover -s Scripts -p test_acnh303_eventflow_literal_edit.py
    python Scripts/acnh303_eventflow_literal_edit.py audit
    python Scripts/acnh303_eventflow_literal_edit.py edit --input original.bfevfl --output changed.bfevfl --event 0 --key Name --value Example

The example event/key are illustrative, not a verified resource. Next: controlled scalar edits, multi-edit transaction and STR/DIC key rebuilding with newly allocated offsets.
