# IDX Screener — Public-Data Production Readiness Plan

**Date:** 2026-12-28  
**Branch:** `integration/production-candidate-20261227`  
**Purpose:** Shortest safe route to Production under the binding public-data-only policy.

## Non-negotiable constraints

- Publicly accessible data only; no purchases, subscriptions, licenses, special credentials, or outreach to institutions/vendors.
- Public access is not automatically permission for unrestricted reuse. Follow published terms and access controls; no bypassing authentication, paywalls, or rate limits.
- No Production database writes, migrations, ETL activation, PR merge, or Production deployment without separate explicit owner approval.
- Policy A remains: retain zero-volume bars as history, exclude them from active indicator sessions; daily screen eligibility requires an exact-date positive-volume candle.
- Full ordinary-share universe remains the intended scope. Unknown instrument class or listing status fails closed.

## Verified baseline

- Integration PR #4 is open, Draft, unmerged, and 65 commits ahead of `main`; no commits behind at this checkpoint.
- Latest integration head: `1651bf2f521fa7be4ecf9b33c10f99d7d260c1b4`.
- Application CI run `52196910367` passed both jobs: Python compile/unit tests and Next.js lint/type-check/production build.
- Vercel Preview for that exact head is READY: `https://idxscreener-n3d9f6p91-kepet.vercel.app`.
- Existing read-only Preview data coverage is 45 stocks only. It is not full IDX coverage.
- The 945-code candidate inventory is not an approved ordinary-share allowlist; all unresolved instrument classes remain review-required.
- Yahoo OHLCV persistence remains blocked because adjustment mode, volume units, and value/frequency provenance are not sufficiently validated.
- Scheduled ETL remains paused. No recent DB write is authorized by this plan.

## Fastest responsible release sequence

### Gate 1 — Freeze the public-source inventory

For each currently used source, record the public URL, retrieval method, retrieval timestamp, published terms, attribution rules, field definitions, units, date semantics, update cadence, history depth, and failure behavior. Use only sources accessible without special access. Mark uncertain reuse rights or field semantics explicitly; do not infer them.

### Gate 2 — Resolve universe admission from public evidence

- Reconcile public IDX Daftar Saham snapshots and public Stock Summary exports as separate dated datasets.
- Use public issuer disclosures only as supporting evidence where they explicitly establish instrument class; do not infer ordinary-share class from ticker, issuer name, ISIN, board, or KSEI directory membership.
- Keep listing status, trading/suspension state, board, special notation, and instrument class as separate attributes.
- Produce a reproducible per-ticker evidence report and an approved ordinary-share allowlist.
- Do not expand the Preview master from 45 to the 945 candidate list until this report is complete and a separate STAGING import approval is given.

### Gate 3 — Validate public OHLCV before any persistence

- Prefer a publicly downloadable official IDX Stock Summary workbook if it is accessible under published public terms; use it as a dated source fixture first.
- Compare multiple dates and tickers against current stored history. Confirm adjusted/unadjusted price semantics, volume units, corporate-action handling, and whether value/frequency are official, estimated, or unavailable.
- Preserve source URL, source date, retrieval time, raw-file checksum, and field-level provenance.
- Keep the Yahoo writer fail-closed until the public-source contract and offline reconciliation tests pass.
- Do not rewrite history, migrate schema, backfill, or run ETL without separate STAGING approval.

### Gate 4 — Ship an honest, stable MVP

- Keep existing working technical screening, stock detail, Kombinasi, and Data Health capabilities only where their inputs pass validation.
- Show per-module coverage and freshness. Never render missing foreign flow, broker data, fundamentals, or valuation as zero or as a complete analysis.
- Mark unsupported modules as unavailable from current public sources instead of displaying empty charts that imply no activity.
- Clearly disclose the current 45-stock Preview coverage until the full universe gate is complete.
- Validate read-only behavior, empty/partial/stale states, route smoke tests, error handling, and rollback readiness.

### Gate 5 — Release authorization

After all required gates are evidenced, present a concise release report with exact code SHA, CI result, Preview URL, DB target/role, universe count, source coverage, known limitations, and rollback plan. Wait for explicit owner approval before PR merge, Production deployment, Production DB changes, or ETL schedule activation.

## Work order from this checkpoint

1. Retire all superseded paid-feed procurement instructions so they cannot be mistaken for active tasks.
2. Audit and label the current app's feature availability against the public-only policy.
3. Finish public-source universe and OHLCV validation offline.
4. Re-run full CI and Preview smoke checks after any code change.
5. Request release approval only when the evidence gates are actually met.

## Explicit non-goals

No paid IDX products, data vendors, private broker APIs, special access, email/call outreach, paid samples, or credentials. No automatic master expansion, no speculative ordinary-share classification, no production writes, no ETL resumption, no PR merge, and no Production promotion.


## Public Stock Summary foreign-flow lead (2026-12-28)

The official public IDX Stock Summary page exposes per-stock `Foreign Buy` and `Foreign Sell` columns and a public Download control. Existing offline workbook parsing already preserves these numeric fields and their raw source labels. A focused assessment was added at `docs/public-stock-summary-foreign-flow-assessment-20261228.md`.

This is a candidate for a limited public-data Foreign Flow feature, not yet an accepted data contract:
- Historical workbook availability must be demonstrated from public downloads.
- Units and market scope must be validated before any net-flow formula.
- Foreign Buy/Sell must remain separate raw observations until definitions are evidenced.
- These fields do not constitute Broker Summary and do not establish beneficial ownership.
