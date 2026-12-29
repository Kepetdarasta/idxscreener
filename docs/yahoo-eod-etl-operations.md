# Yahoo Finance EOD ETL operations

## Schedule
- Vercel Cron path: `/api/etl/yahoo-eod`
- Schedule: `0 11 * * 1-5` UTC = **18:00 WIB, Monday-Friday**.
- The project is on Vercel Hobby, so the cron is deliberately one invocation per day. That invocation processes the complete active ordinary-share universe in one run.
- Weekends are not scheduled. Indonesian market holidays may still trigger a no-new-candle run; no synthetic candles are created.

## Universe
- Source snapshot: 2026-12-19, 945 ordinary-share candidates.
- Master import is evidence-reviewed and upserted; no existing stock rows are deleted.
- Board normalization: Main, Development, New Economy, Acceleration.
- "Pemantauan Khusus" is stored separately in `special_monitoring_status`, not as a listing board.
- Trading status remains UNKNOWN unless a separate public IDX trading-status source is verified.
- Two rows with missing board metadata remain in the master with NULL board; the board is not guessed.

## Yahoo data handling
- Daily mode requests a 10-calendar-day window for every verified ordinary share, making the upsert idempotent and allowing short retry/backfill overlap.
- One-time bootstrap mode requests two years of history in resumable batches of 50 tickers.
- OHLCV candles are validated before insert: positive OHLC, coherent high/low range, nonnegative integer volume, unique ticker/date.
- Zero-volume candles are retained (Policy A); they are not considered active sessions by the screening eligibility policy.
- Yahoo volume is stored in **shares**, not lots. Public IDX Stock Summary and Yahoo history matched exactly for AADI, AALI and ACES on 2026-11-20; evidence is in `data/validation/yahoo_volume_unit_validation_20261229.csv`.
- Yahoo price adjustment remains `unknown`: `auto_adjust=False` prevents yfinance's automatic scaling but does not prove Yahoo's historical corporate-action normalization. No adjusted/raw series are silently mixed.
- Yahoo does not provide verified transaction value or transaction frequency in this pipeline. New rows use 0 with `value_source` and `frequency_source` set to `not_available_from_yahoo`; existing legacy values are preserved and labelled `legacy_unverified`.
- No missing ticker is removed from the stock master. No Yahoo candle is synthesized.

## Staging validation snapshot (2026-12-29)
- Stock master: 945 / 945 verified ordinary shares.
- Yahoo OHLCV coverage: 917 tickers, 429,472 rows, 2024-12-30 through 2026-12-29.
- 28 tickers returned no Yahoo candles in the two-year lookback; see `data/validation/yahoo_coverage_gaps_20261229.csv`. They remain in the master.
- Zero-volume rows retained: 29,215.
- Null/negative volume rows: 0.
- Structurally invalid OHLC rows persisted: 0.
- Duplicate ticker/date rows: 0.
- The bootstrap and daily route completed for all 945 requests with no request failures. Invalid Yahoo candle rows were skipped and counted in ETL logs.

## Environment and least privilege
- Preview uses `STAGING_ETL_DATABASE_URL`, pinned to the STAGING Neon host and role `idxscreener_staging_writer`.
- Production uses `PRODUCTION_ETL_DATABASE_URL`, pinned to `PRODUCTION_ETL_ALLOWED_HOST` and role `idxscreener_production_writer`.
- Writer roles may SELECT generally and INSERT/UPDATE only on `stocks`, `daily_ohlcv`, `etl_log`, and `etl_job_state`; they have no DELETE or DDL privileges.
- `DATABASE_URL` is never used by this ETL route.
- `CRON_SECRET` authorizes scheduled calls. Bootstrap is separately gated by `IDX_ETL_ALLOW_BOOTSTRAP` in Production and must be disabled after the initial import.
- Migrations `sql/006_universe_yahoo_provenance.sql` and `sql/007_yahoo_eod_scheduler.sql` are additive.

## Rollout
1. Complete and verify the staging bootstrap and daily run.
2. Apply the two additive migrations to Production.
3. Create the dedicated Production writer role and set only the Production ETL environment variables.
4. Import the 945-stock master and run the two-year Production bootstrap.
5. Disable the Production bootstrap gate and confirm the Production cron is configured for 18:00 WIB.

## Data Freshness Monitor
- The web dashboard reads `etl_log` and `etl_job_state` using the dashboard's read-only role; it never invokes the ETL route.
- STAGING preview's `hybrid_preview_ro` role has SELECT-only access to these two monitoring tables.
- Before 20:00 WIB, candles dated today are labelled provisional (`CURRENT_SESSION_UNCONFIRMED`), not future data. This gives the 18:00 WIB EOD cron time to finish.
- From 20:00 WIB on a reviewed IDX trading day, today's date becomes the expected EOD session.
- No-history tickers, zero-volume candles, missing expected-date candles, invalid OHLC, and actual future-dated candles remain distinct statuses.
- Batch warnings (invalid Yahoo rows skipped and tickers returning no Yahoo history) are shown separately from request failures.
