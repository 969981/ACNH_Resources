# EventFlowCore V1.5 compiler compatibility retry

Actual V1.4 run 46439864625, artifact 15388044665: 875 decompiled, 822 compiled/reparsed, 574 strict rooted graph equal, 248 different, 53 failed compile. Downloaded summary.json and classified actual diagnostics: default type 24, subflow parameter type 21, variable use type 5, undefined variable 2, actor syntax 1. First strict comparison difference: node label/typed parameter 241, edge labels 3, terminal 2, entry names 2. These are first observed differences, not total root causes.

The pinned upstream parser treats AnyType too strictly at three distinct validation points. A narrowly scoped experimental patch permits AnyType at the relevant checks, resolves explicit defaults to the literal's concrete type before serialization, and leaves undefined variable, missing parameter, and incompatible concrete type checks enabled. It is applied to a fresh checkout at 821b2b5f4e7c31ccdf46a7743ccfcd0e3219a4f8 only; all patch contexts must match exactly. No changes to the upstream repository. This is a compatibility experiment, not recovery of native variable semantics.

CI downloads the exact baseline report, selects all 53 failed original files, reruns the same V1.4 graph comparison on the patched compiler, and saves retry_summary.json and detailed per-file diagnostics. It does not pretend that retry success proves whole-corpus regression coverage, runtime equivalence, or complete entrypoint metadata preservation. The original 574 strict matches are not changed or overwritten. A later full regression is required before promoting patched compiler. Actor grammar and missing variable handling remain separate work.

Reproduce after downloading baseline summary.json and checking out pinned tools:
    python Scripts/acnh303_eventflow_compiler_patch.py .eventflow-compiler
    python Scripts/acnh303_eventflow_compiler_retry.py --baseline baseline/summary.json --decompiler .eventflow-decompiler --compiler .eventflow-compiler
