# IDX Directory and Stock Summary workbook reconciliation
**Review date:** 2026-12-19  
**Working branch:** `feature/hybrid-preview-foundation`  
**Inputs supplied by project owner:**  
- `Daftar Saham  - 20261219.xlsx`
- `Stock Summary-20261218.xlsx`

## 1. Scope and method

Both uploaded Excel workbooks were inspected offline. The review checked sheet dimensions, exact headers, row numbering, code uniqueness, set overlap, listing-board values, share-count consistency, and daily volume counts. No network collector, ETL, SQL write, or database change was used to process these files.

The results below describe only the two supplied workbook snapshots. They do not prove instrument class, current listing status, licensed redistribution rights, or completeness of any historical OHLCV dataset.

## 2. Daftar Saham — 19 December 2026

- Sheet: `Sheet1`
- Used range: `A1:F946`
- Headers: `No`, `Kode`, `Nama Perusahaan`, `Tanggal Pencatatan`, `Saham`, `Papan Pencatatan`
- Data rows: 945
- Sequence numbers: 1–945, complete
- Unique non-empty codes: 945
- Blank codes: 0
- Duplicate codes: 0
- No Security Type / ordinary-vs-preferred field exists in this workbook.

### Listing board distribution

| Listing board | Rows |
|---|---:|
| Pengembangan | 602 |
| Utama | 255 |
| Pemantauan Khusus | 43 |
| Akselerasi | 43 |
| Blank / unavailable | 2 |
| **Total** | **945** |

The two records with blank listing board are:
- `BWPT` — Eagle High Plantations Tbk.
- `INKP` — Indah Kiat Pulp & Paper Tbk.

This newer workbook has populated board values for PYFA and MBMA; the prior 2026-12-13 metadata snapshot had listed-board gaps for BWPT, PYFA, and MBMA. Keep the prior snapshot immutable and treat this as a later observation. BWPT and INKP remain unresolved for board metadata in this export.

Board data does not establish ordinary-share class. The 945 rows must not be mass-approved as ordinary shares from this workbook alone.


### Change versus the 13 December candidate snapshot

The 19 December Daftar Saham workbook was reconciled against the repository's `data/universe/idx_universe_codes_20261213.csv` candidate snapshot (944 unique codes):
- Prior candidate count: 944.
- 19 December official directory count: 945.
- New code in the 19 December workbook: `ANDA`.
- Prior candidate codes absent from the 19 December workbook: none.
- The prior 944-code candidate set is retained in full; the directory adds one new source candidate.

This is a source-universe delta only. `ANDA` is not automatically admitted to the ordinary-share allowlist; class and current listing-status evidence still have to be independently reviewed.

## 3. Stock Summary — 18 December 2026

- Sheet: `Sheet1`
- Used range: `A1:AB947`
- Data rows: 946
- Sequence numbers: 1–946, complete
- Unique non-empty codes: 946
- Blank codes: 0
- Duplicate codes: 0
- All 946 records show `Last Trading Date = 18 Dec 2026`.
- The workbook headers include daily price, volume, value, frequency, listed/tradeable shares, Foreign Sell/Buy, and Non Regular activity fields.

### Volume observations

| Observation | Rows |
|---|---:|
| Volume > 0 | 834 |
| Volume = 0 | 112 |
| Volume is null | 0 |
| Volume < 0 | 0 |
| **Total** | **946** |

For the 112 zero-volume rows:
- Frequency is also zero.
- High and Low are zero.
- Close is populated.
- Foreign Buy and Foreign Sell are zero.

This is consistent with the need to keep price/reference observations separate from active-volume sessions. Do not count zero-volume records as active indicator sessions under Policy A.

The workbook field `Last Trading Date` is not renamed to the canonical Stock Summary API field `Date` by this review. Its exact semantics need a field-level definition before the Excel workbook is treated as a canonical daily observation table. The filename date and the column label are retained as source context.

## 4. Code reconciliation

- Daftar Saham contains 945 unique codes.
- Stock Summary contains 946 unique codes.
- All 945 Daftar Saham codes are present in Stock Summary.
- Stock Summary has one additional code: `GOTOM` — `MVS GoTo Gojek Tokopedia Tbk.`
- Daftar-only codes: 0.
- Stock Summary-only codes: 1 (`GOTOM`).

The extra `GOTOM` row is not automatically added to the issuer/security master. It requires verification against an official instrument reference and must not be silently interpreted as a duplicate, class, or ordinary share.

## 5. Share-count cross-check

For all 945 codes shared between the files:
- Daftar Saham `Saham` exactly matches Stock Summary `Listed Shares`.
- Stock Summary `Tradeble Shares` is equal to `Listed Shares` for 909 codes.
- `Tradeble Shares` is lower than `Listed Shares` for 36 codes.
- No shared code has `Tradeble Shares` greater than `Listed Shares`.

This is a strong cross-file consistency check for the listed-share count, but it does not verify ordinary/preferred class, share-lot conversion, free float definition, or a license to reuse the data.

## 6. Parser implications

### Directory parser

The actual workbook headers contain spaces:
- `Nama Perusahaan`
- `Tanggal Pencatatan`
- `Papan Pencatatan`

The existing pure directory parser was extended with these exact header aliases. Tests were added to check that the actual workbook header vocabulary normalizes correctly and that a missing board remains null and unverified. The parser must continue to leave `instrument_type` unset and `instrument_type_status=REVIEW_REQUIRED`.

### Stock Summary parser

The existing `src/universe/idx_stock_summary.py` parser targets a provisional DataTables JSON response contract, with `StockCode` and `Date` fields. The uploaded Excel uses `Stock Code` and `Last Trading Date`. These are different data contracts.

Do not coerce `Last Trading Date` into a market-observation `Date` without an official field definition. A separate workbook-export adapter or an explicit, reviewed mapping is needed before this workbook format is parsed into canonical market observations.

### Data-use boundary

The owner-supplied exports were used only for local, offline validation. No workbook contents were uploaded or copied into the repository as source data. Before an automated production feed or user-facing redistribution is implemented, confirm the applicable IDX data-service terms and permissions.

## 7. Decisions and next work

1. Retain all 945 Daftar Saham codes as source candidates, not approved ordinary-share master members.
2. Keep BWPT and INKP listing-board metadata unresolved.
3. Review `GOTOM` separately against an instrument-level official reference.
4. Preserve the `Saham = Listed Shares` consistency result as a reconciliation check, not proof of instrument class.
5. Keep zero-volume Stock Summary observations out of indicator-session counts under Policy A.
6. Obtain field definitions and allowed-use confirmation for Stock Summary, Security Type, Board Code, Security Status, and daily OHLCV before live adapter implementation.
7. Continue to require per-code evidence for ordinary-share class and independently verified active listing status.

## 8. Safety and execution

- ETL automatic schedule on `main` was paused by the project owner's explicit approval on 2026-12-19; manual dispatch remains available.
- No ETL was run for this workbook review.
- No Neon STAGING or Production writes, schema changes, or role changes were performed.
- No Production database or Production Vercel setting was accessed.
- PR #3 remains Draft and unmerged.
