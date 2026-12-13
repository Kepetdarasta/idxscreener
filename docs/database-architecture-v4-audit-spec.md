# IDX Screener — Database Architecture V4 Audit Specification

**Status:** Draft for technical review  
**Audit date:** 2026-12-13  
**Target environment:** Neon STAGING only  
**Repository:** `Kepetdarasta/idxscreener`  
**Working branch:** `chore/staging-schema-audit-workflow`

> This document records an audit baseline and a proposed architecture. It is not a migration, does not authorize database writes, and must not be applied to production.

## 1. Scope and safety boundaries

The audit covers the available STAGING schema metadata artifact and selected application/ETL files in the repository. The successful metadata workflow verified database `neondb` in read-only mode and uploaded artifact `idxscreener-staging-schema-metadata-3` (3,132 bytes; run ID `49048738245`).

The metadata report describes public base tables, columns, constraints, and indexes. It does **not** establish the complete database definition: views, materialized views, triggers, functions, sequences, policies/RLS, grants, extensions, and all dependencies have not yet been inventoried.

Safety rules:
- STAGING only for all future inspection and validation.
- No production database access or writes.
- No merge to `main`.
- No migrations or destructive SQL until separately reviewed and explicitly approved.
- Do not store row-level financial/trading data, credentials, or connection strings in this document or public repository.
- Public schema metadata is limited to structural names/types/definitions; review before publishing any additional metadata.

## 2. Confirmed baseline

### 2.1 STAGING metadata snapshot

The downloaded metadata artifact was reported to contain:
- 8 public base tables and 91 columns.
- 71 constraints: 8 primary keys, 5 foreign keys, 3 unique constraints, and 55 check/not-null constraints.
- 29 indexes.

Tables observed:
- `stocks`
- `daily_ohlcv`
- `market_index`
- `etl_log`
- `screening_results`
- `phase_history`
- `swing_signals`
- `swing_trades`

The snapshot includes `stocks.board`, `stocks.is_liquid`, and `stocks.liquidity_rank`. These were not found in the checked-in `schema_v2.sql` file inspected during this audit.

### 2.2 Application/code observations

The following observations are based on the files inspected in the repository, not on assumptions about uninspected code:

| Area | Observed implementation | Audit implication |
|---|---|---|
| Default universe | `config.py` defines `DEFAULT_UNIVERSE = LQ45`; `run_screening.py` defaults `--universe` to `lq45`; `etl_pipeline.py` uses `cfg.DEFAULT_UNIVERSE` when tickers are omitted | Conflicts with the agreed full ordinary-share universe |
| Master sync | `sync_stocks()` upserts only the ticker list passed to it; names/sectors come from `data/universe/stocks_master.csv` | Does not itself discover the full IDX universe or safely reconcile delistings/suspensions |
| OHLCV ingestion | `fetch_and_save_ohlcv()` inserts daily OHLCV and updates conflicts; volume is stored | Zero-volume rows can be retained, consistent with storage policy |
| ADMD fetch | `src/signals/screener.py` calls the Yahoo fetcher separately and applies `truncate_ohlcv()` for optional as-of date | Shared, date-validated repository is not yet established across ETL and screeners |
| Swing date gate | `src/swing/swing_screener.py` filters to stocks whose last bar exactly matches `as_of_date` | Swing path has a stricter date check than the inspected ADMD path |
| Indicators | `src/data_fetcher/yfinance_fetcher.py` derives indicators from the OHLCV frame, including rows with zero volume | Zero-volume sessions may influence indicator windows unless explicitly filtered for indicator calculations |
| ADMD inputs | `src/signals/screener.py` describes itself as price/volume-only; accumulation uses BB width/OBV, distribution uses price change/volume, markup uses breakout/volume/OBV | Foreign flow is not shown as a direct input to these detectors |
| Market index | ETL writes IHSG closes to `market_index`; website reads it | Core index path exists |
| Swing tracker | `trend_tracker.py` simulates MA/MACD entry/exit states; `etl_swing.py` rebuilds `swing_trades` | Treat as signal/backtest tracking, not a user-owned portfolio ledger |
| Website read path | `web/lib/data.ts` reads `stocks`, `daily_ohlcv`, `v_screening_latest`, `screening_results`, `phase_history`, and `market_index`; `web/lib/swing.ts` reads `swing_trades` | View definition and schema compatibility must be verified |
| Foreign flow | A dashboard query was observed referencing `foreign_flow` and flow-related columns | Metadata snapshot does not list a `foreign_flow` base table; exact runtime compatibility remains unverified |
| Broker/fundamental/SMC | No complete implementation was established in the files inspected | Mark as not yet verified/implemented, not as definitively absent from the entire repository |

### 2.3 Agreed business/data policies

These are project requirements already agreed and must be treated as acceptance criteria:
1. Universe is all listed ordinary shares across IDX boards (Main, Development, New Economy, Acceleration), not only LQ45.
2. A stock without a candle on the screening date is excluded from that day's screening, but remains active in master/history according to its master status.
3. Zero-volume candles are stored in history.
4. Zero-volume candles are not counted as active sessions for indicator calculations.
5. Eligibility for screening requires a candle exactly on the screening date and volume greater than zero.
6. Hybrid analysis is intended to combine fundamentals, foreign flow, broker summary, Wyckoff, SMC, financial ratios/valuation, and swing analysis.
7. Work remains staging-only until separately approved.

