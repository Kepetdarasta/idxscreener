# IDX Official Stock-Type Research Follow-up — 2026-12-15

## Research question

Can the IDX public sources map each of the 944 codes in the 2026-12-13
Daftar Saham workbook to the official stock type Common or Other?

## Official sources checked

### 1. IDX Daftar Saham

URL:
https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham

The page reports 1–10 dari 944 and exposes columns:
- Kode
- Nama Perusahaan
- Tanggal Pencatatan
- Saham
- Papan Pencatatan

The page does not expose a stock-type (Common/Other) column in the visible table.

### 2. IDX Daily Statistics, 19 November 2026

URL:
https://www.idx.co.id/Media/gxedowyo/ds_261119.pdf#page=4

Page 4 reports:
- Stocks — By Stock Types — Common: 944
- Stocks — By Stock Types — Other: 1
- Stocks — By Stock Types — All: 945

It also reports board aggregates:
- Main: 291
- Development: 552
- Acceleration: 42
- New Economy: 1
- Watchlist: 59

### 3. IDX Daily Statistics, 20 November 2026

URL:
https://www.idx.co.id/Media/qedkgyt4/ds_261120.pdf#page=4

Page 4 reports the same stock-type counts:
- Common: 944
- Other: 1
- All: 945

Board aggregates are Main 291, Development 552, Acceleration 42,
New Economy 1, Watchlist 59.

### 4. IDX Watchlist Board page

URL:
https://www.idx.co.id/en/listed-companies/list-of-securities-under-special-monitoring/

The page describes the special-monitoring criteria and explicitly mentions
PT Centex Tbk (Preferred Stock — CNTB) as an additional preferred stock
listed on the Watchlist Board with special notation X.

This is a named, issuer/security-specific exception, but CNTB is not in the
944-code 2026-12-13 workbook snapshot. It does not identify the one "Other"
item counted in the November daily statistics, and must not be assumed to be
that same security.

## Conclusion

The official aggregate count of Common (944) numerically matches the 944
unique codes in the 2026-12-13 workbook. However:

1. The sources have different effective dates.
2. The Daily Statistics report does not identify the code counted as Other.
3. The visible Daftar Saham table does not expose stock type.
4. Aggregate equality is not a code-level membership join.
5. CNTB is a separately documented preferred-stock exception and is outside
   this workbook snapshot; no link between CNTB and the Daily Statistics
   "Other" count has been established.

Therefore, no mass classification is permitted. Do not set all 944
candidates to ORDINARY_SHARE_VERIFIED based on matching counts.

## Implementation direction

Keep the fail-closed admission gate. The next data source to investigate is
an official IDX code-level instrument master / security reference or an
issuer-specific official disclosure that explicitly identifies the listed
security class. If IDX does not publish a code-level stock-type field, use
issuer-specific disclosures for unresolved candidates and preserve provenance
per code. Listing status must be verified separately from trading status.

## Safety

This research used public IDX pages/PDFs only. No Neon database access,
database writes, ETL execution, production access, merge, or deployment.
