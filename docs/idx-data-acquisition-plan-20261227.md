# IDX data acquisition plan for IDX Screener Hybrid — 2026-12-27

## Executive decision

Do not start paid-feed integration or choose a subscription based only on product names. The official IDX 2027 catalogue identifies plausible products for the project's major data gaps, but exact field-level sample files, dictionaries, historical coverage, delivery frequency, redistribution rights, and total cost must be confirmed in writing.

The 2027 catalogue and revised terms are stated by IDX to take effect on **1 January 2027**. The project should request a written quote under the 2027 terms before any commitment.

## Official products mapped to project needs

| Project need | IDX product candidate | Catalogue content that is relevant | What must still be confirmed |
|---|---|---|---|
| Ordinary-share classification, board, status, OHLCV | IDX Equity Delayed Order (authorized redistributor / indirect connection) | Stock Data: Stock Code, Stock Name, Security Type, Sub Sector, Listed Shares, Tradable Listed Shares, Shares per Lot, Remark2, Weight. Stock Summary: Board Code, OHLC, Price Change, Traded Volume, Traded Value, Number of Trades, Security Status. Trade/order data also names broker code and investor type. | Complete code dictionaries for Security Type, Board Code, Security Status, Remark2; effective-date rules; exact units and board scope; whether historical security master snapshots are included; sample files; permitted use/display; quote and delivery mechanism. |
| Broker Summary Analysis | IDX Equity EoD | Catalogue lists Broker Statistics within the product. | Whether broker statistics are per-stock or market-wide; broker-code dictionary; buy/sell volume and value; netting convention; regular/non-regular market split; daily and historical coverage; data rights. |
| Foreign Flow Analysis | IDX Equity EoD; IDX Equity EoD Recapitulation as a narrower alternative | EoD lists Trading Summary by Investor. Recapitulation lists Trading Summary by Investor and Recapitulation. | Whether foreign buy/sell is available per ticker or only aggregate; investor categories and definitions; market segment; volume/value units; whether foreign ownership or daily flow is included; sample and historical depth. |
| Fundamental Analysis and Financial Ratios | IDX Data Reference for Enterprise | Financial Statements, Corporate Actions, Listed Company Routine Reports, Material Information Disclosures, suspension/unsuspension reports. | Structured vs document delivery; statement line-item schema; period/fiscal calendar; restatements; publication timestamps; corporate-action adjustment links; API/file formats; historical depth; redistribution rights. |
| Actual portfolio tracking | User's broker statements / user-entered transaction ledger | Not established as a substitute in these IDX products. | Build a separate private portfolio ledger; do not treat signal history or broker statistics as the user's actual holdings. |

## Published 2027 price references

The 2027 catalogue's local fee table currently lists these fee figures (the product table does not make the billing period sufficiently clear in the extracted listing, so confirm the billing period in the written quote):
- IDX Equity EoD: **IDR 11,000,000** main connection; **IDR 5,500,000** additional connection.
- IDX Equity EoD Recapitulation: **IDR 1,400,000** main connection; **IDR 700,000** additional connection.
- IDX Data Reference for Enterprise: **IDR 20,000,000** main connection; **IDR 10,000,000** additional connection.

The catalogue also states a security deposit of 300% of the applicable subscription fee and a one-month free trial for new subscriptions. These are catalogue figures, not a quote or confirmation of the project's final bill. Ask IDX to confirm billing period and whether taxes, onboarding, connection/NSP, redistribution, user counts, minimum terms, and any other charges apply. Do not subscribe automatically.

The catalogue distinguishes:
- **Display**: data may be shown through the licensee's media and made available publicly.
- **Non-Display**: data is for internal use and must not be displayed publicly.

Because IDX Screener has a public-facing Vercel Preview/site, the project must obtain written confirmation of the correct license scope for (a) public display of raw market fields, (b) public display of derived indicators/signals, and (c) internal calculations. Do not assume that a Non-Display license permits public website output.

## Recommended procurement sequence

1. Send one consolidated request to IDX Data Services asking for a product recommendation and 2027 quotation for a small Indonesian fintech / financial application developer use case.
2. Ask for sample files and full data dictionaries for IDX Equity Delayed Order, IDX Equity EoD, IDX Equity EoD Recapitulation, and IDX Data Reference for Enterprise.
3. Ask for a low-cost staged quote: first security master + EOD OHLCV; then investor/broker analytics; then fundamentals. Do not order all products before coverage is proven.
4. Request explicit per-ticker/per-date availability and historical backfill depth for every needed dataset.
5. Request written rights covering internal algorithmic analysis, display of raw data, display of derived indicators/signals, caching, retention, and public redistribution through the project website.
6. Build sanitized fixture parsers and offline tests only after the samples and dictionaries arrive.
7. Implement an adapter only after the source contract is validated. Keep the current Yahoo OHLCV writer blocked until the approved replacement and provenance model pass acceptance.
8. Use a disposable/approved STAGING clone for schema and migration dry runs. Any actual Neon STAGING write/backfill requires separate explicit owner approval. Production remains out of scope.

## Questions to send IDX

- Which product and license type covers an application that internally calculates technical/fundamental indicators and publicly displays only derived scores/signals?
- Is public display of individual OHLCV, volume, traded value, frequency, foreign-flow and broker-summary fields permitted? If so, under which Display license and attribution/refresh rules?
- Does IDX Equity Delayed Order include complete daily EOD Stock Data and Stock Summary for every board, including suspended and watchlist securities?
- Please provide the complete code dictionaries and effective-date semantics for Security Type, Board Code, Security Status, investor type, broker code, and Remark2.
- Does IDX Equity EoD Broker Statistics provide ticker-level broker buy/sell activity or only aggregate broker rankings/statistics?
- Does Trading Summary by Investor provide ticker-level foreign buy/sell, or only market-wide aggregates?
- What exact financial statement line items, report periods, restatement flags, filing timestamps, and historical depth are supplied by IDX Data Reference?
- What are the supported delivery formats/protocols, publication schedule, SLA, correction policy, and historical backfill limits?
- What are all one-time and recurring fees, including NSP/connection, onboarding, user, display/non-display and redistribution charges?

## Official references

- IDX Data Services (states revised catalogue and terms effective 1 January 2027): https://www.idx.id/en/products/idx-data-services/
- IDX 2027 Catalogue & Pricelist, page 5 — IDX Equity Delayed Order fields: https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=7
- IDX 2027 Catalogue & Pricelist, page 2 — EoD and Recapitulation product content/prices: https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=4
- IDX 2027 Catalogue & Pricelist, page 6 — Data Reference content/prices: https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=8
- IDX Data Services contact: idxdata@idx.co.id

## Safety and project status

This document is a research/procurement plan only. No IDX subscription was purchased, no email was sent, no credentials were requested, and no data was downloaded from a licensed feed. No database write, ETL run, schema migration, Production change, PR merge, or deployment was performed.