## 3. Gaps and risks to close

| ID | Gap/risk | Evidence | Required verification or action |
|---|---|---|---|
| G-01 | LQ45 default conflicts with full universe | `config.py`, `run_screening.py`, `etl_pipeline.py` | Define authoritative full-universe source and make all entry points consume it |
| G-02 | No central eligibility gate | ADMD path does not show exact-date + positive-volume gate | Implement one shared eligibility function and test all screeners |
| G-03 | Zero-volume rows can affect indicators | Fetcher feature engineering includes all rows | Keep raw rows; derive indicator-session frame excluding volume <= 0 |
| G-04 | Separate OHLCV fetch paths | ETL and screeners fetch independently | Establish shared repository interface and consistent as-of semantics |
| G-05 | Schema drift | STAGING columns/tables differ from checked `schema_v2.sql` | Reconcile all migration/DDL history and live catalog before designing migration |
| G-06 | View dependency unknown | Website queries `v_screening_latest` | Inventory views and dependencies; validate view output columns |
| G-07 | Foreign flow compatibility unclear | Dashboard references `foreign_flow`; metadata base-table list does not | Inventory views/tables and exact columns; identify data source and freshness |
| G-08 | Broker summary source/storage not established | Not confirmed in inspected files | Research licensed/reliable source and define provenance before schema design |
| G-09 | Fundamental/valuation history not established | Not confirmed in inspected files | Define statement periods, restatements, units, currency, source, and as-of availability |
| G-10 | SMC model not established in current inspected code | No complete SMC integration found in inspected files | Specify market structure, premium/discount/equilibrium, order blocks/FVG/liquidity rules |
| G-11 | Portfolio ledger not present in inspected model | Swing tracker is signal-derived | Separate simulated trade history from actual portfolio transactions/positions |
| G-12 | Data freshness visibility incomplete | Historical audit showed per-stock date divergence; current state not refreshed here | Build per-symbol latest date, volume, lag, and ingestion status checks |
| G-13 | Data source semantics | Yahoo Finance ingestion writes `value` and `frequency` as zero in inspected ETL | Do not interpret these fields as observed market value/frequency; document as unavailable placeholders |
| G-14 | Schema metadata scope incomplete | Current artifact is tables/columns/constraints/indexes | Extend read-only audit to views, triggers, functions, sequences, RLS/policies, grants, extensions |

## 4. Proposed logical architecture (not physical DDL)

### A. Reference and core market data
- `stocks`: canonical security master, ticker, name, sector/subsector, board, instrument type, listing/delisting dates, active status, source and updated timestamp.
- `daily_ohlcv`: immutable-by-date daily bars keyed by security and trade date; preserve zero-volume bars and source provenance.
- `market_index`: benchmark/index observations by index and date.
- Optional `trading_calendar`: exchange sessions and holidays, if needed to distinguish market holidays from missing vendor data.

### B. Market intelligence
- `foreign_flow_daily`: foreign buy/sell/net by stock and date, with units, source, ingestion timestamp, and quality status.
- `broker_summary_daily`: broker-level buy/sell/net/value/volume/frequency by stock, date, and broker code, with source/provenance.
- Keep raw/vendor observations separate from normalized aggregates where source licensing and data granularity permit.

### C. Fundamental and valuation
- `financial_statements`: company, reporting period, statement type, publication/availability date, currency, units, source, restatement/version.
- `financial_ratios`: derived ratio values with formula/version and input period.
- `stock_valuation`: valuation snapshot with price/as-of date and method/version; avoid overwriting historical valuation snapshots.

### D. Technical analysis and screening
- `screening_runs`: run ID, screening date, universe version, data cutoff, code/model version, status.
- `screening_results`: one result per run/security/strategy, with score components and explanation/provenance.
- `phase_history`: phase transitions with effective dates and originating run.
- `swing_signals`: signal events separated from simulated trade lifecycle.
- SMC outputs should be versioned observations (structure breaks, swing points, zones, FVG/order blocks/liquidity events) with timeframe and calculation version; do not prematurely collapse these into one opaque score.

### E. Actual portfolio ledger
- `portfolios`: portfolio identity and base currency.
- `portfolio_transactions`: buy/sell, date/time, quantity, price, fees, taxes, broker/reference, and correction/reversal linkage.
- `portfolio_positions`: derived/current position state; preferably rebuildable from ledger.
- `portfolio_cash_movements`: deposits, withdrawals, dividends, fees, and other cash events.
- Keep `swing_trades` as simulated strategy tracking unless the product requirements explicitly redefine it.

### F. ETL, provenance, and data quality
- `etl_log`: process/run status and counts.
- `data_source_registry`: source identity, field coverage, license/usage notes, and reliability metadata.
- `data_freshness`: per dataset/security/date expected vs observed freshness.
- `data_quality_checks`: rule, run, affected count, and outcome.
- All derived outputs should carry source/run/model versions so they can be reproduced.

