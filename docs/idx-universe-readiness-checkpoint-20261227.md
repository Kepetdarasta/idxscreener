

## Addendum — source line-item mapping governance (2026-12-28)

Added an offline review contract for source-to-canonical financial statement line-item mappings:
- `src/fundamentals/mapping.py` defines PENDING, APPROVED, REJECTED, and NOT_MAPPED states.
- Approved mappings require a canonical code, reviewer, timezone-aware review timestamp, and evidence reference.
- Pending/rejected/unmapped entries cannot carry a canonical code. Source labels remain preserved verbatim.
- Tests: `tests/test_fundamental_mapping.py`.
- Design: `docs/fundamental-mapping-governance-20261228.md`.

No IDX line-item taxonomy or mappings were guessed or pre-populated. The official Data Reference dictionary and sample statements remain required before mapping review. No DB schema, migration, ETL, external source access, PR merge, or Production action was performed.

CI #285 for commit `8a9c4774b44cca587ba63cbb5fcd1aeb63add2f5` completed successfully, including Next.js lint/type/build and Python compile/unit tests plus the 944/945-candidate read-only import-plan dry runs. The new mapping-governance commits require their own CI run; do not treat CI #285 as verification of these later commits.
