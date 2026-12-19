# IDX Screener — Database Architecture V3

Status: design baseline for branch `feature/etl-fix-v3-db-architecture-v3`.
Production Neon schema has been inventoried from the user's exported table/column
metadata. This document does not claim to know production row counts, constraints,
indexes, or legacy OHLCV units; those must be inspected before migration.

## 1. Architecture principles

1. PostgreSQL/Neon remains the system of record.
2. ETL writers and dashboard readers use separate credentials. Dashboard access
   remains read-only.
3. Every external observation carries a source, observation date, ingestion
   timestamp, unit/currency, and provenance/status where applicable.
4. Never silently replace unavailable data with zero. Use NULL for unavailable
   values where the production column permits it, and explicitly identify
   estimates.
5. Do not infer units for historical rows. New Yahoo Finance OHLCV volume is
   stored as shares; legacy rows remain unclassified until audited.
6. All migrations are additive and versioned. No destructive DDL or historical
   rewrite without a backup, a dry-run report, and explicit approval.
7. Missing data is not a zero score. Analytics must expose coverage/completeness.

## 2. Existing production objects (from the supplied Neon inventory)

### Tables
- `stocks`
- `daily_ohlcv`
- `market_index`
- `screening_results`
- `phase_history`
- `etl_log`
- `swing_signals`
- `swing_trades`

### Views
- `v_active_phases`
- `v_screening_latest`

The production schema is ahead of the checked-in `schema_v2.sql` in several
places. In particular, production includes `market_index`, `swing_trades`,
and additional `screening_results` columns. Do not rerun the old schema file
against production as a substitute for migrations.

## 3. Target domains

| Domain | Target objects | Purpose |
|---|---|---|
| Master | stocks, market_index, corporate_actions | Security master, benchmarks, corporate actions |
| Market | daily_ohlcv, foreign_flow_daily, broker_summary_daily | Price/volume, foreign transactions, broker activity |
| Fundamental | financial_statements, financial_ratios, valuation_history | Periodic statements and comparable valuation metrics |
| Analytics | screening_results, phase_history, swing_signals, swing_trades | Derived signals and trade setups |
| Portfolio | portfolios, portfolio_transactions, portfolio_snapshots | Manual portfolio ledger and performance |
| Governance | etl_log, data_source_log, data_quality_log | Runs, provenance, validation and observability |

## 4. Proposed data contracts

### daily_ohlcv
- `volume`: shares for newly ingested Yahoo Finance rows.
- `volume_unit`: explicit per-row unit; legacy rows remain NULL until verified.
- `value`: for Yahoo Finance, close × volume estimate only; it is not official
  IDX traded value because it does not use each intraday transaction price.
- `value_source`: identifies estimated vs official source.
- `frequency`: transaction count when supplied by a source that actually measures it. Yahoo Finance does not provide this field; new Yahoo rows must store NULL, never a fabricated zero.
- Staging preflight on 2026-12-02 confirmed `frequency INTEGER NOT NULL DEFAULT 0`; all 4,050 existing rows had frequency=0. Migration `004_frequency_nullable.sql` drops NOT NULL and the zero default so unavailable frequency can be represented honestly.
- Migration 004 changes metadata only. It deliberately leaves the 4,050 historical zeros untouched; they are legacy/unverified and must not be treated as measured transaction counts. Historical correction requires a separately reviewed and approved data migration.
- `source_name` and `ingested_at`: source and ingestion provenance.

### foreign_flow_daily
Do not create an adapter-specific schema until the provider's contract is
confirmed. Required semantics: stock_code, trade_date, market_segment
(regular/negotiated/all), investor_scope (all/foreign/domestic where supported),
foreign_buy_value_idr, foreign_sell_value_idr, net_foreign_value_idr,
source_name, fetched_at, and raw payload/reference. Distinguish value from volume.

### broker_summary_daily
Required semantics: stock_code, trade_date, broker_code, market_segment,
investor_scope, buy/sell volume and value, frequency, average prices, explicit
units, source_name, fetched_at. Broker codes represent intermediaries and do
not prove the beneficial identity or institutional status of the investor.

### financial_statements and financial_ratios
Store period end, publication date, report type, currency, scale/unit, source,
revision/restatement metadata, and normalized metric values. Retain raw source
payload/document reference for audit. Compare banks with bank-specific ratios;
do not apply non-financial DER/EV EBITDA assumptions to banks.

### valuation_history
Store calculation date, price date, EPS/book value/EBITDA source period, PER,
PBV, EV/EBITDA, dividend yield, methodology, and source. Ratios must be
reproducible from point-in-time inputs.

### portfolios
Use a manual transaction ledger first: portfolio, stock, trade date, side,
quantity, unit, price, fees, tax, currency, notes, and source. Derive average
cost, realized/unrealized P&L, dividends, and snapshots from transactions.
No broker account integration in the initial release.

## 5. V3 migration boundary

Migration `003_etl_data_quality_v3.sql` is additive: it adds OHLCV provenance
columns and source/quality logs. It deliberately does not create provider-specific
foreign-flow, broker, or financial tables until the data provider's units,
market segmentation, coverage, licensing, and update schedule are confirmed.

## 6. Deployment checklist

- Export a fresh production backup.
- Inspect PK/FK, unique constraints, indexes, nullability and row-level units.
- Re-run the read-only preflight on staging and confirm `daily_ohlcv.frequency` is still INTEGER, NOT NULL, DEFAULT 0 before migration 004.
- Apply migrations 003 and 004 to a staging database only; verify frequency becomes nullable with no default and no historical rows are rewritten.
- Run ETL dry-run and validate that new Yahoo Finance rows have `frequency IS NULL`, while row counts, dates, units, and provenance remain correct.
- Verify dashboard read-only access and ETL writer permissions.
- Apply to production only after explicit approval.


## 7. Time conventions

Trading dates are resolved in Asia/Jakarta. New ingestion/provenance timestamps use TIMESTAMPTZ in UTC. The existing `etl_log.started_at` and `finished_at` columns are legacy TIMESTAMP WITHOUT TIME ZONE; new ETL writes use UTC-naive wall-clock values to match the established database convention. Do not reinterpret historical timestamps or convert column types until the stored legacy convention has been independently confirmed.
