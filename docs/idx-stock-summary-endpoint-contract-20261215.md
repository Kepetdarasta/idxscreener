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

## Additional official-source verification — 2026-12-15

A further review of official IDX pages clarifies the distinction between public website data and licensed EoD distribution:

- The official Stock Summary page is publicly indexed with a **Download** control and the following visible fields: Stock Code, Company Name, Remarks, Previous, Open Price, Last Trading Date, First Trade, High, Low, Close, Change, Volume, Value, Frequency, Index Individual, Offer, Offer Volume, Bid, Bid Volume, Listed Shares, Tradeble Shares, Weight For Index, Foreign Sell, Foreign Buy, Non Regular Volume, Non Regular Value, and Non Regular Frequency. The indexed snapshot shows 1–10 of 945 rows. This confirms a richer visible column list than the provisional parser currently normalizes, but it does not expose the downloaded file bytes or prove the download's format/complete contents.
- The official IDX Data Services FAQ says EoD data is available on the IDX website. It also says licensed IDX Equity EoD customers receive access through the SIPD customer portal with user ID/password, and lists Excel and DBF formats (with TXT distribution being discontinued). This is a distinction between public website availability and the licensed customer distribution channel; it does not by itself establish reuse/redistribution rights for this project.
- The official IDX data services page describes EoD and other market-data products as licensed products and lists IDX Equity EoD products for financial application developers and fintech startups. It also lists IDX Data Reference as a product covering financial statements, corporate actions, and disclosures.
- The official Digital Statistic pages expose downloadable PDF/Excel tables, including Table of Stock Trading and Table of Stock Price. These may support periodic cross-checks and metadata research, but they are not demonstrated to be a complete daily per-stock OHLCV feed.

Official references reviewed:
- Stock Summary page (English): https://www.idx.co.id/en/market-data/trading-summary/stock-summary
- Stock Summary page (Indonesian): https://www.idx.co.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham/
- IDX Data Services FAQ: https://data.idx.co.id/faq.php?p=vDfFzZuWHBgREtA
- IDX Data Services overview: https://www.idx.id/id/produk/layanan-data-bei
- Digital Statistic — Table of Stock Trading: https://www.idx.co.id/id/data-pasar/laporan-statistik/digital-statistic/monthly/trading-summary/table-of-stock-trading
- Digital Statistic — Table of Stock Price: https://www.idx.co.id/id/data-pasar/laporan-statistik/digital-statistic/monthly/trading-summary/table-of-stock-price

### Revised conclusion

There is now stronger evidence that an official website Stock Summary page offers a user-facing download control and a 945-row table, so a manual official export is a realistic validation route. However, this research session did not retrieve the actual export file bytes. The parser remains **provisional** until an actual official export or authorized response is available and its exact headers, values, dates, nulls, and completeness are validated offline.

Do not treat third-party endpoint examples as authorization. Do not bypass access controls. Before using any downloaded data beyond permitted personal/research use, review the applicable IDX data terms and licensing conditions.

## Licensing and data-product distinction — additional review 2026-12-15

The official sources need to be read together, not as a blanket permission to automate or redistribute:

1. The current public Stock Summary web page visibly exposes a Download control and a table snapshot. This establishes a user-facing website feature, but the page crawl does not reveal the downloaded file bytes, its exact terms, or permission for automated collection/redistribution.
2. The IDX Data Services FAQ says EoD data is available on the IDX website, and separately says licensees receive IDX Equity EoD through SIPD. It lists Excel and DBF formats and says TXT distribution is no longer provided.
3. An official IDX Data Services notice dated 27 November 2020 says the former Market Summary / Download data/Daily and T1/T2 EoD files were IDX Equity EoD data-service products, and that from 4 January 2021 those files would no longer be uploaded to the legacy data websites; customers need an IDX Data Services agreement and subscription.
4. The official 2027 catalogue describes real-time products that include Stock Data fields such as Security Type and Board Code, and Stock Summary fields. This is a potentially authoritative licensed route for security classification and trading data, but it is a real-time product, not evidence of free EoD access. Its suitability and fees must be confirmed with IDX Data Services.

Therefore:
- Do not assume the public page's Download control is the same thing as the licensed historical IDX Equity EoD feed.
- Do not assume that a public page download grants automated collection, storage, display, or redistribution rights.
- For personal parser validation, a user-supplied export can be inspected offline; its source, date, format, and any usage restrictions should be retained.
- For a commercial/production data pipeline, obtain written confirmation from IDX Data Services about permitted use, delivery channel, historical coverage, EoD vs real-time product, and whether security type/listing status fields are included.

Official references:
- IDX Data Services FAQ: https://data.idx.co.id/faq.php?p=tcZ9GP1m4XOin6N
- IDX notice on IDX Equity EoD distribution change (27 Nov 2020): https://idxdata3.co.id/Pengumuman/Pengumuman%20Penting%21%21%21%20Terkait%20EOD%20Untuk%20Pelanggan%20Data.pdf
- IDX Data Services Catalogue & Pricelist 2027: https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf
- Public Stock Summary page: https://www.idx.co.id/en/market-data/trading-summary/stock-summary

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
