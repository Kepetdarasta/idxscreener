# IDX Screener — Database Architecture V4 Audit Specification

**Status:** Draft for technical review  
**Audit date:** 2026-12-13  
**Target environment:** Neon STAGING only  
**Repository:** `Kepetdarasta/idxscreener`  
**Working branch:** `chore/staging-schema-audit-workflow`

> This document records an audit baseline and a proposed architecture. It is not a migration, does not authorize database writes, and must not be applied to production.

## 1. Scope and safety boundaries

The audit covers the available STAGING schema metadata artifact and selected application/ETL files in the repository. The successful metadata workflows verified database `neondb` in read-only mode. The expanded catalog snapshot is artifact `idxscreener-staging-schema-metadata-5` (4,198 bytes; run ID `49050723646`; generated `2026-12-13T01:22:52Z`).

The expanded metadata report inventories public base tables, columns, constraints, indexes, views, materialized views, triggers, functions, sequences, RLS flags/policies, grants, and extensions. SQL-level dependency mapping and runtime query compatibility are still outstanding.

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

### 2.2 Expanded live catalog snapshot (2026-12-13)

The expanded read-only artifact confirms:
- 8 public base tables and 91 columns.
- 71 constraints and 29 indexes.
- 2 ordinary views: `v_active_phases` and `v_screening_latest`.
- 0 materialized views, 0 triggers, and 0 public-schema functions returned by the catalog query.
- 6 sequences and the `plpgsql` extension.
- 0 RLS policies; RLS is disabled and not forced on all 8 public base tables.
- 78 table-grant records were returned, including a `SELECT` grant to `dashboard_ro` on `daily_ohlcv`.

The view definitions show that `v_active_phases` joins `phase_history` to `stocks` and looks up the latest `daily_ohlcv.close_price`; `v_screening_latest` joins `screening_results` to `stocks` and selects rows on the maximum screening date. Neither view definition references a `foreign_flow` object. The absence of a `foreign_flow` base table is expected under the project's earlier decision to defer Foreign Flow due to the lack of a reliable free data source. Do not create the table or fabricate values until a source and data contract are approved.

The catalog query found no triggers/functions/policies in the inspected public scope. This is a snapshot, not proof that no relevant behavior exists in other schemas or external services. The artifact contains object definitions and grants; it does not include business row data.

### 2.3 Application/code observations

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

### 2.4 Runtime query-to-schema compatibility (verified source review)

The following checks compare the live STAGING catalog snapshot with SQL strings in the checked-out application files. “Mismatch” means the referenced relation/column is absent from the inspected `public` catalog; runtime permissions and deployment environment were not executed here.

| Runtime path | Query references | Catalog result | Assessment |
|---|---|---|---|
| `src/dashboard/db.py:get_latest_screening()` | `SELECT * FROM v_screening_latest` | View exists and exposes `risk_reward_ratio`; it does not expose `ff_net_3d`, `ff_net_5d`, `ff_net_20d`, `ff_net_today`, or `ff_value_today` described by the function docstring | Query itself is valid, but documented/expected result contract is stale or incomplete |
| `get_screening_by_date()` | `screening_results.ff_net_3d/5d/20d` | These columns are absent from `screening_results` | **Deferred feature dependency (expected):** Foreign Flow was intentionally not implemented because a reliable free data source was unavailable. The Streamlit path must be disabled/guarded or clearly marked unavailable until a source is approved |
| `get_active_phases()` | `SELECT * FROM v_active_phases` | View exists; it does not expose `ff_net_cumulative` described by the function docstring | Query itself is valid; consumer contract needs review |
| `get_phase_history()` | `phase_history.ff_net_cumulative` | Column absent from `phase_history` | **Confirmed SQL failure** if this path is called |
| `get_foreign_flow()` | `FROM foreign_flow`, column `foreign_net_value` | No `foreign_flow` relation appears in the inspected public tables/views | **Confirmed SQL failure** unless the deployed app uses a different schema/search path or an external compatibility layer |
| `web/lib/data.ts:getStockRows()` | `stocks.is_active`; `v_screening_latest` fields `signal_score, phase, risk_reward_ratio, screen_date` | All referenced columns exist | Compatible with inspected catalog |
| `web/lib/data.ts:getStockDetail()` | `stocks`, `daily_ohlcv`, `phase_history`, `screening_results` fields including entry/stop/target/RR | All referenced columns exist | Compatible with inspected catalog |
| `web/lib/swing.ts:getSwingTrades()` | `swing_trades` and its selected columns | Table and selected columns exist | Compatible with inspected catalog |
| `etl_pipeline.py` | Writes to `stocks`, `daily_ohlcv`, `screening_results`, `phase_history`, `etl_log` | Core target tables/columns exist; `screening_results` also has additional technical fields | No missing target identified in reviewed path; write behavior was not executed |

