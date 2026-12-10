# EventFlowCore V1.4 — original-tag signatures and experimental compiler round-trip

V1.3 actual CI 46437276902: 875/875, 97,863 parameter records: Argument 961, String 43,158, Bool 26,869, Float 2,462, Int 24,405, ActorIdentifier 8. 71 mixed binary type keys vs 32 mixed JSON representation keys. Artifact 15388275772.

Important correction to V1.2: upstream decompiler strips EventFlowAction (15 chars) and EventFlowQuery (14 chars) before registry lookup; compiler adds those prefixes to CSV names. V1.2 used full names, so 875/875 nonempty output does not establish candidate signature application. Compiler also requires ParseType and ParseRule columns. V1.4 emits per-file short-name CSV with both tool schemas, uses actual binary tags for literal types, leaves ambiguous values as any, and does not label Argument as a literal string. Query cardinality is still observed, not native ABI. No custom conversion or parse rules inferred.

Pinned upstream compiler 821b2b5f4e7c31ccdf46a7743ccfcd0e3219a4f8, decompiler 95f33afe29572649d94b820128d54b5026e1b191. Both are experiments for 3.0.3, not proven production compilers.

Run:
    python -m pip install evfl==1.2.0 bitstring==3.1.7 funcparserlib==1.0.0a0 more-itertools==8.9.0
    python Scripts/acnh303_eventflow_roundtrip.py --decompiler .eventflow-decompiler --compiler .eventflow-compiler

Compare original and recompiled parsed graph by entry names, rooted node labels, actor/operation names, typed parameter values, numeric case labels, fork ordering/join references and next edges. Allows node renumbering and duplication. Strict graph mismatch may be due to restructuring, not necessarily behavior loss. Strict graph equality does not prove runtime equivalence, unreachable node preservation, entrypoint variable definitions/extended fields, raw float/boolean bits, actor metadata, or all original resource semantics. Byte identity is reported separately. Per-file failures and diagnostics are retained; experimental job success means reporting finished, not every file compiled. Do not replace original BFEVFL. Outputs remain separate CI artifacts pending review.
