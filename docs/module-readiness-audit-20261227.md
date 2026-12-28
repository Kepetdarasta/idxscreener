

## Follow-up implementation — source line-item mapping governance (2026-12-28)

Added `src/fundamentals/mapping.py` and `tests/test_fundamental_mapping.py` as an offline governance contract for source-to-canonical accounting line-item review. Decisions are explicit (PENDING, APPROVED, REJECTED, NOT_MAPPED); approval requires reviewer identity, a timezone-aware timestamp, and an evidence reference. Unreviewed or rejected items cannot carry a canonical code. Original source labels are preserved.

No canonical accounting taxonomy or IDX-specific mappings were invented. The official Data Reference dictionary and representative statement samples remain prerequisites. No database schema/migration, persistence, ingestion, ETL, ratio, valuation, UI, PR merge, or Production action was performed. CI verification is pending for these latest commits.