The Streamlit app source calls `get_foreign_flow()` for the selected stock and calls `get_phase_history()` for its timeline. The missing `foreign_flow` relation is an expected deferred feature, not an accidental schema defect: the project owner confirmed that Foreign Flow was intentionally not implemented because no reliable free data source could be found. The current UI call is nevertheless an integration risk if it attempts the unavailable query; it should be guarded or explicitly display “data not available / feature not implemented” until a source is approved. Separately, the missing `ff_net_*` and `ff_net_cumulative` columns are also not evidence that the database should be populated with synthetic zeros. Keep these values NULL/unavailable and do not fabricate market data.

The Next.js website paths reviewed (`web/lib/data.ts` and `web/lib/swing.ts`) align with the inspected catalog for the selected queries. This does not certify every route or every SQL statement in the repository.

**Important schema drift detail:** live `screening_results` includes `range_high`, `range_low`, `entry_price`, `stop_loss`, `target_price`, `risk_reward_ratio`, `ma_cross_signal`, `ma_cross_note`, `macd_cross_signal`, and `macd_cross_note`. These columns are not all represented in checked-in `schema_v2.sql`. Live `stocks` also includes `board`, `is_liquid`, and `liquidity_rank`; live `swing_trades` exists although it is not defined in that schema file.

### 2.5 Shared OHLCV, Policy A, and universe audit (source review)

| Area | Current code behavior | Gap against agreed policy |
|---|---|---|
| Raw OHLCV storage | `etl_pipeline.fetch_and_save_ohlcv()` writes Yahoo bars including volume 0; conflict update preserves OHLCV values | Retention of zero-volume rows is broadly aligned, but the loader does not consistently validate all OHLC fields before insert |
| ADMD indicator sessions | `src/data_fetcher/yfinance_fetcher.py:_process_df()` computes `pct_change`, rolling volume average, and breakout reference on the full frame, including rows where volume is 0 | **Policy A violation:** zero-volume rows can influence indicator windows and active-session calculations |
| ADMD screening-date eligibility | `src/signals/screener.py:run_all()` truncates bars after `as_of_date`, but does not require the last bar to equal the requested date or volume > 0 | **Policy A violation:** stale last bars or zero-volume screening-date bars can reach detectors |
| ADMD single-signal path | `run_single()` fetches data and calls the detector without an as-of cutoff or eligibility gate | Missing consistent date/volume eligibility behavior |
| Swing eligibility | `src/swing/swing_screener.py:load_history()` checks exact last-bar date when `as_of_date` is provided | Exact-date portion is implemented; positive-volume eligibility and active-session filtering are not applied |
| Shared repository | ETL writes directly to Postgres; ADMD fetches through Yahoo/cache; Swing downloads separately through its own Yahoo loader | No single shared OHLCV repository/interface is established across all consumers |
| Full ordinary-share universe | `config.py` defaults to LQ45; CLI choices are LQ45/IDXHIDIV20/custom; ETL falls back to `DEFAULT_UNIVERSE` | Conflicts with agreed all-ordinary-share universe |
| Security master source | ETL expects `data/universe/stocks_master.csv`; the inspected branch tree contains no `data/universe/` or `stocks_master.csv` file | Current repository does not provide the master file required for a reproducible full-universe sync |

The current source review therefore finds the Policy A requirements are **not yet consistently enforced** across ADMD, Swing, and ETL. This is a code-level finding; no live rows were changed or reprocessed.

### 2.6 Agreed business/data policies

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
| G-14 | Runtime dependency mapping incomplete | Expanded artifact inventories catalog objects, but not every SQL query/dependency across the application | Map all runtime SQL and validate query-to-object compatibility, including foreign-flow references |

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
1. ~~Extend metadata audit for views/materialized views, functions, triggers, sequences, RLS/policies, grants, and extensions.~~ Completed in artifact `idxscreener-staging-schema-metadata-5`.
2. Inventory every SQL migration and every runtime query in the application/ETL.
3. Produce a canonical current-schema map and compatibility matrix.
4. Validate the exact definition and consumers of `v_screening_latest`, and resolve all foreign-flow references.

**Exit criteria:** catalog inventory is complete for the inspected public scope, every live object and application dependency is mapped, and no unresolved schema mismatch is silently assumed away. Catalog inventory is complete for this snapshot; application dependency mapping remains in progress.

### Phase 1 — Shared OHLCV and Policy A
1. Design shared repository API.
2. Implement raw/indicator frame separation.
3. Implement common eligibility gate.
4. Add tests for zero-volume retention, exclusion from indicators, exact-date eligibility, missing-date exclusion, and idempotent upsert.
5. Validate against historical STAGING data in read-only analysis or isolated test fixtures.

**Source-review status (2026-12-13):** Phase 1 is not implemented yet. Confirmed gaps: ADMD has no exact-date/positive-volume gate; ADMD indicators include zero-volume rows; Swing checks exact date but does not filter zero-volume sessions; and ADMD/Swing/ETL use separate data-loading paths. Do not patch these paths independently; first design one shared contract and tests so behavior cannot diverge again.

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


## 10. Owner clarification — Foreign Flow deferred

