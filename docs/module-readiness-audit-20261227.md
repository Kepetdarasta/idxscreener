

## Follow-up implementation — source line-item mapping governance (2026-12-28)

Added `src/fundamentals/mapping.py` and `tests/test_fundamental_mapping.py` as an offline governance contract for source-to-canonical accounting line-item review. Decisions are explicit (PENDING, APPROVED, REJECTED, NOT_MAPPED); approval requires reviewer identity, a timezone-aware timestamp, and an evidence reference. Unreviewed or rejected items cannot carry a canonical code. Original source labels are preserved.

No canonical accounting taxonomy or IDX-specific mappings were invented. The official Data Reference dictionary and representative statement samples remain prerequisites. No database schema/migration, persistence, ingestion, ETL, ratio, valuation, UI, PR merge, or Production action was performed. CI verification is pending for these latest commits.


## Follow-up implementation — point-in-time fundamental fact availability (2026-12-28)

Added `is_reported_fact_available_as_of(fact, as_of)` in `src/fundamentals/contracts.py` with offline tests. It permits a reported numeric fact only if the source publication timestamp is known and no later than the screening cutoff. Missing publication timestamps and non-reported statuses fail closed. Retrieval time is not substituted for publication time, preventing a common historical look-ahead error.

This helper is not yet integrated into screening or database persistence; restatement/correction versioning remains required for a complete point-in-time pipeline. CI verification is pending. No schema, migration, ETL, DB, PR merge, or Production change was performed.


## Addendum — mapping effective-date enforcement (2026-12-28)

Added `is_mapping_approved_for_period(mapping, period_end)`. A source line-item mapping is usable only when its status is APPROVED and the report period falls within its inclusive effective-date range. Pending, rejected, and not-mapped records fail closed. Offline tests cover status and date-boundary behavior. The helper is not yet connected to ingestion/persistence. CI verification for this latest code is pending. No DB, ETL, merge, or Production action was performed.
