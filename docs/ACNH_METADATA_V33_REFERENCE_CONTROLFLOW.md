# MetadataCore V3.3 · Native item projection and scorer control flow

[[ACNH_METADATA_V32_REFERENCE_INSTANCE]] · [[ACNH_METADATA_V31_CALENDAR_DISPATCH]] · [[ACNH_METADATA_V30_REFERENCE_OUTFIT]]

## Verified inputs

- V3.2 run 46570917712 success, artifact 15449827600. Original NSO table at 04177938: 7699..7714, then 13793; 04101D00: 0,14042,14043,14044. These are 21 table entries, not proof of runtime subtype initialization.
- V3.1 run 46569314340 success, artifact 15450280037.
- V3.0 run 46566276783 success, artifact 15448870573. Exact reference item joins 417/417; 301 distinct IDs. 834 reference MinorSeries records, Japanese 14 and China 10 static tag hits; neither is an actual preference probability.
- V2.7 run 46561553764 success; V2.8 46562225757 and V2.9 46563632809 success.

## META-088

V3.0 machine-code evidence gives three direct zero stores and nine direct call sites:

| Caller | Zero store | Stack slot | Calls |
|---|---|---|---|
|021E0730|021E0D24|SP+74h|021E18C0,021E1E98,021E22C4|
|021E2FB0|021E37B0|SP+34h|021E4394,021E47A4,021E4AA4|
|021E4AC0|021E5294|SP+34h|021E5E54,021E6238,021E6518|

All are STR WZR, and all nine target 021E2300 with argument structure base SP+60h or SP+20h respectively. 021E2300 passes param_2 to 021DF720; scorer exponent is param_2[5], i.e. +14h, with powf ABI verified in V2.9.

New Scripts/acnh303_reference_controlflow.py reconstructs direct intra-function graph, tests reachability with the zero store excluded, records unresolved branch exits and argument windows. Calls are modeled as returning; no proof of stack alias or callee mutation, indirect branches, or complete reaching definitions. Do not promote exponent to zero solely from a direct graph dominator. Unknown remains NULL.

## META-099

01B03610 compares runtime globals 0532A75C, 0532A760, 0532A764 in that order. New bounded scanner extracts ADR/ADRP direct page references, tracks a short ADD/MOV address chain with register clobber checks, and emits candidate access instruction and function start. Does not cover arbitrary pointer/GOT chains, all access widths, indirect writes, cross-block dataflow or constructor ordering. Runtime values and writers remain unresolved until evidence is inspected.

## Release gate

V3.3 adds native reference control-flow evidence and verifies both original mapping tables against V3.2. New CI is pending at submission; no complete scorer, database rebuild, Studio sync or runtime validation claim.
