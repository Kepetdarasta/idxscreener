# Shared OHLCV and Neon STAGING Integration Audit — 2026-12-16

## Scope and safety

This review combines the successful read-only Neon STAGING metadata artifact from GitHub Actions run `49837693456` with source inspection on `chore/staging-schema-audit-workflow`.

- Database identity verified by workflow: `neondb`.
- Transaction setting verified: `default_transaction_read_only=on`.
- No table rows, secrets, or credentials were exported in the schema report.
- No ETL was executed, no database writes or migrations were performed, and no production resource was accessed.

## Validation

- Application CI run `49837715398`: both jobs successful (Python compile + full unit suite + 944-candidate read-only import-plan dry run; ESLint + TypeScript + Next.js production build).
- STAGING Schema Metadata Audit run `49837693456`: both jobs successful (schema metadata + aggregate reconciliation; Shared OHLCV Policy A tests).
- Artifact: `idxscreener-staging-schema-metadata-155`, generated 2026-12-16 15:49 UTC.

## STAGING snapshot

The database contains eight public base tables:

| Table | Purpose inferred from schema/source |
|---|---|
| `stocks` | Stock master; PK `stock_code`; fields include name, sector, subsector, active flag, board, liquidity fields |
| `daily_ohlcv` | Daily bars; unique key `(stock_code, trade_date)`; FK to `stocks` |
| `market_index` | Index close series |
| `screening_results` | ADMD/Wyckoff screening results; unique `(stock_code, screen_date)` |
| `phase_history` | Wyckoff phase history; partial unique index allows one active phase per stock |
| `swing_signals` | Swing signals; unique `(stock_code, signal_date, signal_type)` |
| `swing_trades` | Recomputed swing position tracker |
| `etl_log` | ETL execution log |

Important `daily_ohlcv` columns are `stock_code`, `trade_date`, OHLC numeric prices, `volume` bigint, `value` bigint, `frequency` integer, and `created_at`. The unique index `uq_ohlcv_stock_date` supports idempotent upsert by stock/date. A stock FK means OHLCV cannot be stored for a code absent from `stocks`.

The audit found 8 public tables, 2 views, no materialized views, no public RLS-enabled tables, and no public RLS policies. This is a security/configuration observation for later review, not authorization to change access settings.

## Aggregate data and universe reconciliation

Read-only audit snapshot:

- `stocks`: 45 rows, all active; 45 distinct codes; 45 rows have OHLCV.
- `board`: unavailable on all 45 rows.
- `daily_ohlcv`: 4,359 rows; 45 distinct stock codes; first trade date 2026-06-22; latest trade date 2026-12-11.
- Baseline file `idx_universe_codes_20261213.csv`: 944 distinct candidate codes.
- 45 baseline codes are present in the master; 899 baseline codes are absent from the master and have no OHLCV.
- No duplicate master-code rows were reported; no OHLCV codes outside the baseline were reported.

These are snapshot results only. The baseline is a candidate code list, not proof that every code is an ordinary share or currently listed. The 899 absent codes must not be mass-imported without the issuer-specific admission evidence already required by the ordinary-share gate.

## Current data-flow architecture

### Strategy fetch path

`src/data/ohlcv_repository.py` is currently a side-effect-free normalization and eligibility layer. `fetch_shared_ohlcv()` delegates transport/cache to `src.data_fetcher.yfinance_fetcher.fetch_ohlcv`, then normalizes the returned DataFrames. It is not a persistent repository and does not read from or write to `daily_ohlcv`.

ADMD (`src/signals/screener.py`), Swing (`src/swing/swing_screener.py`), and the swing trend tracker (`etl_swing.py`) use this shared fetch boundary. Policy A remains enforced: raw zero-volume bars can be retained during normalization, but indicator histories exclude them; a ticker is eligible only when it has a valid positive-volume bar exactly on the screening date.

### Persistent ETL path

The legacy `etl_pipeline.py::fetch_and_save_ohlcv` still performs a direct `yfinance.download` call and writes to `daily_ohlcv` using `ON CONFLICT (stock_code, trade_date)`. It writes `value=0` and `frequency=0`, because those fields are not supplied by the current Yahoo fetch path. It commits after the upsert.

`etl_swing.py` writes `swing_signals` by deleting all rows for a date and inserting that date's results, then commits. Its tracker writer deletes all `swing_trades` rows and fully replaces them, then commits. These are independent persistence paths and must be assessed for transaction safety before refactoring.

### ETL execution gate

Both ETL pipelines call `sync_stocks(conn, tickers)` before their data work. That function deliberately raises an error and performs no SQL until a verified ordinary-share master import and separately reviewed STAGING writer are available. Therefore the normal ETL pipelines are currently fail-closed before OHLCV/signal persistence. Do not remove this guard as a workaround.

## Risks and design gaps

1. Strategy calculations fetch Yahoo data directly, while the dashboard and persistent database consumers can read `daily_ohlcv`. Their inputs may differ in date coverage, source values, cache freshness, and zero-volume handling.
2. The shared repository does not yet define a persistent read/write contract, source provenance, ingestion timestamps per source, freshness metadata, retry/error classification, or cache TTL policy.
3. Legacy OHLCV ETL writes zero for `value` and `frequency`; downstream consumers must not interpret those placeholders as measured turnover/frequency.
4. `daily_ohlcv` has a required FK to `stocks`, so the verified master-admission process is a prerequisite for complete-universe ingestion.
5. Current STAGING master is only 45 rows and all board values are missing. This is not ready to represent the agreed full ordinary-share universe.
6. The schema report shows RLS disabled and no policies for the public tables. Review intended exposure and role grants separately before broadening app access; no change was made here.

## Recommended next sequence (design/audit only)

1. Keep the ordinary-share admission gate closed. Prepare a per-code evidence and quarantine reconciliation for the 899 absent candidates; do not import them based only on the baseline CSV.
2. Define the canonical OHLCV contract around the existing `daily_ohlcv` schema and `(stock_code, trade_date)` key, explicitly distinguishing raw source bars from indicator-eligible sessions.
3. Audit every reader of `daily_ohlcv` and every writer to it, including API routes, views, dashboard pages, backtests, and scripts. Classify each as DB-backed or provider-backed and document freshness expectations.
4. Design a source adapter + normalization + validation + persistent writer boundary. Include provenance and measured-vs-unavailable fields; do not silently store Yahoo placeholders as exchange value/frequency.
5. Add offline unit/integration tests and a dry-run import plan. Only after review should a separate explicit approval be requested for any STAGING write test.
6. Keep production untouched and keep PRs draft/unmerged until the admission evidence, schema contract, and validation are reviewed.

## Decision

Shared strategy fetching is consolidated at the Python boundary and Policy A tests now pass. Persistent OHLCV integration is **not complete**. The safe next task is a complete consumer/writer inventory and a design proposal; no database migration or ETL activation is justified yet.
