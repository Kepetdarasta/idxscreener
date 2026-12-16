# IDX Stock Summary Excel fixture validation — 2026-12-16

## Source fixture
- User-supplied workbook: `Ringkasan Saham-20261216.xlsx`
- Sheet: `Sheet1`
- Snapshot/trading date in all rows: 2026-12-16
- Actual columns: 28, matching the 28 headers encoded in `src/universe/idx_stock_summary_excel.py`.
- Observed rows: 946; unique `Kode Saham`: 946.
- Volume-positive rows: 837; volume-zero rows: 109.
- Duplicate tickers: 0.
- Blank cells in the uploaded worksheet: 0.

## Critical anti-delisting rule
This workbook is a daily Stock Summary export, not a delisting register and not an authoritative instrument master.

**Never mark a stock delisted because it is absent from this daily workbook.** A ticker missing from the daily export is reported as `NOT_OBSERVED_IN_THIS_DAILY_EXPORT` only. It remains in the historical candidate/master record until a separate authoritative IDX delisting/listing-status source establishes otherwise. Suspended, illiquid, zero-volume, and no-trade securities must not be deleted from the master merely because they do not appear in a daily trading summary.

New codes in the workbook that are not in the frozen 2026-12-13 baseline are quarantined. They are not automatically admitted as ordinary shares or active listings. Existing baseline codes retain their prior evidence/status; this import adapter does not overwrite or reset that evidence.

## Reconciliation contract
The offline adapter:
1. Validates the exact 28-column header set and sheet rows.
2. Parses Indonesian month abbreviations, including `Des`.
3. Rejects duplicate codes, malformed codes, mixed dates, and header drift.
4. Preserves raw source fields and the original Remarks value.
5. Preserves zero volume as numeric zero; does not turn it into an active session.
6. Compares codes with `data/universe/idx_universe_codes_20261213.csv`.
7. Separates matched baseline codes, new quarantined codes, and baseline codes absent from this daily export.
8. Makes no listing-class decision and performs no database writes.

## Known limitations
- `Remarks` is opaque and is not parsed as a listing-status or delisting signal.
- `Tanggal Perdagangan Terakhir` is the last-trading date shown for each code; it is not automatically a workbook generation timestamp.
- The Excel workbook does not provide ordinary/preferred share classification.
- A code's presence in this file does not independently prove ordinary-share class or current active listing status.
- The baseline 2026-12-13 candidate CSV is a historical comparison set, not an automatically current universe.

## Safety
This is offline parsing/reconciliation only. No Neon STAGING write, production access, ETL run, live endpoint access, or merge was performed.
