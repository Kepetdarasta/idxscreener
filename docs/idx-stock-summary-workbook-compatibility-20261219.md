# IDX Stock Summary workbook compatibility and date reconciliation
**Review date:** 2026-12-19  
**Working branch:** `feature/hybrid-preview-foundation`

## 1. Inputs and scope

Offline review used the owner-supplied files:

- `Ringkasan Saham-20261216.xlsx`
- `Stock Summary-20261218.xlsx`
- `Daftar Saham  - 20261219.xlsx`

The 16 December workbook uses Indonesian labels for several fields, while the 18 December workbook uses English labels. This review validates workbook structure, code sets, dates, and basic value consistency only. It does not establish security class, official trading-lot units, foreign-flow definitions, API semantics, or data-use permissions.

No network collector, ETL, SQL write, schema change, or database mutation was used.

## 2. 16 December and 18 December Stock Summary comparison

| Check | 16 Dec 2026 workbook | 18 Dec 2026 workbook |
|---|---:|---:|
| Data rows | 946 | 946 |
| Unique stock codes | 946 | 946 |
| Duplicate / blank stock codes | 0 / 0 | 0 / 0 |
| Last Trading Date values | 946 × 16 Dec 2026 | 946 × 18 Dec 2026 |
| Volume > 0 | 837 | 834 |
| Volume = 0 | 109 | 112 |
| Volume null / negative | 0 / 0 | 0 / 0 |
| Zero-volume rows with nonzero Frequency | 0 | 0 |
| Zero-volume rows with nonzero High or Low | 0 | 0 |
| Zero-volume rows with missing Close | 0 | 0 |

The two Stock Summary snapshots contain exactly the same 946-code set. The 946th code is `GOTOM`, which is not present in the 19 December Daftar Saham directory. It remains a Stock Summary-only review item and is not added to the universe candidate snapshot.

The 19 December Daftar Saham workbook has 945 unique codes. It matches the earlier 944-code candidate snapshot plus one new candidate, `ANDA`. ANDA is also present in both the 16 and 18 December Stock Summary exports. It was added to the new dated candidate snapshot, but it is not approved as an ordinary share.

## 3. Indonesian workbook header mapping

The 16 December workbook uses these labels, now recognized by the pure workbook parser:

| Canonical parser field | 16 December source header |
|---|---|
| Stock Code | Kode Saham |
| Company Name | Nama Perusahaan |
| Last Trading Date | Tanggal Perdagangan Terakhir |
| Previous | Sebelumnya |
| High | Tertinggi |
| Low | Terendah |
| Close | Penutupan |
| Change | Selisih |
| Value | Nilai |
| Frequency | Frekuensi |

Fields already shared by both workbooks retain their existing names. Conflicting English and Indonesian aliases for the same field are rejected instead of silently choosing one.

The parser supports Indonesian month labels, including `Des` and `Desember`. It retains raw workbook cells under `source_fields`, records the explicit filename-derived `snapshot_date`, and stores `Last Trading Date` separately as `last_trading_date`. It does not infer the snapshot date from a row.

Offline structural validation of the complete 16 December workbook succeeded: 946 rows parsed, 946 unique codes, and the normalized `last_trading_date` set was exactly `2026-12-16`. Of those rows, 837 had positive volume and 109 had zero volume.

## 4. Daily share-count fields are not immutable master attributes

Between the 16 and 18 December exports, `Listed Shares` changed for six common codes: INET, ISAP, LPKR, MANG, PACK, and PRDA. `Tradeble Shares` changed for seven: those six plus SUPA.

Notable raw differences include:

- PRDA `Listed Shares`: 937,500,000 on 16 December versus 4,687,500,000 on 18 December.
- SUPA `Tradeble Shares`: 18,081,906,569 on 16 December versus 33,558,047,450 on 18 December.

These values are preserved as source observations. The changes are not explained or reconciled by these workbooks alone; they must not be treated as a verified corporate-action explanation or as proof of free float.

## 5. Foreign and non-regular fields

Both daily workbooks contain `Foreign Sell`, `Foreign Buy`, `Non Regular Volume`, `Non Regular Value`, and `Non Regular Frequency`. Their labels and values are retained by the parser. This comparison does not establish units, calculation rules, participant scope, or whether these fields map to a canonical investor-flow feed. They must not yet be treated as validated Foreign Flow Analysis inputs.

## 6. New dated source artifacts

The following files are added without overwriting their 13 December predecessors:

- `data/universe/idx_universe_codes_20261219.csv`: 945 unique candidate codes, equal to the 13 December 944-code list plus ANDA.
- `data/universe/idx_company_metadata_20261219_reconciled.csv`: prior 944-code metadata carried forward, with 19 December observations applied to PYFA, MBMA, BWPT, and INKP, and ANDA appended. PYFA is recorded as Pengembangan; MBMA as Utama; BWPT and INKP remain blank for listing board in the 19 December export.
- `data/universe/idx_security_evidence_review_register_20261219.csv`: 945 candidates; every row remains `REVIEW_REQUIRED` for instrument class. Each code is separately recorded as `ACTIVE_LISTED` with per-code evidence referencing the 19 December IDX Daftar Saham snapshot and the official IDX Daftar Saham URL. This evidence establishes inclusion in the dated listed-share directory only; it does not establish ordinary/preferred class or current trading/suspension status.

The metadata artifact is explicitly reconciled from dated source observations; it is not a raw copy of the workbook. The old 13 December snapshots remain unchanged.

## 7. Admission and screening decisions remain unchanged

- No row is admitted as an ordinary share from these workbook fields.
- The 19 December Daftar Saham roster is used as dated evidence for `ACTIVE_LISTED` membership for its 945 codes; it is not a trading-status or instrument-class source.
- No current listing status is inferred from the listing-board field alone.
- `GOTOM` remains outside the directory-derived candidate list pending issuer/security reference review.
- The current 944-code evidence set is not silently rewritten; the 945-code snapshot has its own dated register.
- `DEFAULT_UNIVERSE` remains LQ45 until a reviewed ordinary-share allowlist exists.
- Daily screening Policy A still requires a candle on the exact screening date with volume greater than zero. Zero-volume observations may be retained as raw data but are not active indicator sessions.

## 8. Safety and deployment boundary

No ETL was executed. No Neon STAGING or Production data was written or migrated. Production configuration was not changed. The scheduled daily ETL trigger remains paused as previously approved; manual dispatch remains separately available. PR #3 remains Draft and unmerged.
