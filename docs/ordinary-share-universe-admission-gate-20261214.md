# Ordinary-Share Universe Admission Gate — 2026-12-14

## Decision

The IDX Screener ordinary-share universe uses a fail-closed admission gate. A candidate is admitted only when both conditions are supported by explicit, reviewed evidence:

1. `instrument_type=ORDINARY_SHARE` and `instrument_type_status=ORDINARY_SHARE_VERIFIED`, with `ordinary_share_verified=true`.
2. `listing_status=ACTIVE_LISTED` and `listing_status_verified=true`.

A KSEI Registered Securities — Shares directory match alone is insufficient. It confirms directory membership only and does not distinguish ordinary/common from preferred shares.

## Current candidate snapshot

- IDX candidate codes: 944.
- KSEI Shares directory matches: 942.
- Not found in KSEI Shares snapshot: 2 (AMAN, PRIM).
- Ordinary-share verified from this evidence set: 0.
- Current-listing-status verified from this evidence set: 0.
- Admitted to the ordinary-share allowlist: 0.

This does not mean there are no ordinary shares among the 944 candidates. It means the evidence currently captured does not meet the admission standard. The 942 matches remain `SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN`; AMAN and PRIM remain `REVIEW_REQUIRED`.

## Known exception

IDX explicitly identified CNTB as Preferred Stock in the special-monitoring securities page. CNTB is not in the 944-code workbook snapshot. This is recorded in `data/universe/idx_security_class_exceptions_20261214.csv` and does not classify any other issuer.

## Code

- `src/universe/eligibility.py`: strict eligibility predicate and deterministic allowlist builder.
- `tests/test_ordinary_share_eligibility.py`: tests for positive admission, KSEI-only rejection, suspended-but-listed master retention, delisted/unverified listing rejection, duplicate and missing code rejection.

## CI

- Workflow: IDX-KSEI Candidate Reconciliation
- Run: 49198077343
- Result: success
- Tests: 12 KSEI and eligibility tests passed.
- Branch: `chore/staging-schema-audit-workflow`
- Commit: `88b0e73c28deb6c45060b8fe814c88a883c50051`

## Safety

No Neon STAGING writes, no ETL execution, no production access, and no merge to `main` occurred. The 944 candidates are not imported or activated. Daily screening eligibility remains separately governed by Policy A (exact screening-date candle and positive volume).


## Important model separation

A suspended security may remain listed on IDX. Therefore `listing_status` and `trading_status` are separate dimensions:

- `listing_status=ACTIVE_LISTED`: the security remains in the IDX listed universe.
- `trading_status=SUSPENDED`: trading is temporarily halted; this does not itself erase master membership.
- Daily screen eligibility is determined separately by Shared OHLCV Policy A: exact-date candle and positive volume.

The admission gate therefore builds the ordinary-share master allowlist from verified class plus active listing status, and records suspended members separately.
