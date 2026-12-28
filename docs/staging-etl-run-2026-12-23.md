# Manual Neon STAGING ETL validation — 2026-12-23

## Scope and safety

- Target branch: `preview/integration/production-candidate-20261227` (`br-falling-dream-aojvu13q`) in Neon project `idxscreener`.
- Database: `neondb`.
- Writer role: `hybrid_staging_etl`, scoped to read/write access in the `public` schema.
- Read role: `hybrid_preview_ro`; strategy reads were independently validated as read-only.
- Execution date: `2026-12-23`, checked against the reviewed IDX exchange calendar.
- Execution used a temporary Vercel sandbox with explicit STAGING-only environment variables. No Production branch, Production secret, scheduled ETL, or production deployment was used.
- No credentials or connection strings are recorded in this document. The temporary writer role was deleted after verification, and the temporary runner was stopped.

## Preflight

- `IDX_ETL_TARGET=STAGING` required.
- Writer URL pinned to the exact pooled endpoint of the selected STAGING branch and role `hybrid_staging_etl`.
- Reader URL pinned to the same STAGING branch and role `hybrid_preview_ro`.
- Runtime identity verified: database `neondb`, user `hybrid_staging_etl`.
- Existing active master validated: 45 of 45 requested LQ45 tickers present. Master rows were not inserted, updated, or deleted.

## Results

### Wyckoff / ADMD pipeline

- Status: `success`.
- OHLCV rows upserted for the requested session: 45.
- Positive-volume bars: 44.
- Zero-volume bars: 1 (`PTPP`); retained in raw history per Policy A.
- Screening results: 4 rows.
- Phase transitions: 2 (ASII and TOWR).
- IHSG history: 130 dated rows processed by idempotent upsert.

### Swing pipeline

- Status: `partial`, not a full failure.
- Eligible stocks for the exact date with positive volume: 44.
- Swing signal rows saved: 15.
- `PTPP` was excluded because its exact-date volume was zero.
- Full `swing_trades` tracker recomputation was deliberately skipped: the available history was only about 102–103 sessions per stock, below the configured 400-session minimum, and PTPP had no eligible exact-date bar. Existing tracker data was preserved (487 rows remained).

## Independent post-run verification

Read-only verification using `hybrid_preview_ro` confirmed:

- Active stocks: 45.
- OHLCV rows on 2026-12-23: 45 across 45 distinct stocks.
- Positive-volume rows: 44; zero-volume rows: 1.
- Latest OHLCV date: 2026-12-23.
- Wyckoff screening rows: 4.
- Swing signal rows: 15.
- Zero-volume PTPP produced no Wyckoff or swing signals.
- No swing signal was stored for a stock without a positive-volume bar on the target date.
- ETL log records: `full_pipeline=success`; `swing_signals=partial` with the expected tracker-gate explanation.

The Preview Data Freshness page was also fetched after the run and displayed target/latest date 2026-12-23, 44 FRESH, 1 ZERO_VOLUME, 0 MISSING_EXPECTED_DATE, 0 NO_HISTORY, 0 INVALID_BAR, and 0 FUTURE_DATA.

## Test note

After aligning the ETL staging identity fixtures with the new branch-specific writer role, `pytest -q tests/` passed: 222 tests. The repository-root legacy `test_connection.py` is not included in that test command because it expects a separate `DATABASE_URL` at collection time.

## Remaining limitations

- This validates the existing 45-stock STAGING universe only; it does not establish full-BEI universe readiness.
- The swing position tracker remains intentionally unchanged until sufficient history is available.
- The manual ETL workflow's GitHub Actions secret `STAGING_DATABASE_URL` is separate from Vercel environment variables. This run did not depend on or modify GitHub secrets; it used an isolated temporary runner.
- Scheduled ETL remains paused. Production remains untouched.
