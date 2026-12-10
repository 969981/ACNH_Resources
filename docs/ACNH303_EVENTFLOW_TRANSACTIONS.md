# EventFlowCore V2.3 — typed scalar and multi-parameter transactions

V2.2 actual CI 46460287178 / artifact 15398836411: 875 scanned, 866 eligible files passed one external literal +16/-16 byte edit and byte-identical restoration; 9 lacked eligible literals, 0 failed. This is per-file sampling, not exhaustive edits of every string.

V2.3 adds signed Int32, Bool and IEEE Float32 edits plus existing literal editor. Canonical true 0x80000001 and false 0 match pinned evfl container writer; undo preserves the exact original payload bytes, including noncanonical true and signed zero. Reject invalid numeric types/ranges and new nonfinite floats. Preflight source SHA256, expected old value and exact tag; reject duplicate event/key targets. String changes in reversible transactions are limited to UTF-8 length deltas divisible by eight (and existing external unique-pointer guard). Each scalar write changes only four payload bytes, validates graph and all typed parameters and unchanged RELT slots. String edit uses V2.2 checks. Apply works in memory, then verifies complete inverse restores original SHA256 before publishing. Output and receipt are separate new paths; existing paths are never overwritten. Receipt and binary publication are not a crash-atomic two-file commit; failure during binary publication removes receipt. No runtime semantic validation.

Plan:
```json
{"schema":"acnh-eventflow-edit-plan-v1","source_sha256":"<actual hash>","edits":[{"event":0,"key":"Example","tag":2,"expected":1,"value":2}]}
```
Example only; use real event/key/tag/value.
```
python Scripts/acnh303_eventflow_transactions.py apply --input original.bfevfl --plan plan.json --output changed.bfevfl --receipt receipt.json
python Scripts/acnh303_eventflow_transactions.py undo --input changed.bfevfl --receipt receipt.json --output restored.bfevfl
python Scripts/acnh303_eventflow_transactions.py audit
```
CI samples first eligible parameter of each supported tag in each file, applies one mixed transaction, checks byte-identical rollback and stale source rejection. Reports counts by tag and mixed scalar/string. Original resources never modified. Next: parameter-key rename with DIC regeneration and object allocation.
