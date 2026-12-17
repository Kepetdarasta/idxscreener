# Canonical OHLCV source consolidation — STAGING only

Date: 2026-12-17  
Branch: `feature/hybrid-preview-foundation`

## Decision

For strategy evaluation, the persisted Neon STAGING table `public.daily_ohlcv` is the canonical OHLCV input. The web Preview dashboard already reads this table. ADMD and Swing ETL orchestration now read the same persisted rows after the ingestion step instead of independently downloading a second copy from Yahoo Finance.

Yahoo Finance remains an ingestion provider in `fetch_and_save_ohlcv()`; it is not the strategy reader after rows have been persisted. This keeps the distinction explicit:

1. **Ingress:** Yahoo daily bars are fetched and written to `daily_ohlcv` by the existing ETL writer (execution remains blocked pending separate authorization and the ordinary-share master gate).
2. **Canonical read:** ADMD and Swing strategy consumers read the persisted Neon STAGING rows through `fetch_neon_staging_ohlcv()`.
3. **Dashboard:** Next.js Preview reads `daily_ohlcv` from the same Neon branch via `DATABASE_URL`.
4. **Indicators:** `get_eligible_bars()` applies Policy A after the raw read. Zero-volume rows remain stored and auditable, but are excluded from indicator sessions and exact-date screening eligibility.

## Dedicated connection variables

The reader and writer must not share credentials.

| Variable | Purpose | Expected credential |
|---|---|---|
| `STAGING_DATABASE_URL` | ETL writer connection in `etl_pipeline.get_conn()`; only used for an explicitly selected STAGING target | Separate STAGING writer credential; no Production host |
| `STAGING_OHLCV_READONLY_DATABASE_URL` | Strategy reads of `daily_ohlcv` | `hybrid_preview_ro` |
| `DATABASE_URL` | Web Preview runtime | `hybrid_preview_ro` connection for the Preview Neon branch |

The read-only adapter requires all of the following before opening a connection:

- `IDX_ETL_TARGET=STAGING`
- `STAGING_OHLCV_READONLY_DATABASE_URL` exists
- URL scheme is PostgreSQL and hostname is a Neon endpoint
- Database name is `neondb`
- URL username is exactly `hybrid_preview_ro`
- A PostgreSQL session is started with `readonly=True`
- The server confirms `current_database() = neondb`, `current_user = hybrid_preview_ro`, and `transaction_read_only = on`

The reader never falls back to `DATABASE_URL` or `STAGING_DATABASE_URL`. A missing or invalid read-only URL is a hard error; it must not silently switch to Yahoo.

Both ETL orchestrators call `validate_staging_readonly_config()` before opening the writer connection. If the dedicated reader secret is missing or invalid, they stop before any ETL database operation. The secret is not currently configured through this code change; GitHub secrets were not created or altered.

## Consumer changes

- `src/signals/screener.py`: `run_all()` and `run_single()` can accept a caller-supplied canonical OHLCV mapping. The ADMD ETL orchestration supplies rows read from Neon STAGING after ingestion.
- `src/swing/swing_screener.py`: `load_history()` accepts an explicit source. The Swing ETL orchestration selects `neon_staging`.
- `etl_swing.py`: the position tracker now reads its history from the same Neon STAGING adapter.
- `web/lib/data.ts` and `web/app/data-health/page.tsx`: remain database readers; no direct Yahoo strategy fetch is introduced in the web runtime.
- `src/data/market_data_contract.py`: records provider, fetch time, price-adjustment state and volume-unit state. Neon-persisted rows currently remain `unknown` for price adjustment and volume unit; the schema comment alone is not sufficient evidence to label historical volume as lots or shares.
- `src/data/ohlcv_repository.py`: derives `return_1d`, `change_3d`, `change_5d`, `vol_avg20`, `vol_ratio`, and `high_5d` after Policy A filtering. These features are now built from raw OHLCV at the repository boundary, so the ADMD detectors receive the same feature columns whether the raw input came from Yahoo or Neon.
- `etl_swing.py`: no longer calls the legacy `sync_stocks()` blocker. It consumes the already-reviewed master via persisted `daily_ohlcv`; it does not create or upsert master records. The ETL-wide `sync_stocks()` blocker remains unchanged in `etl_pipeline.py`.

## Swing tracker history guard

`save_swing_trades()` performs a full-table replacement. A short source history must therefore never be allowed to replace the existing two-year tracker.

The tracker now requires **every requested ticker** to have an exact-date positive-volume bar and at least `SWING_TRACK_MIN_SESSIONS = 400` positive-volume sessions before it calls `save_swing_trades()`. A missing exact-date ticker or a short-history ticker causes the function to log a warning and leave the entire existing `swing_trades` table untouched.

The current inspected STAGING snapshot contains 4,447 OHLCV rows for 45 stocks, spanning 2026-06-22 through 2026-12-16. That is not sufficient evidence for the configured two-year tracker. PTPP also lacks a positive-volume bar on the latest global date. The coverage guard is therefore expected to stop a full tracker rebuild on this snapshot.

## Safety and execution status

- No ETL job was run as part of this change.
- No SQL write, migration, database role change, or table update was run.
- `sync_stocks()` remains deliberately blocked until the issuer-level ordinary-share admission gate and reviewed STAGING writer are integrated.
- No Production database or Production Vercel variable was accessed or changed.
- PR #3 remains Draft and unmerged.

## Remaining validation

1. Confirm the latest Python compile and unit-test workflow and the Next.js lint, type-check and build jobs.
2. Verify Preview Vercel deployment status for the latest commit.
3. Configure the separate GitHub Actions secret `STAGING_OHLCV_READONLY_DATABASE_URL` using the Preview Neon `hybrid_preview_ro` connection before any future strategy ETL test. It is not currently configured by this change; no secrets were added or changed.
4. Reconcile Yahoo ingress adjustment/volume semantics with Neon historical rows before trusting long-range ADMD/Swing backtests.
5. Collect or backfill sufficient OHLCV history on STAGING under a separately approved process before allowing a full `swing_trades` recomputation.
6. Only after the ordinary-share master gate and explicit write approval are satisfied, test the ETL writer against STAGING.
