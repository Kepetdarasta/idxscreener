# IDX Official Security Master Data Source Assessment — 2026-12-27

## Finding

The official IDX Data Services Catalogue & Pricelist 2027 lists the following fields in its equity market-data products:

### Stock Data
- Stock Code
- Stock Name
- Security Type
- Sub Sector
- IPO Price
- Base Price
- Listed Shares
- Tradable Listed Shares
- Shares per Lot
- Remark2
- Weight

### Stock Summary
- Stock Code
- Board Code
- Previous Price
- Highest Price
- Lowest Price
- Closing Price
- Price Change
- Traded Volume
- Traded Value
- Number of Trades
- Opening Price
- Best Bid Price / Volume
- Best Offer Price / Volume
- Security Status

Source: IDX Data Services Catalogue & Pricelist 2027, equity delayed order product description, page 5:
https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf

Official service page:
https://www.idx.id/en/products/idx-data-services/

The IDX service page states that its market data is distributed through direct and indirect connections, including real-time, delayed, end-of-day and log data products. The catalogue also indicates that indirect-connection data is acquired through an IDX-authorized redistributor. The 2027 catalogue and updated general terms are announced as effective from 1 January 2027.

## Implication for IDX Screener

The required security-master dimensions appear to exist in official IDX market-data products. This is a stronger route than trying to infer security class from the public Daftar Saham workbook or relying on unverified public endpoints.

However, the catalogue field names alone do not provide:
- the actual allowed values / enumeration for `Security Type`;
- whether each value maps cleanly to ordinary, preferred, ETF, REIT, EBA, or another instrument class;
- the allowed values and exact lifecycle semantics for `Security Status`;
- effective-date and delisting/suspension handling rules;
- API/file schema, delivery frequency, historical coverage, or stable security identifiers;
- the contractual rights to store, transform, display, or redistribute the received fields and derived data.

No field values or security classifications are inferred from the catalogue.

## Adapter contract to implement after authoritative sample is obtained

1. Preserve raw source payload, retrieval timestamp, source product, and checksum.
2. Require non-empty Stock Code, Security Type, Board Code, and Security Status where the selected product contract promises them.
3. Normalize Security Type through an explicit, reviewed mapping table. Unknown values must map to `UNKNOWN` and remain excluded from the ordinary-share allowlist.
4. Normalize Security Status through a separately reviewed mapping. Do not equate suspension with delisting.
5. Preserve Board Code independently from security class and trading status.
6. Store source effective date separately from retrieval date.
7. Reject duplicate/conflicting security identifiers and incomplete source snapshots; never replace the current master with a partial response.
8. Build a dated diff for new listing, delisting, ticker/name changes, board changes, security-type changes, and status changes.
9. Produce a dry-run import plan first. Any staging write must be separately authorized and tested; Production remains untouched.
10. Keep daily OHLCV eligibility separate: exact screening-date candle with volume > 0 (Policy A).

## Required vendor clarification

Before implementation, obtain from IDX Data Services or an IDX-authorized redistributor:

- a sample Stock Data + Stock Summary file/API payload;
- the data dictionary and all enumerated Security Type values;
- the data dictionary and all enumerated Security Status values;
- the meaning and permitted values of Board Code;
- stable identifier and effective-date semantics;
- delivery frequency and historical backfill availability;
- applicable licence, storage, transformation, display, and redistribution rights for this intended private screener use.

Official contact shown in the IDX catalogue: idxdata@idx.co.id.

## Current project state and guardrails

- The dated public Daftar Saham workbook snapshot has 945 unique candidate codes.
- All 945 candidates remain `REVIEW_REQUIRED` for instrument class.
- The Neon integration Preview master currently contains 45 active stock rows; all 45 overlap the 945-code candidate snapshot.
- Therefore 900 candidates are not in the current master. This is a measured coverage gap, not permission to import them.
- `config.py` still defines `DEFAULT_UNIVERSE = LQ45`; `run_screening.py` defaults to the LQ45 preset. This is a known legacy CLI behavior and must not be represented as full-universe readiness.
- Do not silently replace LQ45 with the 945 unverified candidates. Do not change the default until a verified ordinary-share master and its data coverage have passed staging tests.
- ETL schedule remains paused. No ETL, Neon write, Production change, PR merge, or Production deployment was performed for this assessment.

## Conclusion

The next reliable implementation dependency is an authoritative sample and data dictionary for the licensed IDX Security Type / Security Status fields. Once received, implement and test the mapping adapter and dry-run admission plan. Until then, retain the fail-closed gate and explicitly label the current CLI default as LQ45 rather than claiming full-universe screening.
