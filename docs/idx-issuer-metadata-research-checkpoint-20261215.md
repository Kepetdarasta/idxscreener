# IDX issuer metadata and security-class research checkpoint — 2026-12-15

## Scope

Read-only public-source research for the IDX Screener candidate universe. This checkpoint focuses on the three rows whose `listing_board` value was blank in the 2026-12-13 IDX workbook: BWPT, PYFA, and MBMA.

No database connection, database write, ETL execution, production deployment, merge, or admission-gate change was performed.

## Findings

### Official IDX source structure

- IDX's `Daftar Saham` page exposes the columns code, company name, listing date, shares, and listing board. The rendered public table does not expose a per-code ordinary/preferred instrument-class field.
  - https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- IDX's `Stock Screener` page exposes company, code, sector/subsector/industry, indices, financial ratios, and market capitalization. It does not expose ordinary/preferred instrument class or listing board as a column.
  - https://www.idx.co.id/id/investhub/stock-screener/
- IDX's listed-company profile directory lists codes, company names, and listing dates. The search-rendered directory alone does not provide the missing board values or a per-code share-class field.
  - https://www.idx.co.id/id/perusahaan-tercatat/profil-perusahaan-tercatat

These public pages are useful discovery/metadata sources, but they do not, as currently rendered, satisfy the project's strict per-security class-evidence requirement.

## Three missing listing-board rows

| Code | Research result | Decision |
|---|---|---|
| BWPT | An issuer annual-report attachment hosted by Stockbit identifies PT Eagle High Plantations Tbk, ticker BWPT, and says its shares have been listed/traded on IDX since 27 October 2009. This source does not establish the current listing board or explicitly label the instrument class as ordinary/common. https://emitten-announcement.stockbit.com/attachments/f-31872483-0_AnnualReport2024-BWPT-att3.pdf | Keep listing_board blank; do not approve class or current listing status from this evidence alone. |
| PYFA | An IDX-hosted issuer announcement identifies PT Pyridam Farma Tbk and ticker PYFA, and links to the issuer's IDX company-profile page. It is an announcement about a bond offering advertisement, not evidence of the equity listing board or ordinary/preferred class. https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/From_EREP/202611/b718e5ea7d_24c3a12030.pdf | Keep listing_board blank; do not approve class or current listing status from this evidence alone. |
| MBMA | An IDX-hosted document found in search mentions MBMA and its ISIN in a securities portfolio table, but it is not a current issuer listing-board record or a security-class declaration. https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/From_EREP/202611/174d4e4236_ecb260966f.pdf | Keep listing_board blank; do not approve class or current listing status from this evidence alone. |

## Security-class conclusion

The official IDX Stock Screener and Daftar Saham pages do not expose the needed per-code class field. Aggregate Common/Other totals cannot be used to label individual tickers. A company being listed, having a ticker, appearing in a stock screener, or having an ISIN is not by itself sufficient evidence that the specific instrument is an ordinary share.

The existing fail-closed admission rule remains unchanged:
- `instrument_type == ORDINARY_SHARE`
- `instrument_type_status == ORDINARY_SHARE_VERIFIED`
- `ordinary_share_verified is True`
- `listing_status == ACTIVE_LISTED`
- `listing_status_verified is True`

Class evidence and current listing-status evidence must be separately sourced and reviewed. Missing board metadata remains blank/pending; it must not be guessed from company profile, sector, or ticker.

## Next research path

1. Obtain a machine-readable official IDX issuer/security reference that explicitly maps each listed security code to its instrument type and current listing board, if IDX makes one publicly available.
2. If no such reference exists, review issuer prospectuses, annual reports, and official corporate disclosures per code; capture exact document references and effective dates.
3. Continue to separate listing board, listing status, trading/suspension status, and instrument class.
4. Only then rerun the existing read-only review-register/import-plan dry-run. No database write is authorized by this checkpoint.
