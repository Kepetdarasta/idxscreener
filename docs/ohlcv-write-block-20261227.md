# OHLCV writer safety gate — 2026-12-27

## Decision

The legacy Yahoo Finance OHLCV persistence path is now deliberately blocked in the integration branch until the canonical source contract is approved and implemented.

This is a code-level fail-closed safeguard. It prevents another unverified Yahoo batch from being persisted into `daily_ohlcv` while the following remain unresolved:
- the Yahoo IDX price-adjustment behavior versus the already persisted history;
- the Yahoo IDX volume unit and its relation to the official BEI shares/lot convention;
- row-level provider and retrieval provenance;
- the distinction between official traded value/frequency, estimated values, and unavailable fields.

## Code changes

- `etl_pipeline.fetch_and_save_ohlcv()` now raises an explicit `OHLCV WRITE BLOCKED` error before importing/calling yfinance or opening a database cursor.
- `tests/test_etl_staging_guard.py` now verifies that the legacy writer fails closed and does not open a database cursor.
- `schema_v2.sql` comments were corrected: volume unit is unverified; zero value/frequency may mean unavailable and must not be interpreted as no trading.

The SQL schema file was edited as source documentation only. It was **not executed** against Neon or any database. No migration or column comment update was applied to STAGING or Production.

## What remains usable

- Read-only Neon Preview OHLCV queries remain unchanged.
- The shared OHLCV normalization, Policy A zero-volume filtering, and read-only Data Health remain available.
- Historical rows are untouched.
- No historical volume conversion, price adjustment, value/frequency rewrite, or backfill was performed.
- Index (IHSG) fetch logic is separate and was not modified by this gate.

## Re-enable requirements

Do not remove this gate until all items are complete:
1. Authorized IDX or redistributor field dictionary and permitted-use terms are reviewed.
2. A multi-date, multi-ticker official sample is captured with source date and checksum, including corporate-action examples.
3. Price adjustment and volume-unit policies are explicitly selected and validated.
4. Value/frequency are represented as official, estimated, unavailable, or unknown without conflating unavailable with zero.
5. An approved provenance model is implemented and tested through writer, repository, API, and UI.
6. A read-only reconciliation report and migration/backfill dry run are reviewed.
7. The owner separately approves a STAGING-only migration/backfill and writer reactivation.

## Safety boundary

This change is limited to the integration branch and tests. It does not connect to Neon, execute ETL, write to a database, change credentials, resume scheduled workflows, deploy Production, or merge PR #4.
