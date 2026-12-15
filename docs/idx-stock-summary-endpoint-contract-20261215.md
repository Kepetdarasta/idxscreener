# IDX Stock Summary endpoint contract assessment — 2026-12-15

## Decision

The Stock Summary endpoint is sufficiently identified to define a candidate response contract, but not sufficiently verified as a stable, directly accessible integration channel for this repository. Do not implement a live network collector yet.

This is a source/architecture assessment only. No code, workflow, database, ETL, production configuration, or deployment was changed.

## Official page and endpoint identification

- Official page: https://www.idx.co.id/en/market-data/trading-summary/stock-summary
- Official page (Indonesia): https://www.idx.co.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham
- Publicly referenced IDX endpoint:
  `https://www.idx.co.id/primary/TradingSummary/GetStockSummary`
- Endpoint module/action: `TradingSummary/GetStockSummary`
- Publicly documented query parameters:
  - `length`: page size
  - `start`: zero-based offset
  - `date`: trading date, normally `YYYYMMDD`
- Publicly referenced pagination metadata: `recordsTotal`, `recordsFiltered`, `start`, `length`.
- The official page currently renders a paginated Stock Summary table. Search-indexed page content shows 945 rows on its indexed snapshot and fields including stock code/name, remarks, last trading date, listed shares, tradeable shares, and daily trading fields.

The endpoint path and response shape above are corroborated by public technical references and open-source client documentation, not by a successful authenticated integration test from this repository. Do not describe it as an officially supported public API contract.

## Observed response shape (candidate contract)

Public examples show an envelope with:
- `data`: array of rows
- `start`, `length`
- `recordsTotal`, `recordsFiltered`
- optional dataset/provider/timestamp metadata depending on the intermediary

Observed row keys include:
- Identity: `StockCode`, `StockName`, `No`
- Date: `Date`
- Trading: `Previous`, `OpenPrice`, `FirstTrade`, `High`, `Low`, `Close`, `Change`, `Volume`, `Value`, `Frequency`
- Shares: `ListedShares`, `TradebleShares`
- Other: `Remarks`, `DelistingDate`, `Bid`, `Offer`, `BidVolume`, `OfferVolume`, `ForeignBuy`, `ForeignSell`, `NonRegularVolume`, `NonRegularValue`, `NonRegularFrequency`, `WeightForIndex`, `IndexIndividual`

Field spelling `TradebleShares` is preserved as observed. A future adapter may map it to canonical `tradeable_shares`, but must preserve the raw source key and payload.

## Access and licensing constraints

- IDX Data Services Portal FAQ describes End-of-Day data availability on the IDX website, and separately describes licensed/customer EoD distribution through the customer portal.
- IDX Data Services Portal describes market data distribution to IDX Data Licensees and distinguishes display/non-display use.
- Public scraper/client references report Cloudflare/403 restrictions for direct automated access. This is not an authorization to bypass those controls.

Sources:
- Official Stock Summary page: https://www.idx.co.id/en/market-data/trading-summary/stock-summary
- IDX Data Services Portal FAQ: https://data.idx.co.id/faq.php?p=tcZ9GP1m4XOin6N
- IDX Data Services Portal product overview: https://data.idx.co.id/our_product.php?p=8aczkr9glsMtyAf
- Public endpoint contract reference (third party): https://zapi.ink/api/finance/idx
- Public implementation reference: https://github.com/TediSeptiana/idx-stock-summary-scraper

## Integration risks

1. The endpoint may be protected by Cloudflare or other access controls; a normal GitHub Actions runner may receive an HTML challenge/403 instead of JSON.
2. The endpoint response shape is observed through third-party references, not guaranteed as a versioned public API schema.
3. The page may use pagination; a collector must retrieve all pages and validate page continuity and total counts.
4. `Date` is the source's market date; retrieval timestamp is a separate field.
5. A row's absence from one day's summary does not prove delisting.
6. `Volume = 0` or `Frequency = 0` does not prove suspension or inactive listing.
7. `DelistingDate` may be blank or delayed and must not be the sole listing-status authority.
8. `Remarks` is opaque until its official code definitions are documented.
9. The data is trading summary, not an instrument master. It cannot verify ordinary-vs-preferred class or listing board.
10. Use for public website display or redistribution may require review of IDX data licensing terms.

## Recommended architecture once access is authorized

Separate the future work into three layers:

### A. Transport
- Accept an explicitly configured authorized source adapter.
- No Cloudflare bypass, browser fingerprint impersonation, proxy rotation, or hidden endpoint workaround.
- Enforce timeout, bounded retries, rate limits, and clear 403/429/5xx error classification.
- Require JSON content type and reject HTML/challenge pages.
- Capture request date, retrieval timestamp, source URL, HTTP status, and raw response hash.

### B. Pure parser/validator
- Parse one page at a time.
- Validate object envelope, row objects, ticker format, numeric fields, source date, and pagination metadata.
- Reject duplicate tickers across pages.
- Verify page count and total records before marking a daily snapshot complete.
- Preserve raw values and source field names; do not silently coerce missing values to zero.
- Treat missing/empty responses as failed/incomplete, not as an empty market universe.

### C. Read-only market observation store
- Store daily observations separately from `stocks` master and from OHLCV.
- Candidate fields: `stock_code`, `market_date`, `last_trading_date`, `volume`, `value`, `frequency`, `listed_shares`, `tradeable_shares`, `remarks_raw`, `source_url`, `retrieved_at`, `raw_sha256`.
- No automatic updates to instrument class, listing status, trading status, listing board, or master membership.
- Any later database migration must be reviewed and run only on Neon STAGING after explicit approval.

## Next safe action

Before implementation, obtain one of:
1. documented, authorized IDX API/data-feed access for this use case; or
2. an official downloadable Stock Summary file/manual export supplied by the user for a one-day fixture and schema validation.

After that, implement the pure parser and tests first; transport and persistence remain separate and gated.
