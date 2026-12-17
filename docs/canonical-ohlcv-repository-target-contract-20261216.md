# Canonical OHLCV Repository — Target Contract and Integration Plan

Date: 2026-12-16
Branch: `chore/staging-schema-audit-workflow`

## Status and scope

This document defines a target architecture, not a migration or database-write authorization. Current `src/data/ohlcv_repository.py` is a pure DataFrame normalization/eligibility layer plus a Yahoo-backed fetch convenience function. It is not yet a persistent repository.

No Neon writes, ETL runs, schema changes, or production operations are part of this proposal.

## Goals

- One canonical market-bar contract for ADMD, Swing, Backtest, and dashboard-facing data.
- Preserve source observations, including valid zero-volume candles.
- Apply Policy A only when deriving indicator/screening inputs.
- Make data source, unit, freshness, and validation status explicit.
- Keep database persistence idempotent and testable.
- Allow a future authorized market-data source to replace Yahoo without rewriting strategy code.

## Non-goals

- No automatic stock-master admission.
- No claim that Yahoo data is exchange-certified.
- No mass import of the 944-code baseline.
- No database migration or writer activation in this phase.
- No change to production, Vercel environment variables, or database credentials.

## Canonical data model

The in-memory canonical bar should contain:

| Field | Type | Meaning |
|---|---|---|
| `ticker` | uppercase string | IDX stock code |
| `trade_date` | date | Exchange session date; do not infer from ingestion date |
| `open/high/low/close` | decimal/float | Adjusted or unadjusted prices, explicitly tagged |
| `volume_raw` | integer/decimal | Provider-reported volume in its native unit |
| `volume_unit` | enum/string | `shares`, `lots`, or `unknown`; never assume |
| `value` | decimal/null | Transaction value only when supplied by source |
| `frequency` | integer/null | Transaction count only when supplied by source |
| `source` | string | e.g. `yahoo_finance`, `idx_official`, approved provider |
| `source_symbol` | string/null | Provider-specific instrument symbol |
| `fetched_at` | timestamp UTC | When this record was obtained |
| `price_adjustment` | enum | `adjusted`, `unadjusted`, `unknown` |
| `validation_status` | enum | `valid`, `warning`, `rejected` |
| `validation_notes` | string/null | Explain warning/rejection |

The existing schema has `volume`, `value`, `frequency`, and `created_at`, but no explicit source, source symbol, fetched timestamp, volume unit, or adjustment policy. This proposed model must be mapped to the actual STAGING schema before any migration is considered.

### Volume-unit gate

The SQL schema comment says `daily_ohlcv.volume` is in lots (1 lot = 100 shares). Yahoo's IDX instrument volume unit has not yet been proven from a code-level source contract or independent reconciliation. A third-party Yahoo-derived IDX dataset describes volume as shares, but that is not sufficient proof for our production ingestion contract. Therefore:
- Do not convert provider volume by 100 without evidence.
- Do not insert provider volume into the DB until its unit is verified.
- Keep `volume_unit=unknown` in the design until evidence is documented.
- Compare sample tickers/dates against an authoritative exchange source before choosing a conversion.

### Price-adjustment gate

The current Yahoo fetcher uses `auto_adjust=True` in `_download_batch` and the legacy ETL. The yfinance documentation states that this option adjusts OHLC automatically; volume is not described as adjusted by that option. The canonical contract must label Yahoo OHLC as adjusted and retain volume in its provider-native value until the unit is verified. A future provider that returns unadjusted OHLC must not be mixed into the same history without an explicit adjustment policy and reconciliation. References: https://ranaroussi.github.io/yfinance/reference/yfinance.price_history.html and https://ranaroussi.github.io/yfinance/reference/yfinance.functions.html.

## Layer boundaries

### 1. Source adapters

A source adapter fetches raw provider responses and returns bars plus source metadata. It must not write to Postgres or decide screening eligibility.

Initial adapter: current Yahoo fetcher, clearly marked non-exchange-certified. Other providers may be added only after licensing/access and unit semantics are reviewed.

### 2. Normalizer and validator

Responsibilities:
- Normalize ticker case and dates.
- Validate required OHLC fields and non-negative volume.
- Reject duplicate ticker/date keys rather than silently aggregating.
- Preserve zero-volume rows in raw history when prices are valid.
- Keep unavailable `value`/`frequency` as NULL/unknown, not numeric zero.
- Attach source, units, price adjustment, fetch timestamp, and validation notes.
- Never silently shift dates due to timezone conversion.