## 5. Shared OHLCV and eligibility contract

The shared OHLCV layer should expose one consistent interface to ETL, ADMD, Swing, SMC, and backtesting.

### Raw-history contract
- Preserve every valid source bar, including volume = 0.
- Never rewrite an older date with a newer date's data.
- Upserts must be idempotent and source-aware.
- Keep source timestamp and ingestion timestamp distinct.

### Indicator-session contract
- For indicator calculations, exclude bars with null/invalid OHLC or volume <= 0 from the active-session sequence, while retaining them in raw history.
- Confirm whether indicator windows count active sessions, not calendar days.
- Ensure all indicator inputs are sorted, unique by security/date, and have valid numeric fields.

### Screening eligibility contract
For a requested screening date D, a security is eligible only when:
1. It is an ordinary share in the approved universe snapshot for D.
2. It has a daily OHLCV row with trade_date = D.
3. That row has volume > 0.
4. Required price fields are valid and positive.
5. Any strategy-specific minimum-history requirement is satisfied.

If the market is closed, the run must be marked as non-session/skipped rather than silently reusing stale bars. If a security has no bar on D, it is not eligible for D but remains in the security master/history.

## 6. Recommended phased delivery

### Phase 0 — Complete read-only catalog and reconciliation
1. Extend metadata audit for views/materialized views, functions, triggers, sequences, RLS/policies, grants, extensions, and dependencies.
2. Inventory every SQL migration and every runtime query in the application/ETL.
3. Produce a canonical current-schema map and compatibility matrix.
4. Identify the exact definition of `v_screening_latest` and all foreign-flow references.

**Exit criteria:** every live object and application dependency is mapped; no unresolved schema mismatch is silently assumed away.

### Phase 1 — Shared OHLCV and Policy A
1. Design shared repository API.
2. Implement raw/indicator frame separation.
3. Implement common eligibility gate.
4. Add tests for zero-volume retention, exclusion from indicators, exact-date eligibility, missing-date exclusion, and idempotent upsert.
5. Validate against historical STAGING data in read-only analysis or isolated test fixtures.

**Exit criteria:** ADMD, Swing, SMC, and backtest consume the same validated OHLCV contract.

### Phase 2 — Full ordinary-share universe and freshness
1. Establish authoritative security master source and instrument-type classification.
2. Capture board and listing status effective dates.
3. Version daily universe snapshots.
4. Add freshness and completeness monitoring per stock.
5. Prevent automatic deactivation based only on a missing daily candle.

**Exit criteria:** universe covers all ordinary shares on all agreed boards and can be reproduced as-of a date.

### Phase 3 — Market intelligence and fundamental data
1. Confirm lawful/reliable data sources and field coverage.
2. Define foreign-flow and broker-summary grain and units.
3. Define financial statement period and publication-date semantics.
4. Add source, ingestion, correction, and restatement handling.
5. Add validation for missing, delayed, duplicated, and implausible records.

**Exit criteria:** no derived signal uses untraceable or stale source data.

### Phase 4 — Hybrid analysis and portfolio
1. Specify Wyckoff and SMC outputs and timeframe semantics.
2. Define component scores, weights, normalization, missing-data treatment, and explainability.
3. Backtest with point-in-time data to avoid look-ahead bias.
4. Separate paper/simulated trades from actual portfolio ledger.
5. Validate fees, taxes, lot sizes, corporate actions, and cash accounting.

**Exit criteria:** every score and portfolio metric is reproducible and auditable.

## 7. Migration planning rules

No migration SQL is approved by this document. When migrations are later proposed:
- Create a migration only after the live catalog and all dependencies are reconciled.
- Use additive, backward-compatible changes first.
- Include preflight assertions, explicit transaction boundaries where supported, and rollback/recovery notes.
- Test against a disposable STAGING clone or isolated schema before shared STAGING.
- Never drop/rename columns or tables as part of an initial migration.
- Do not backfill from guessed or synthetic values.
- Validate row counts, uniqueness, foreign keys, nullability, and query compatibility before/after.
- Require explicit user approval before executing any STAGING write; production remains out of scope.

## 8. Open questions for later design (not blockers for this audit document)

- What is the authoritative full ordinary-share universe source and how often is it updated?
- What historical depth and point-in-time coverage are available for foreign flow and broker summary?
- Are vendor fields gross buy/sell, net flow, broker code, value, volume, or frequency, and what are their units?
- What is the required financial statement granularity and handling of restated reports?
- Which SMC timeframes and exact rules are authoritative?
- Is portfolio tracking intended for actual holdings, paper trading, or both?
- What is the required retention and audit policy for raw source data?

## 9. Current decision

Proceed with **Phase 0: complete read-only catalog and schema/application reconciliation**. Do not create physical tables or run migrations yet. The next deliverable should be a verified object inventory and a query-to-schema compatibility matrix, followed by a migration plan only after the gaps are closed.
