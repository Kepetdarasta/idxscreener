# Neon STAGING OHLCV source reconciliation — 19 December 2026
**Scope:** SELECT-only Neon Preview audit and offline comparison against the supplied 16 December IDX workbook  
**Working branch:** `feature/hybrid-preview-foundation`  
**No ETL, schema migration, or database write was performed.**

## 1. Executive decision

The current `daily_ohlcv` data must not be treated as a fully reconciled canonical representation of official IDX daily market data.

The 16 December cross-check covers all 44 tickers present in both the Neon Preview snapshot and the owner-supplied `Ringkasan Saham-20261216.xlsx`:

- No database volume equals the IDX workbook volume.
- Database-to-workbook volume ratios range from 16.6% to 86.3%, with a median of 43.9%. The differences are not a fixed factor of 100.
- All 44 opening prices match; only 41 highs, 19 lows, and 7 closes match exactly. Just 4 tickers match all four OHLC fields exactly.
- Every Neon row has `value=0` and `frequency=0`, while every matching workbook row has positive `Nilai` and `Frekuensi`.
- For the workbook, `Nilai / Volume` falls within that ticker's daily low-high price range in all 44 cases. Dividing by `Volume × 100` produces no in-range cases. This strongly supports the workbook's Volume being expressed in shares rather than lots for this sample. This is an arithmetic cross-check, not a substitute for IDX's formal field dictionary.
- In all Preview history, `frequency=0` for 4,447 of 4,447 rows. `value=0` for 2,399 rows. Of the 2,048 positive-value rows, 1,994 (97.4%) equal `round(close_price × volume)` exactly. This indicates the historical positive `value` field is predominantly a close-times-volume estimate rather than a separately validated official traded-value field.

**Decision:** Keep volume unit and persisted-row source provenance as unknown. Do not normalize by 100. Do not use `value` or `frequency` as actual traded value or transaction counts. Do not backfill or change the schema until a separately reviewed and approved Preview-only plan exists.

## 2. Sample and matching method

- IDX workbook: `Ringkasan Saham-20261216.xlsx`, Sheet1, 946 unique stock codes, `Tanggal Perdagangan Terakhir = 16 Des 2026`.
- Neon source: `public.daily_ohlcv`, `trade_date = 2026-12-16`, 44 rows.
- Matching set: exact uppercase stock-code intersection, 44 of 44 Neon rows.
- No row was joined by row order or company name.
- Compared fields: Open, High, Low, Close, Volume, Value and Frequency.
- Workbook fields: `Open Price`, `Tertinggi`, `Terendah`, `Penutupan`, `Volume`, `Nilai`, `Frekuensi`.
- Neon fields: `open_price`, `high_price`, `low_price`, `close_price`, `volume`, `value`, `frequency`.

This is a same-date comparison of two distinct data sources. It does not assume either provider is automatically authoritative for every field or that differing observations are necessarily an error in one provider.

## 3. OHLC price comparison

| Field | Exact matches | Tickers compared |
|---|---:|---:|
| Open | 44 | 44 |
| High | 41 | 44 |
| Low | 19 | 44 |
| Close | 7 | 44 |
| All four OHLC fields | 4 | 44 |

For the 37 closing-price mismatches, Neon close relative to the IDX workbook close had:
- minimum: -1.71%;
- median: +0.43%;
- maximum: +2.11%.

The fact that all openings match while only seven closing values match means the differences cannot be explained by one simple price-unit conversion.

The current repository's `etl_pipeline.py` calls `yfinance.download(..., auto_adjust=True)`. The yfinance API documentation says this option adjusts all OHLC automatically. However, the database has no source or adjustment provenance at row level. Consequently, this audit cannot prove that each existing Neon row was written by that exact code path, nor can it attribute the observed per-field differences solely to auto-adjustment. A same-date comparison to an authorized official sample across more dates and corporate-action events is still required.

Do not mix adjusted and unadjusted histories within one canonical price series. The chosen adjustment policy must be explicit, versioned, and consistently applied.

## 4. Volume unit and scale comparison

Across the 44 matching tickers:
- Exact database/IDX workbook volume matches: 0.
- Database volume divided by IDX workbook volume: median 0.4388; minimum 0.1661; maximum 0.8633.
- No ticker matches a simple 100x or 1/100x conversion.

The dispersion is inconsistent with one universal lot/share multiplier. It is therefore not safe to fix the mismatch by multiplying or dividing all historical values by 100.

### Workbook arithmetic check

For each of the 44 IDX workbook records, the expression `Nilai / Volume` lies between the row's `Terendah` and `Tertinggi`. For none of the 44 records does `Nilai / (Volume × 100)` fall in that range.

This supports the interpretation that the 16 December workbook's Volume field is a count of shares for this sample. The formal field definition and unit should still be obtained from IDX.

Yahoo Finance's public yfinance documentation describes its Volume field only as part of the downloaded OHLCV data and does not specify IDX-specific lot semantics. Thus the Yahoo volume unit is not independently confirmed by the documentation retrieved in this review. The current ETL copies this field directly to Neon without a conversion, and the database comment stating that it stores lots is not evidence of what the source delivered.

## 5. Value and frequency provenance

