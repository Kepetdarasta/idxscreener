# Shared OHLCV Repository integration audit — 2026-12-16

## Scope

This change introduces a canonical read/fetch boundary for strategy modules. It does not enable ETL writes, run data collection, alter a database, or change Production/Preview configuration.

## Implemented

- `src/data/ohlcv_repository.py` now exposes `fetch_shared_ohlcv`.
- The function delegates transport/cache to the existing `src.data_fetcher.yfinance_fetcher.fetch_ohlcv` and applies `normalize_bars` once at the shared boundary.
- ADMD `src/signals/screener.py` uses the shared boundary for both `run_all` and `run_single`.
- Swing `src/swing/swing_screener.py` uses the same boundary and preserves its configured 9-month history.
- Swing trend tracking in `etl_swing.py` uses the same boundary and preserves its configured 2-year history.
- Tests cover normalization at the shared boundary and Policy A preservation/eligibility for zero-volume bars.

## Behavior intentionally preserved

- ADMD and Swing detector functions and their parameters are unchanged.
- Yahoo Finance remains the current transport; this change centralizes the interface, not the market-data vendor.
- Existing fetcher cache remains the cache implementation.
- Raw zero-volume bars remain available after normalization.
- Indicator and screening views continue to exclude zero-volume sessions and require an exact-date positive-volume bar.
- No stock-master/listing-status inference is performed by the OHLCV repository.

## Remaining work / not yet integrated

1. The legacy `etl_pipeline.fetch_and_save_ohlcv` still contains its own direct yfinance transport and database persistence implementation. It must be audited separately before replacement with a shared fetch-and-store service.
2. Database reads in dashboard modules are separate from OHLCV fetching; they are presentation/query paths, not strategy input paths.
3. The shared repository currently normalizes in-memory DataFrames. It is not yet a persistent database repository and does not read from `daily_ohlcv`.
4. Source provenance, freshness metadata, retry/error classification, and cache freshness policies need a separate design before any production-like ingestion.
5. Authorized data-source and IDX licensing review remains a prerequisite before replacing Yahoo Finance or adding an IDX transport.

## Safety and deployment

- No ETL command was run.
- No Neon STAGING or Production database connection/write was made.
- No schema migration was run.
- No PR was merged.
- This work remains on `chore/staging-schema-audit-workflow`.

## Verification

Application CI was triggered for the latest integration commit. Record its final status in this document only after GitHub Actions reports completion. The earlier cancelled workflow runs for intermediate commits are not evidence of failure in the final commit.
