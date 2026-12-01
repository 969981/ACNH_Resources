# MetadataCore V3.5 · Callback relocation and selection RNG

[[ACNH_METADATA_V34_REFERENCE_INITIALIZER]] · [[ACNH_METADATA_V33_REFERENCE_CONTROLFLOW]] · [[ACNH_METADATA_V29_PREFERENCE_EXPONENT]]

## Verified V3.4

Run 46579599305 success, job 142410518231. Original nine instructions at 01B17934..01B17954 establish 0532A758=0, 0532A75C=12, 0532A760=13, 0532A764=14. All 16 mode3 projection cases passed. RELR slot 0482F090 points to initializer 01B16D90. DT_INIT_ARRAY module offset 74600448, length 69984 bytes; Ghidra VA range 04825000..04836160 (exclusive), 8748 entries, slot index 5138 (zero based). This establishes array membership, not observed loader execution or exclusion of later stores.

## META-102 · callback slots

021E2300 assigns PTR_FUN_04A77090 to category 0x12 filter, 04A77068 to category 0x10 filter, 04A77018 then 04A77040 to category 9 filtering, with 049FF448 used for constructing initial category bitmap. Category 9 initially unions categories 9 and 10, with 11 included when context +4 == 0x2e. Initial candidate bitmap spans 15000 positions; invalid catalog lookup or false callback clears the bit. The first three predicate contexts capture local_ac pointer, param_2, and flag bytes; second category9 filter has a different local context. Do not infer readonly behavior from the wrapper's use of bool return.

New acnh303_reference_callbacks.py reads all five slots from pinned original NSO, requires a local relative relocation resolving into executable text, inventories decompiled path, bounded native instructions, direct calls, possible stores and indirect transfers. Full body inventory is artifact only. A next-function boundary is not a proven control-flow extent. Missing relocation fails CI rather than guessing a target.

## META-103 · wrapper RNG

021E2300 uses global four-word state at 05582B70/74/78/7C when 05594B4C == 1; xorshift128 step: t = uint32(a ^ (a << 11)); next = (b,c,d,uint32(t ^ (t >> 8) ^ d ^ (d >> 13))). Alternative route uses low32 system tick to generate four words with repeated uint32((n ^ (n >> 30))*0x6c078965 + i), i=1..4, then takes the same next-word expression. The resulting word becomes a discrete uniform-grid float by bit reinterpretation, (word >> 9)|0x3f800000, subtract 1.0. Synthetic test vectors independently computed. Scorer 021DF720 has distinct RNG branches: do not substitute wrapper RNG blindly. No state initializer or seed/runtime validation yet.

## META-088/100

021DF720 has eight syntactic early return 0.0 sites before powf, including catalog, reference/other gate, tag, color and gender checks. Even a proven zero exponent would not make all candidates equal-weight; early-zero paths remain zero. V3.3 direct CFG dominance 9/9 stands, indirect mutation still open. New CI pending, no runtime or complete scorer claim.
