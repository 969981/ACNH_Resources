# ItemResourceCore V2.2 — 双语植物枚举与生长阶段
[[ITEM_RESOURCE_CORE_V21]] · [[ITEM_RESOURCE_CORE_V20]] · [[ITEM_RESOURCE_CORE_V16]]

V2.1 CI 46549972860 failed at CRC join: 01246A90 uses Japanese domain (04BBBCA0 + 4E0), not English BCSV CRC. Read original 01246570 blob 7ef36e66c7beede616c9772fe520e0c4df7c4ee3, native alternate table via 04BBBC88 + 1D8. V2.2 extracts both 47-entry arrays and uses English CRC for strict join, preserves Japanese labels. V2.1 original failure kept for audit; V2.2 supersedes it.

Direct original FgMainParam parsing: 540 rows, 184 PltFlw* entries (stage 0=25,1=52,2=53,3=54). F5A73337 stage; 2C6A189E forward link 130 valid (24 0->1,1 0->2,52 1->2,53 2->3); 76E7FE08 reset link 53 valid (52 3->1,1 3->0). All target IDs exist and same kind. Preserve rare exceptions and sentinel 0xFFFE. 24 secondary IDs retained with their stages. These links and stage values are native consumer-backed static evidence, not full stage normalization execution or runtime watering proof. 2048 gene lookup rows, 47 bilingual types, 184 stage rows and 183 edges planned in SQLite with integrity/foreign key checks. No changes to original game or Studio yet. CI pending at submission.
