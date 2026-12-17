# Dashboard–Strategy Market Data Alignment Audit

Date: 2026-12-17
Branch: `chore/staging-schema-audit-workflow`
Audited commit: `f692d626b62fe2f67c4c875dfb0042c5ec08cec4`

## Scope and safety

This is a source-code and previously completed read-only STAGING schema audit. No database query, ETL execution, migration, database write, production access, or pull-request merge was performed for this review.

## Findings

### 1. Market-data paths are not yet a single source of truth

| Consumer | Current path | Data source / storage |
|---|---|---|
| ADMD screener | `fetch_canonical_ohlcv()` → `fetch_shared_ohlcv()` → `fetch_ohlcv()` | Yahoo Finance adapter; in-memory normalized batch |
| Swing screener | Same canonical fetch boundary | Yahoo Finance adapter; in-memory normalized batch |
| ADMD backtest | Same canonical fetch boundary | Yahoo Finance adapter; in-memory normalized batch |
| Swing trend tracker | `fetch_shared_ohlcv()` | Yahoo Finance adapter; in-memory |
| Web dashboard | `web/lib/data.ts` → Neon SQL | Reads `stocks`, `daily_ohlcv`, `screening_results`, `phase_history`, `market_index`, and `v_screening_latest` |
| Streamlit dashboard | `src/dashboard/db.py`, `db_swing.py` | Reads Neon through SQLAlchemy / psycopg2 |
| ETL writer | `etl_pipeline.py`, `etl_swing.py` | Yahoo Finance fetch paths plus Neon writes |

The canonical OHLCV repository currently centralizes normalization and strategy fetch calls, but it is not a persistent repository and does not read the canonical bars from Neon. The web dashboard reads persisted Neon OHLCV. Consequently, the strategy and dashboard may analyze different snapshots, dates, or adjusted-price histories.

### 2. Web dashboard queries

- `web/lib/db.ts` creates a Neon client from `process.env.DATABASE_URL`. Its comment says the credential should be a read-only role, but that property is not enforced by application code; the deployed Vercel environment must be configured with a read-only STAGING credential.
- `getStockRows()` combines active master stocks with `v_screening_latest` and recent close changes from `daily_ohlcv`.
- `latestChanges()` limits rows to the last 14 calendar days but does not apply Policy A's positive-volume condition. A zero-volume latest row can therefore affect the displayed latest close/change.
- `getStockDetail()` reads persisted OHLCV rows and the latest screening result. It marks a signal fresh only when the signal date equals the latest OHLCV date, but does not independently require the latest OHLCV row to have positive volume.
- OHLCV chart history includes zero-volume rows. This can be valid for raw-history display under Policy A, but indicator calculations must exclude those rows.
- `getIndexSeries()` silently returns an empty series if the optional market-index table/query is unavailable.

### 3. Streamlit dashboard queries

- `src/dashboard/db.py` reads Neon tables/views including `v_screening_latest`, `v_active_phases`, `daily_ohlcv`, and `etl_log`.
- Its foreign-flow query references `foreign_flow`, while the completed STAGING metadata audit did not find that table among the eight public base tables. The feature catches query errors and returns an empty DataFrame, so the absence is masked as an optional empty feature.
- `src/dashboard/db_swing.py` separately reads `swing_signals`.
- These modules use `DATABASE_URL` from Streamlit secrets/environment; deployment configuration must be checked independently from Vercel Preview.

### 4. ETL and writer paths remain separate

- `etl_pipeline.py` fetches OHLCV and writes `daily_ohlcv`, then writes screening results, phase history, and ETL logs.
- `etl_swing.py` writes `swing_signals` and recomputes `swing_trades`.
- Both pipelines still rely on the protected stock-master synchronization gate. That gate must not be removed until ordinary-share and listing-status evidence is available per ticker.
- This review does not authorize running either ETL pipeline or changing any database rows.

### 5. Policy A implications

Policy A remains:
- Preserve raw candles, including zero-volume candles, in history.
- Exclude zero-volume rows from indicator sessions.
- A ticker is eligible for a screening date only when it has a valid candle on that exact date and volume > 0.

The strategy repository implements these rules through `get_eligible_bars()`. The web dashboard's recent-change and signal-freshness display logic does not yet consistently apply the same eligibility rule. Raw chart history may still show zero-volume rows, clearly distinguished from eligible indicator sessions.

## Recommended implementation sequence

1. **Read-only contract first:** define a common data contract for OHLCV retrieval, date cutoffs, price-adjustment policy, volume units, provenance, and Policy A eligibility.
2. **Neon reader adapter:** add an explicitly read-only adapter for persisted `daily_ohlcv` data. Keep Yahoo as a separately identified source adapter; do not silently substitute one for the other.
3. **Consumer choice made explicit:** strategy, backtest, and dashboard must declare whether they use persisted Neon bars or Yahoo bars. Display source and as-of date so mismatches are visible.
4. **Dashboard Policy A alignment:** adjust recent close/change and signal-freshness logic to use the latest positive-volume eligible bar for screening status, while preserving zero-volume raw history for audit/chart display.
5. **Schema compatibility checks:** verify views and columns used by both dashboards against the known STAGING schema before relying on them. Treat missing optional data (such as foreign flow) as unavailable, not as zero.
6. **Only after review and explicit authorization:** plan any data migration, ETL write-path consolidation, or database changes. None are included in this audit.

## Decision

Do not call the system's OHLCV layer a complete single source of truth yet. The strategy fetch boundary is consolidated, but persistent Neon storage, Yahoo retrieval, ETL writers, and dashboard readers remain distinct paths. The next safe coding increment should be a read-only Neon OHLCV adapter plus tests, followed by a separately reviewed dashboard Policy A alignment.
