# ACNH 3.0.3 EventFlowCore V1

## Input and outputs

Source: `e10617820db06889e1638499478da0de_NCA/1/EventFlow`. At baseline there are 875 top-level BFEVFL and two Info BYML files. Existing `UnPack/1/EventFlow` contains corresponding JSON. Recursively inventory all files in this directory; unexpected formats fail explicitly. This does not prove that other RomFS folders or archives contain no EventFlow resources.

Output is deliberately separate from existing UnPack:
- graphs/: regenerated structured graph including event index, actor, action/query, parameters, entries and ACNH extended entrypoint fields.
- ir/: readable, node-preserving text, not compiler-compatible source.
- dot/: Graphviz control-flow diagrams; dashed join reference is structural, not a runtime edge.
- info/: decoded BindInfo and EventFlowInfoProduct BYML.
- operations.json: declarations and actual node-reference counts per actor/action/query.
- subflows.json: all subflow references and resolution against parsed flowchart names/entrypoints.
- decompiled/: optional upstream code-like .evfl.txt; missing signature CSV means untyped, not authoritative.
- manifest.json: per-source SHA256, size, primary comparison, independent comparison and errors.

## Reproduce

Python 3.11, from repository root:

    python -m pip install evfl==1.2.0
    python Scripts/acnh303_eventflow_core.py

Optional upstream decompiler:

    git clone https://github.com/asteriation/acnh-eventflow-decompiler .eventflow-decompiler
    git -C .eventflow-decompiler checkout 95f33afe29572649d94b820128d54b5026e1b191
    python -m pip install bitstring==3.1.7
    python Scripts/acnh303_eventflow_core.py --out artifacts/eventflow-typed --decompiler .eventflow-decompiler --functions /path/to/version-matched-functions.csv

The upstream CLI permits running without functions.csv; CI tests that mode because a verified 3.0.3 CSV is not yet available here. Its historical mypy/typed-ast requirements are development tools, not blindly installed on Python 3.11. Upstream failures are recorded per file and cause a failed gate. Use a new output directory on each invocation.

## External projects / roles

- https://github.com/zeldamods/evfl — primary via existing ACNH-specific adapter in acnh303_asset_batch.py; pin PyPI 1.2.0. Upstream HEAD observed 9e33dbadfc76516e7f87c5d8f4d98874b393e3e2 (not asserted identical to release).
- https://github.com/asteriation/acnh-eventflow-decompiler — pinned experimental decompile backend, MIT.
- https://github.com/asteriation/acnh-eventflow-compiler — reference for later semantic round-trip; observed 821b2b5f4e7c31ccdf46a7743ccfcd0e3219a4f8. Upstream README tests 1.11.0, not 3.0.3. Do not treat recompiled bytes as original or overwrite ROM.
- https://github.com/NCF-Library/BfevLibrary — prospective independent .NET reader, observed 94cc4fc41bab01e13e5562f8ea5f06d09446c471; no executable integration yet.
- https://github.com/k-carbonatedtea/EventStudio — proposed GUI reference; repository commit lookup returned 404, not installed or verified.
- https://zeldamods.org/wiki/BFEVFL — format reference, not ACNH-specific runtime semantics.

## Verification and limits

The primary adapter already patches ACNH extended EntryPoint reading. It is compared against existing JSON and an independent bounded binary airport parser. The independent comparison checks node identity, actors, entrypoints, edges and supported scalar parameters; it does not prove all array/argument/actor parameter semantics. Independent parser coverage outside the airport is experimental; errors and unresolved subflows are retained rather than hidden. Missing entries may be due to dynamic or out-of-scope resources and must be investigated before claiming complete resolution. No runtime or ELF handler addresses are inferred. Fork join-reference is not a sequential control-flow edge. Node indices are local to the resource. Full ROM archive search, BFEVTM support, typed 3.0.3 function registry and compiler/.NET cross-validation remain follow-up work. Respect third-party licenses; dependencies are fetched, not copied here.

CI runs full conversion, uploads artifacts even on failure; generated files are not automatically committed to the public repository. Review manifest before promoting any new derived resource.