The Preview table aggregate shows:
- 4,447 / 4,447 rows have `frequency=0`.
- 2,399 / 4,447 rows have `value=0`.
- 2,048 rows have `value>0`.
- 1,994 of those 2,048 positive-value rows equal `round(close_price × volume)` exactly.
- The remaining 54 positive-value rows differ from that estimate and have no row-level provenance explaining the difference.

The current `etl_pipeline.py` code writes `value=0` and `frequency=0` because those values are unavailable from its yfinance request. Existing rows with positive `value` therefore cannot be assigned to that code path without further evidence. The `created_at` field identifies insertion time, not provider or calculation method.

On 16 December, every matching IDX workbook record has positive `Nilai` and `Frekuensi`; every Neon record has zeros for both fields.

Treat these values as unavailable or estimated until provenance is explicitly confirmed:
- `value=0` from the current writer means not supplied by that ingest path, not no trading.
- `frequency=0` from the current writer means not supplied by that ingest path, not zero transactions.
- A positive `value` that equals `close_price × volume` is a proxy estimate. It must not be labelled or used as official Traded Value / turnover.

This prevents false conclusions in liquidity scoring, turnover ranking, foreign-flow and broker analysis.

## 6. Source and schema facts

The Preview `daily_ohlcv` table currently has no columns for:
- source provider or product;
- retrieval timestamp;
- raw source payload/file hash;
- volume unit and evidence;
- price adjustment mode and effective adjustment version;
- value provenance (`official`, `estimated`, or `unavailable`);
- frequency provenance (`official` or `unavailable`).

Existing column comments state that volume is in lots (1 lot = 100 shares), value is transaction value in rupiah, and frequency is daily transaction count. These comments describe intent, but the audit proves that source and field semantics are not represented in each persisted row.

## 7. Recommended canonical data contract (design only)

A future reviewed design should retain raw provider observations and explicit provenance. Do not implement the migration without separate approval.

### Required provenance per ingestion batch or row

- `provider`: e.g. `yahoo_finance` or licensed IDX / authorized redistributor product identifier.
- `retrieved_at`: timezone-aware UTC timestamp.
- `source_snapshot_date` and `trade_date`: separate dates.
- `source_reference`: file name, provider request reference, or dataset release identifier.
- `raw_payload_hash`: checksum where retaining a raw source file is permitted.
- `price_adjustment`: `adjusted`, `unadjusted`, or `unknown`.
- `volume_unit`: `shares`, `lots`, or `unknown`, with field-dictionary evidence.
- `value_source`: `official_traded_value`, `estimated_close_times_volume`, or `unavailable`.
- `frequency_source`: `official_number_of_trades` or `unavailable`.

### Required value semantics

- Missing/unavailable values must be distinguishable from genuine numeric zero.
- Do not encode unavailable value/frequency as a market observation of zero.
- If database compatibility requires NOT NULL columns, use an explicit availability/provenance flag in the reviewed schema design rather than silently treating zero as true.
- Keep official turnover and any derived `close × volume` estimate in separate fields or clearly separate data products.
- Indicators that use volume must carry the selected source and unit through their calculation/reporting contract.

### Suggested source hierarchy

1. For official traded volume, traded value, number of trades, board, and security status: request the IDX Equity Delayed Order sample/data dictionary or a suitable licensed IDX Equity EoD product. The 2027 catalogue lists `Security Type`, `Shares per Lot`, `Traded Volume`, `Traded Value`, `Number of Trades`, and `Security Status` for IDX Equity Delayed Order.
2. Use Yahoo Finance only for the exact fields whose provider semantics, price-adjustment policy, volume unit and permitted use have been tested and accepted. It does not provide the official traded value/frequency fields used in the current IDX workbook.
3. Do not infer provider units or fill missing official fields by calculating `Close × Volume`.

## 8. Acceptance gates before resuming any OHLCV write

1. Obtain written IDX field definitions for traded volume, traded value, number of trades, shares per lot, price adjustment/corporate-action behavior, security status and allowed use.
2. Obtain a licensed/authorized data sample for multiple dates and a cross-section of tickers, including corporate-action events.
3. Compare all OHLC, volume, value and frequency fields by code/date, document tolerances and exceptions, and preserve the source payload.
4. Decide whether technical price indicators use adjusted or unadjusted prices. Never mix modes within one series.
5. Decide the volume unit from provider field definitions and reconciled sample—not from divisibility or an assumed lot multiplier.
6. Design a migration/backfill plan that separates observed values, estimates, and unavailable fields. Review and approve it separately before any Preview write.
7. Re-run full data-quality gates after a separately authorized Preview backfill. Production remains out of scope.

## 9. References

- IDX Data Services Catalogue & Pricelist 2027, IDX Equity Delayed Order product and field list (page 05): https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=7
- IDX Data Services Catalogue & Pricelist 2027, Display / Non-Display usage definitions (page 01): https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=3
- yfinance `download` reference, `auto_adjust` parameter: https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html
- Owner-supplied `Ringkasan Saham-20261216.xlsx` (offline workbook comparison).

## 10. Safety boundary

This audit used only the dedicated Neon Preview read-only role and owner-supplied workbooks. No database write, schema migration, ETL execution, credential change, Production access, or PR merge was performed.
