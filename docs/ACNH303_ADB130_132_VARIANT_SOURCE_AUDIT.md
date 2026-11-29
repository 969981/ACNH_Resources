# ADB-130/132: selector correction and native locale source audit

Baseline: CI 46226193413 passed on 6bde322, but range-only checks missed an incorrect pair at ordinary fabric index 0. The native functions 01AE3210 and 01AE3BC0 select channel A and B respectively; each reads body and fabric. Their switch cases and BCSV offsets prove fabric index 0 is 545F8769 (101) / ECE3E00C (102), not ECE3E00C / 62C23ED0. Remaining pairs unchanged. V1.0.1 records 32 exact field proof rows; 14 is a fallback/sentinel in multiple branches, not a proven color name.

Four unresolved base/common property tables: GOT slots 04BC0028, 04BC0030, 04BC0300, 04BC0308. No enum names guessed.

Original R76 manifest identifies eight Remake MSBT members, 9780 entries per locale across 14 locale archives. New source audit extracts original labeled text into a separate SQLite and checks keys and row counts. Association to item/remake ID, selector index and shared label rules is not yet verified. Ordinary candidates remain disabled for SKU. Missing icon candidates: item 14735 FtrWherearenParasol, body 0/1, fabric 0. No pixel or runtime verification. New CI pending at commit time.
