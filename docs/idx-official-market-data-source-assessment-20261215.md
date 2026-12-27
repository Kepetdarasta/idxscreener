# IDX official market-data source assessment — 2026-12-15

## Objective

Continue read-only source discovery for the 944-candidate IDX universe, with emphasis on (a) reliable trading/listing-status inputs and (b) the missing listing-board metadata for BWPT, PYFA, and MBMA.

## Newly identified official IDX sources

### 1. Stock Summary / Ringkasan Saham

- Indonesian page: https://www.idx.co.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham
- English page: https://www.idx.co.id/en/market-data/trading-summary/stock-summary
- The English page exposes fields including Stock Code, Company Name, Remarks, Previous, Open Price, Last Trading Date, First Trade, High, Low, Close, Volume, Value, Frequency, Index Individual, Listed Shares, Tradeable Shares, and foreign/non-regular trading fields.
- This is a useful candidate source for daily market/trading observations and supporting a separate trading-status assessment.
- It is not, by itself, proof of ordinary-vs-preferred instrument class or listing board.
- A last-trading-date value must not be treated as definitive legal listing status. A listed but suspended security may have an old last trading date; status requires a distinct official listing/suspension/delisting source.

### 2. Special Monitoring Board and Special Notations

- Special Monitoring Board: https://www.idx.co.id/id/perusahaan-tercatat/daftar-efek-pemantauan-khusus
- Special Notations: https://www.idx.co.id/id/perusahaan-tercatat/notasi-khusus
- These are distinct IDX datasets. The former provides code/name/entry date/criterion; the latter provides ticker notation and descriptions.
- The Special Monitoring Board page explicitly notes PT Centex Tbk preferred stock (CNTB) as a preferred-share exception carrying special notation X.
- This supports treating listing board, special notation, trading status, and instrument class as separate attributes. It does not establish that CNTB is the aggregate “Other” security in the November daily statistics.

### 3. IDX-listed issuer disclosures

New issuer-specific IDX disclosures found during this pass:

- BWPT: IDX-hosted issuer announcement identifies Eagle High Plantations Tbk, code BWPT, and reports an interim cash dividend schedule in November 2026. It reports dividend per share and states no convertible equity securities for that dividend event. It does not explicitly identify BWPT's instrument class or current listing board.
  - https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/From_EREP/202611/51e6638467_41d5b2fa57.pdf
- MBMA: IDX-hosted issuer announcement identifies PT Merdeka Battery Materials Tbk, code MBMA, in a November 2026 disclosure. Another IDX-hosted portfolio table lists MBMA with ISIN ID1000188303. Neither item explicitly declares ordinary/preferred class or current listing board.
  - https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/From_EREP/202611/2e015422ac_21d19303c7.pdf
  - https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/From_EREP/202611/174d4e4236_ecb260966f.pdf
- PYFA: IDX-hosted public information confirms the issuer and separate listed debt instruments (including PYFA01 and PYFA01CN3), but the bond-listing information is not evidence of the equity ticker's share class or current listing board.
  - https://www.idx.co.id/id/berita/berita/218851
  - https://www2.idx.co.id/en/market-data/statistical-reports/digital-statistic/monthly/bond-new-issues/new-issues-of-corporate-securities?filter=eyJ5ZWFyIjoiMjAyNCIsIm1vbnRoIjoiMiIsInF1YXJ0ZXIiOjAsInR5cGUiOiJtb250aGx5In0%3D

## Decisions

- Do not fill BWPT, PYFA, or MBMA `listing_board` from inference.
- Do not set any of these tickers to `ORDINARY_SHARE_VERIFIED` based solely on a ticker, ISIN, dividend event, equity-trading mention, or issuer identity.
- Consider Stock Summary as a separate read-only feed for market observations and trading-status evidence, subject to date/freshness and field-level validation.
- Keep listing status, trading/suspension status, listing board, special notation, and instrument class as independent fields.
- The existing fail-closed security admission gate remains unchanged.

## Safe implementation proposal (not implemented)

If the IDX Stock Summary source is later integrated, add a read-only collector that:
1. stores the source URL, retrieval timestamp, source date, and raw response hash;
2. normalizes ticker and market fields without inferring instrument class;
3. records `last_trading_date`, `listed_shares`, `tradeable_shares`, and `remarks` as market observations;
4. treats missing/stale data as unknown;
5. never changes `instrument_type`, `listing_status`, or master membership automatically;
6. has fixture-based tests for pagination, duplicate tickers, stale source date, missing fields, and suspended/no-trade cases.

No collector, database migration, DB write, ETL execution, production change, merge, or deployment was performed in this research pass.
