# OHLCV Coverage Audit — Offline Baseline and Acceptance Contract

**Date:** 2026-12-28  
**Scope:** Coverage validation only; no ingestion, backfill, migration, or database access in this audit.  
**Branch:** `feature/full-ordinary-share-universe`

## 1. Executive result

OHLCV quality is **not yet approved for full-universe ingestion**. Historical observations show material gaps in freshness and depth. The current 45-stock STAGING snapshot is a separate, narrow observation and must not be presented as full IDX coverage.

The Yahoo Finance writer remains fail-closed. Do not re-enable it based on row counts alone: adjusted-price semantics, IDX volume units, corporate-action treatment, and value/frequency provenance remain unresolved.

## 2. Historical repository audit baseline (as of 2026-12-07)

These figures are retained from the prior consolidated read-only audit. They are a historical baseline, not a fresh query performed on 2026-12-28.

| Metric | Historical observation |
|---|---:|
| Stocks represented | 916 |
| OHLCV rows | 290,216 |
| First trade date | 2024-12-06 |
| Latest trade date | 2026-12-07 |
| Distinct trading dates | 475 |
| Positive-volume rows | 270,796 |
| Zero-volume rows | 19,420 |
| Null / negative volume rows | 0 / 0 |
| Minimum candles per stock | 88 |
| Average candles per stock | 316.83 |
| Maximum candles per stock | 474 |
| Stocks with at least 730 days of history | 0 |
| Stocks with 365–729 days of history | 502 |
| Stocks with less than 365 days of history | 414 |
| Stocks with positive volume on global latest date | 828 |
| Stocks with zero volume on global latest date | 88 |
| Stocks not updated to global latest date | 911 |

### Freshness distribution on 2026-12-07

| Per-stock latest date | Stocks |
|---|---:|
| 2026-12-07 | 5 |
| 2026-12-04 | 878 |
| 2026-12-03 | 31 |
| 2026-11-19 | 2 |
| **Total** | **916** |

Only five stocks had a candle on the global latest date in this snapshot. The other 911 were stale relative to that date. This means a global latest date alone is insufficient; freshness must be reported per stock and by coverage cohort.

### Historical-depth implication

No stock met the 730-day threshold, and the historical audit recorded only 502 stocks in the 365–729-day band. Minimum and average candle counts were below the 400-active-session swing-tracker recomputation gate for many names. Do not extrapolate the 400-session eligibility count from calendar-day bands; calculate it from positive-volume sessions per stock.

## 3. Separate STAGING observation (2026-12-23)

The prior explicitly approved one-off STAGING ETL run reported:

- 45 stocks in the then-current master.
- 45 OHLCV rows for 2026-12-23.
- 44 positive-volume rows and 1 zero-volume row (PTPP).
- The zero-volume PTPP bar was retained but did not produce a Wyckoff/swing signal, consistent with Policy A.
- The swing-tracker recomputation gate remained closed: only about 102–103 sessions were available versus the 400-active-session threshold; 487 existing tracker rows were preserved.

This is a single-date, 45-stock observation, not a full historical coverage report. It does not prove full-universe OHLCV availability or data quality. No new STAGING query was run for this document.

## 4. New offline coverage metric contract

Added `src/data/ohlcv_coverage.py`, a pure function that accepts already-supplied OHLCV rows and returns:

- stock and candle counts;
- distinct trade dates and first/latest date;
- zero, positive, null, and negative volume counts;
- stored-candle depth and positive-volume active-session depth per stock;
- count meeting the configurable 400-active-session default;
- exact-screening-date positive-volume eligibility and the eligible ticker list.

The function rejects duplicate (stock_code, trade_date) keys. It makes no network or database connection and performs no writes.

Tests added in `tests/test_ohlcv_coverage.py` cover Policy A, exact-date eligibility, duplicate-key rejection, null/negative volume handling, and empty input.

## 5. Binding interpretation rules

1. **Stored bars != active sessions.** Zero-volume candles remain in raw history but do not count as active indicator sessions.
2. **Daily eligibility is exact-date.** A stock is eligible only if it has a candle on the screening date and volume > 0.
3. **History threshold is per stock.** Count positive-volume sessions, not calendar days or total stored rows.
4. **Freshness is per stock.** Report global latest date plus per-stock lag distribution and exact-date positive-volume coverage.
5. **No imputation.** Missing dates, zero volume, null values, and unknown provenance must not be silently filled or interpreted as genuine transaction data.
6. **Source provenance is mandatory.** Preserve source identity, source trade date, retrieval timestamp, raw-file checksum, price adjustment mode, units, and field definitions before any new persistence.
7. **Do not combine incompatible feeds.** Do not append Yahoo adjusted OHLC or unverified Yahoo volume into the existing canonical history.

## 6. Outstanding source-validation blockers

- Yahoo Finance `auto_adjust=True` changes price semantics; the canonical contract must explicitly choose raw or adjusted prices and handle corporate actions consistently.
- Yahoo volume unit semantics have not been verified against an official public IDX field definition.
- Existing database `value` and `frequency` fields do not have verified provenance; zero can mean unavailable, not zero transactions.
- Historical sample comparisons previously showed only 4/44 ticker samples matching all OHLC values on the compared date, with inconsistent volume ratios. This is not sufficient for source equivalence.
- Public Stock Summary workbook fields are a possible public-source fixture, but multiple dates/tickers, unit semantics, and reuse terms must be evidenced before accepting it as a canonical OHLCV source.

## 7. Next acceptance gate before any STAGING import

1. Obtain a publicly accessible dated OHLCV fixture under its published access/reuse terms; no payment, outreach, or special access.
2. Record checksum and source metadata.
3. Reconcile several dates across a representative ticker sample, including corporate-action cases and zero-volume sessions.
4. Validate OHLC price basis, volume units, missing-date behavior, and any value/frequency fields independently.
5. Run the new offline coverage function on an exported, reviewed dataset and publish per-stock freshness/depth distributions.
6. Require the full-universe candidate list to pass security admission separately; OHLCV coverage does not establish ordinary-share class.
7. Only after evidence is accepted, prepare a STAGING-only import proposal and wait for separate explicit owner approval before any database read/write/ETL action.

## 8. Safety statement

No database was queried or modified for this 2026-12-28 coverage step. No ETL or backfill ran. No schema migration, scheduler activation, Production deployment, PR merge, paid data acquisition, or institutional/vendor outreach occurred. The 2026-12-07 and 2026-12-23 numbers above are historical audit observations carried forward with their dates and scope explicitly identified.
