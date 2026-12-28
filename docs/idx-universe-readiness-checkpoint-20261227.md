

## Addendum — source line-item mapping governance (2026-12-28)

Added an offline review contract for source-to-canonical financial statement line-item mappings:
- `src/fundamentals/mapping.py` defines PENDING, APPROVED, REJECTED, and NOT_MAPPED states.
- Approved mappings require a canonical code, reviewer, timezone-aware review timestamp, and evidence reference.
- Pending/rejected/unmapped entries cannot carry a canonical code. Source labels remain preserved verbatim.
- Tests: `tests/test_fundamental_mapping.py`.
- Design: `docs/fundamental-mapping-governance-20261228.md`.

No IDX line-item taxonomy or mappings were guessed or pre-populated. The official Data Reference dictionary and sample statements remain required before mapping review. No DB schema, migration, ETL, external source access, PR merge, or Production action was performed.

CI #285 for commit `8a9c4774b44cca587ba63cbb5fcd1aeb63add2f5` completed successfully, including Next.js lint/type/build and Python compile/unit tests plus the 944/945-candidate read-only import-plan dry runs. The new mapping-governance commits require their own CI run; do not treat CI #285 as verification of these later commits.


## Addendum — point-in-time fundamental fact guard (2026-12-28)

Added `is_reported_fact_available_as_of(fact, as_of)` to the source-neutral financial contract. A fact is eligible for a historical cutoff only when it is a reported numeric fact with a known publication timestamp no later than the cutoff. Missing publication timestamps and non-reported facts fail closed; retrieval time is never used as a substitute. Tests cover publication boundary, pre-publication cutoff, missing publication timestamp, non-reported facts, and timezone-aware cutoff.

This is a reusable primitive only; it is not yet wired into screening, ratios, or database queries. The full historical as-of pipeline still requires source-version and restatement/correction handling. CI verification for these latest changes is pending. No DB, ETL, merge, or Production action was performed.


## Addendum — mapping effective-date enforcement (2026-12-28)

Added `is_mapping_approved_for_period(mapping, period_end)`. A source line-item mapping is usable only when its status is APPROVED and the report period falls within its inclusive effective-date range. Pending, rejected, and not-mapped records fail closed. Offline tests cover status and date-boundary behavior. The helper is not yet connected to ingestion/persistence. CI verification for this latest code is pending. No DB, ETL, merge, or Production action was performed.
