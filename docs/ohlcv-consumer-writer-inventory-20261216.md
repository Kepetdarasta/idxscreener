# OHLCV Consumer and Writer Inventory — 2026-12-16

Branch: `chore/staging-schema-audit-workflow`

## Purpose

Inventory repository paths that obtain, persist, or read OHLCV and closely related market tables before designing a persistent shared repository. This is a source-code audit only.

## Confirmed consumers

| Component | Input source | Tables read | Notes |
|---|---|---|---|
| `src/signals/screener.py` | Yahoo via `fetch_shared_ohlcv` | None | ADMD strategy computes directly from provider DataFrames; Policy A exact-date/positive-volume eligibility. |
| `src/swing/swing_screener.py` | Yahoo via `fetch_shared_ohlcv` | None | Swing MA/MACD history; has an additional local LRU cache. Policy A applied by `get_eligible_bars`. |
| `etl_swing.py::update_trend_tracker` | Yahoo via `fetch_shared_ohlcv` | None | Long-history tracker; exact-date eligibility applied. |
| `backtest_admd.py` | Direct `fetch_ohlcv` provider import | None | Bypasses the shared repository; calls fetcher directly with `use_cache=False`. |
| `src/dashboard/db.py::get_ohlcv` | Neon database | `daily_ohlcv` | Reads persisted daily bars for Streamlit charts and phase context. |
| `src/dashboard/app.py` | Through dashboard DB helper | `daily_ohlcv` | Calls `db.get_ohlcv` for selected stock history. |
| `web/lib/data.ts` | Neon database | `daily_ohlcv`, `market_index`, `stocks`, `screening_results` | Powers Next.js home/stock data. Daily market overview queries last 14 calendar days; stock detail reads up to 160 bars. |
| `src/dashboard/db.py` | Neon database | `screening_results`, `stocks`, `daily_ohlcv`, `phase_history` | Dashboard reads latest screening and phase context. |
| `src/dashboard/db_swing.py` | Neon database | `swing_signals`, `stocks` | Reads swing signal table. |
| `web/lib/swing.ts` | Neon database | `swing_trades`, `stocks` | Reads tracked swing positions; returns null when table/migration is unavailable. |

## Confirmed writers

| Component | Target table(s) | Write pattern | Risk / observation |
|---|---|---|---|
| `etl_pipeline.py::fetch_and_save_ohlcv` | `daily_ohlcv` | Multi-row upsert on `(stock_code, trade_date)`; commits | Direct Yahoo transport; currently sets `value=0` and `frequency=0` placeholders. |
| `etl_pipeline.py::run_screener_and_save` | `screening_results` | Upsert on `(stock_code, screen_date)`; commits | Reads strategy results from provider data, then persists derived signals. |
| `etl_pipeline.py::update_phase_history` | `phase_history` | Select active phase, update/insert, commits | State transition writer; needs transaction-level tests. |
| `etl_pipeline.py::fetch_and_save_index` | `market_index` | Upsert on `(index_code, trade_date)`; commits | Separate Yahoo index transport. |
| `etl_pipeline.py::log_etl_run` | `etl_log` | Insert and commit | Operational audit trail. |
| `etl_swing.py::save_swing_signals` | `swing_signals` | Delete date then insert replacement; commits | Atomicity depends on connection transaction behavior; no persistent shared OHLCV use. |
| `etl_swing.py::save_swing_trades` | `swing_trades` | Delete all then insert full replacement; commits | Full-table replacement; should be protected by transaction and concurrency design. |

## Execution gates

Both ETL entry points obtain a guarded STAGING connection and call `sync_stocks(conn, tickers)` before any ETL writes. `sync_stocks` currently raises an exception and performs no SQL because a ticker list is not proof of ordinary-share class or current listing status. This is an intentional fail-closed control. Do not remove or bypass it.

The database has a foreign key from `daily_ohlcv.stock_code` to `stocks.stock_code`, so admitting verified stock-master records is a prerequisite for inserting bars for those codes.

## Gaps and inconsistencies

1. **Provider/DB split:** strategy signals use Yahoo DataFrames, while dashboards read Neon `daily_ohlcv`. Strategy and UI can therefore show different dates or prices.
2. **Backtest bypass:** `backtest_admd.py` imports `fetch_ohlcv` directly rather than the shared boundary.
3. **Independent cache layers:** shared Yahoo fetcher cache plus Swing's `lru_cache` can produce different freshness semantics. Cache invalidation is not unified.
4. **Placeholder fields:** legacy OHLCV writer stores zero for value/frequency, although schema comments describe measured transaction value/frequency. Zero currently conflates unavailable with true zero.
5. **Policy A parity:** strategy fetch paths enforce positive-volume exact-date eligibility, but database readers are raw history readers. That is acceptable for charting only if UI labels raw zero-volume bars and does not use them for indicators.
6. **Full-table swing replacement:** `swing_trades` deletion/replacement needs atomicity/concurrency review before operational use.
7. **No provider provenance:** `daily_ohlcv` has no explicit source, source symbol, fetch timestamp, or validation status fields in the current schema.
8. **Current universe gate:** master coverage remains insufficient for the full candidate universe; no OHLCV writer should be activated for unadmitted codes.

## Recommended target contract (proposal only)

Separate the pipeline into four explicit layers:

1. **Source adapter:** obtains raw bars and source metadata. Yahoo remains a replaceable adapter, not a domain contract.
2. **Normalizer/validator:** normalizes dates, prices, volume units, duplicates, and missing values; preserves raw zero-volume rows; rejects invalid price rows from indicator views.
3. **Persistent repository:** owns parameterized read/upsert behavior for `daily_ohlcv`, with idempotency on `(stock_code, trade_date)`; records provenance where schema permits. No write should occur until separately approved.
4. **Eligibility/indicator view:** derives Policy A active sessions and requires an exact screening-date positive-volume bar. Raw persisted history remains intact.

### Critical semantic decision

Do not map unavailable `value` or `frequency` to numeric zero. Until an approved source provides these metrics, they must remain NULL (if schema permits) or be explicitly represented as unavailable in a documented source-quality layer. Do not silently change the existing schema as part of this audit.

## Next implementation sequence

1. Audit all SQL reads and writes, including API routes, Streamlit dashboards, Next.js queries, backtests, and scheduled jobs.
2. Agree on volume units: the schema comment says volume is in lots (1 lot = 100 shares), while source adapter normalization and any alternate providers must be checked for unit consistency.
3. Specify provenance and freshness contract, including how provider market dates are compared with exchange calendar dates.
4. Add unit tests for normalization, date/timezone handling, duplicate bars, zero-volume retention, NULL value/frequency, idempotent upsert SQL construction, and failed transaction rollback.
5. Only after review, request explicit approval for a read-only or isolated STAGING integration test. No production changes.

## Status

Consumer/writer inventory is now documented. Strategy-side shared fetching and Policy A tests pass, but a canonical persistent OHLCV repository is **not yet implemented**. This audit performed no database writes, no ETL, no migrations, and no production actions.