### 3. Persistent repository

Responsibilities:
- Read canonical history from `daily_ohlcv`.
- Upsert bars idempotently on `(stock_code, trade_date)`.
- Use explicit transaction boundaries; rollback the entire batch on failure.
- Enforce stock-master FK admission; never auto-create a stock as a side effect.
- Separate source fields from calculated indicator fields.
- Expose read methods with explicit `as_of_date`, date range, and raw/indicator intent.

No writer should be implemented against the live STAGING database until schema mapping and approval are complete.

### 4. Eligibility and indicator views

- Raw history includes valid zero-volume bars.
- Indicator sessions exclude volume <= 0 and invalid OHLC.
- A screening run requires an eligible bar exactly on its screening date.
- A missing date or zero-volume date excludes a ticker for that run only; it does not deactivate or delete the master/history.
- Do not recalculate raw data in place when deriving indicator sessions.

## API sketch (design only)

```python
class MarketDataSource:
    def fetch_bars(self, tickers, *, start=None, end=None, period=None, interval="1d"):
        """Return provider payload + provenance; no DB side effects."""

class OhlcvNormalizer:
    def normalize(self, payload, *, source, fetched_at):
        """Return canonical raw bars with explicit units/adjustment metadata."""

class OhlcvRepository:
    def get_bars(self, tickers, *, start=None, end=None, as_of_date=None):
        """Read persisted canonical raw bars."""

    def upsert_bars(self, bars, *, dry_run=False):
        """Idempotent write; disabled until explicit STAGING approval."""

    def get_indicator_bars(self, tickers, *, screening_date):
        """Read raw bars then apply Policy A without mutating persisted history."""
```

The sketch is conceptual; do not add these classes until the source and schema contracts are approved.

## Migration mapping questions

Before creating a migration, resolve:
1. Should provenance be columns on `daily_ohlcv` or a separate ingestion/source-observation table?
2. Can `value` and `frequency` be NULL in the actual database constraints? The checked-in `schema_v2.sql` declares both NOT NULL DEFAULT 0, and the legacy ETL writes zero when Yahoo does not provide them. A migration or separate source-observation model is needed if unavailable values are to be represented honestly.
3. Should volume unit be stored per row, per source, or in a provider instrument metadata table?
4. How should multiple sources for the same ticker/date be retained or reconciled? Current unique key supports one row per ticker/date only.
5. What is the canonical price-adjustment policy for corporate actions?
6. What freshness rule distinguishes an exchange holiday, suspended stock, provider outage, and delayed data?
7. Which database role may write, and how will dashboard read access be isolated?

## Integration sequence

1. Completed: source inventory and first shared fetch boundary for ADMD/Swing.
2. Completed in this change: ADMD backtest routed through `fetch_shared_ohlcv` rather than importing the Yahoo fetcher directly.
3. Next: add a provider contract and metadata tests without DB access; verify unit semantics independently.
4. Next: move strategy consumers to repository read interface only after choosing provider-vs-database source-of-truth policy.
5. Next: design migration SQL and transaction tests, but keep them unapplied.
6. Final gate: request explicit approval for an isolated STAGING write test after review; never touch Production.

## Current limitations

- Streamlit and Next.js dashboards read `daily_ohlcv` from Neon.
- ADMD/Swing and now ADMD backtest fetch Yahoo DataFrames.
- Legacy ETL still directly downloads and writes Yahoo data; `sync_stocks` fail-closed guard prevents normal ETL execution until ordinary-share admission is solved.
- Current volume unit is unresolved; schema comment and provider semantics must be reconciled.
- Existing Yahoo transport uses `auto_adjust=True`; this must remain visible in provenance.

## Acceptance criteria before persistence work

- All consumers use one documented contract.
- Volume unit and price-adjustment semantics have evidence.
- No unknown `value`/`frequency` is encoded as zero.
- Duplicate keys, timezone boundaries, zero volume, missing dates, and failed transactions are covered by tests.
- Dry-run clearly reports inserts/updates/skips/rejections without writing.
- Ordinary-share admission is complete per code.
- Explicit user approval is obtained for any STAGING write test.