On 2026-12-13, the project owner reconfirmed that Foreign Flow was intentionally not implemented from the beginning because a reliable free source could not be obtained. Audit classification is therefore **DEFERRED / NOT IMPLEMENTED BY DESIGN**, not missing-table defect. No `foreign_flow` table, `ff_net_*` fields, synthetic zero values, or substitute estimates should be introduced merely to satisfy existing dashboard queries. The Streamlit UI should treat the feature as unavailable and avoid executing queries against a nonexistent relation. Reconsider implementation only after the data source, coverage, units, licensing/usage rights, update frequency, and provenance are verified.


## 11. Owner clarification — Policy A and universe implementation status

The code review on 2026-12-13 confirms that the agreed Policy A is a requirement, not a fully implemented behavior. The next implementation should preserve zero-volume raw bars while deriving indicator-session frames that exclude volume <= 0, and should require exact screening-date bars with volume > 0 before any stock is eligible. The same gate must be used by ADMD and Swing; a missing date must exclude the stock from that day's screening without deactivating it in the master.

The agreed full ordinary-share universe is also not implemented in the reviewed code. The current default is LQ45 and the expected `data/universe/stocks_master.csv` is absent from the inspected branch tree. Do not switch the default to an invented or incomplete ticker list. First identify an authoritative, maintainable IDX ordinary-share master source, including board, instrument type, listing/delisting status, and effective dates.


## 12. Shared OHLCV implementation contract (design proposal; no code or DB changes)

The implementation should centralize data normalization and policy enforcement in a reusable Python module, for example `src/data/ohlcv_repository.py`. The exact module path can be adjusted to match the repository layout, but all consumers must use the same behavior.

### Required operations

- `load_history(tickers, start_date=None, end_date=None, source="neon")`: load normalized raw bars for the requested securities/date range.
- `normalize_bars(data)`: normalize dates/timezones, numeric OHLCV types, sort ascending, reject duplicate security/date keys and invalid OHLC rows.
- `build_indicator_sessions(raw_bars)`: return a separate frame containing only valid active sessions with `volume > 0`; never mutate or delete raw zero-volume bars.
- `get_screening_universe(as_of_date)`: resolve the approved ordinary-share universe snapshot for that date; must not default silently to LQ45.
- `get_eligible_bars(raw_bars, screening_date)`: include a security only if it has a valid bar exactly on the screening date and that bar has `volume > 0`.

### Non-negotiable invariants

1. Raw-history retention and indicator-session selection are separate operations.
2. Zero-volume rows remain stored in raw history but never count as indicator sessions.
3. Screening eligibility is evaluated against the exact requested date, not merely the most recent available date.
4. The exact-date eligibility row must have positive volume and valid positive OHLC prices.
5. A missing/zero-volume bar excludes the security from that day's screening only; it must not deactivate the security master record.
6. All date comparisons use normalized exchange-local trade dates; no timezone conversion may shift a bar to an adjacent date.
7. ADMD, Swing, backtests, and scheduled ETL must consume the same repository and eligibility rules.
8. If data is missing or stale, the run must report it as unavailable/ineligible; it must not relabel an older bar as the requested date.
9. Yahoo Finance `value` and `frequency` placeholders remain unavailable/NULL in analytical semantics; zero placeholders must not be presented as observed transaction data.

### Minimum automated test matrix

| Test | Input | Expected result |
|---|---|---|
| Preserve zero-volume raw bar | Valid OHLC, volume 0 | Raw bar retained |
| Exclude zero-volume indicator session | Valid OHLC, volume 0 | Not present in indicator-session frame |
| Include active session | Valid OHLC, volume > 0 | Included in indicator-session frame |
| Exact date required | Last bar before screening date | Security ineligible |
| Exact date with zero volume | Bar exists on screening date, volume 0 | Security ineligible |
| Exact date with positive volume | Valid bar on screening date, volume > 0 | Security eligible |
| Invalid price | Any OHLC <= 0 or invalid | Bar rejected from eligibility and indicators; raw source issue logged |
| Duplicate date | Two bars for same security/date | Deterministic validation failure or explicit deduplication policy; never double-count |
| Missing candle does not deactivate | Master active, no bar on date | Master remains active; excluded from that day's screen |
| Historical as-of | Data exists after requested date | Future bars excluded before indicator calculation |
| Cross-consumer consistency | Same fixture sent to ADMD and Swing | Same eligible security set |

### Implementation sequencing

1. Add pure normalization/eligibility functions and unit tests; no database changes.
2. Add adapter for existing Yahoo cache and Neon reads; do not remove existing paths until parity tests pass.
3. Route ADMD through the shared functions and verify exact-date behavior.
4. Route Swing through the same functions and verify the same eligible set.
5. Update ETL to use the shared eligibility result before screening writes; preserve raw ingestion behavior.
6. Run tests in GitHub Actions and perform read-only comparison against STAGING data. Any write/backfill requires separate approval.

This proposal does not authorize implementation against production or any database migration.