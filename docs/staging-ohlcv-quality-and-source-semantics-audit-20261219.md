# Neon STAGING OHLCV quality and source-semantics audit
**Audit date:** 2026-12-19  
**Branch:** `feature/hybrid-preview-foundation`  
**Connection:** Neon Preview branch, database `neondb`, role `hybrid_preview_ro`  
**Mode:** SELECT-only; no writes or migrations

## 1. Read-only table snapshot

| Metric | Result |
|---|---:|
| Rows in `daily_ohlcv` | 4,447 |
| Distinct tickers | 45 |
| Distinct trading dates | 100 |
| First / latest date | 2026-06-22 / 2026-12-16 |
| Positive-volume rows | 4,438 |
| Zero-volume rows | 9 |
| Null / negative volume rows | 0 / 0 |
| Non-positive OHLC price rows | 0 |
| Invalid high/low OHLC relationships | 0 |
| Duplicate `(stock_code, trade_date)` keys | 0 |

The snapshot is small and incomplete relative to the 945-code candidate directory. It is not full-universe OHLCV coverage. On 16 December there are 44 database rows, all with positive volume; this is not the same thing as having data for the full candidate universe.

## 2. Schema and comments

The `daily_ohlcv` table has these stored columns:
- `stock_code`, `trade_date`
- `open_price`, `high_price`, `low_price`, `close_price`
- `volume`, `value`, `frequency`
- `id`, `created_at`

There is no provider/source identifier, source retrieval timestamp, price-adjustment flag, or volume-unit column in the table.

Current PostgreSQL column comments say:
- `volume`: volume in lots (1 lot = 100 shares)
- `value`: transaction value in rupiah
- `frequency`: number of transactions in a day

The comments describe intended semantics but do not establish what was actually ingested.

## 3. Current ETL writer semantics

The repository's `etl_pipeline.py` `fetch_and_save_ohlcv` implementation currently:
- requests Yahoo Finance symbols with the `.JK` suffix;
- calls `yf.download(..., auto_adjust=True, ...)`;
- copies the returned `Volume` field directly into the database as an integer, without a lot/share conversion;
- writes `value=0` and `frequency=0` because these values are unavailable from that yfinance call.

The writer therefore does not substantiate the database comment that volume is stored in lots. The actual Yahoo volume unit remains unknown until reconciled to a documented provider definition and a trusted source sample. Do not infer units from whether a number is divisible by 100.

The price adjustment behavior of this writer is explicit: `auto_adjust=True`. However, because the database stores no source/adjustment provenance, individual persisted rows cannot be reliably attributed to a provider or adjustment mode from table columns alone. The separate `SourceProvenance.neon_staging_daily` contract correctly leaves persisted volume unit and price adjustment as unknown.

## 4. Value and frequency completeness

Across all 4,447 rows:
- `value > 0`: 2,048 rows
- `value = 0`: 2,399 rows
- `frequency > 0`: 0 rows
- `frequency = 0`: 4,447 rows

Positive `value` observations run from 22 June 2026 through 2 October 2026. The subsequent database dates have zero value and zero frequency. This is consistent with the current yfinance writer's explicit zero placeholders, but the absence of provider provenance means the complete historical source lineage is not proven.

### Same-date cross-check against the 16 December IDX workbook

For 16 December 2026:
- Neon contains 44 ticker rows.
- All 44 Neon rows have `value=0` and `frequency=0`.
- All 44 same-code rows in the owner-supplied IDX `Ringkasan Saham-20261216.xlsx` have positive `Nilai` and positive `Frekuensi`.

Examples:
- AALI: Neon `value=0`, `frequency=0`; IDX workbook `Nilai=17,892,695,000`, `Frekuensi=1,306`.
- ACES: Neon `value=0`, `frequency=0`; IDX workbook `Nilai=8,028,269,600`, `Frekuensi=1,890`.

Consequently, zero values in these Neon fields must be treated as unavailable/not supplied by the current ingest path, not as zero trading activity. These columns are not suitable for turnover, transaction-frequency, broker, or foreign-flow conclusions in their current state.

## 5. OHLC and volume cross-check observations

The 16 December workbook and Neon share the same 44 ticker codes for that date, but example observations are not numerically identical:
- AALI: Neon close 9,450 versus workbook close 9,525; Neon volume 1,258,400 versus workbook volume 1,892,000.
- ACES: Neon close 368 versus workbook close 366; Neon volume 10,062,600 versus workbook volume 21,740,200.

The current ETL's `auto_adjust=True` is a relevant explanation to test for price differences, but this audit does not prove the exact reason for each difference. Provider coverage, market segment, corporate-action adjustment and volume unit must be reconciled separately. These examples are a reason not to treat the stored data as an exact replica of the IDX summary export.

## 6. Implications for modules

- Price-based indicators may continue to be evaluated against the persisted provider series only with the adjusted/unadjusted limitation disclosed and consistently handled.
- Absolute turnover, liquidity value, transaction frequency, broker summary, and foreign-flow calculations must not consume zero-filled `value` or `frequency` as if those were true zero observations.
- Relative volume features must carry a documented unit/provider contract; no assumption that the persisted `volume` column is lots is permitted.
- The 45-ticker STAGING sample cannot establish full-universe readiness or 400-session swing-history readiness.
- Policy A remains unchanged: raw zero-volume bars may be stored, but indicator sessions and exact-date screening eligibility require positive volume.

## 7. Required remediation before relying on these fields

1. Obtain the authorized IDX/yfinance field dictionary and establish the meaning/unit of volume for the precise provider product used.
2. Decide and document a canonical price policy: adjusted or unadjusted; preserve corporate-action provenance.
3. Add explicit source/provenance and unit/adjustment metadata through a separately reviewed migration after approval.
4. Represent unavailable value/frequency as missing (or with an explicit availability flag), not as a genuine zero. Do not rewrite existing rows until a backfill/reconciliation plan is reviewed.
5. Reconcile a sample over multiple dates and tickers against authorized official IDX data, including corporate-action dates.
6. Only after approval, design a Preview-only, idempotent remediation/backfill plan. No such write is performed in this audit.

## 8. Safety boundary

This audit used the dedicated read-only role on Neon Preview. No production connection, database write, schema migration, ETL run, credential change, or PR merge was performed.
