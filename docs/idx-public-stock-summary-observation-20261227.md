# IDX public Stock Summary observation — 2026-12-27

## Purpose

Record a fresh public-source observation discovered during the 27 December 2026 universe readiness review. This is a source observation only: it is not a new dated security-master snapshot, not an approved ordinary-share allowlist, and not authorization to import records.

## Current official page observation

- Page: IDX "Ringkasan Saham" / Stock Summary
- URL: https://block.idx.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham
- Selector shown: All Stock (alongside Margin and Short Selling)
- Indexed row count observed: **946**
- Page attribution: "Sumber: Data Feed Reporting"
- Indexed columns include Stock Code, Company Name, Remarks, Previous, Open Price, Last Trading Date, First Trade, High, Low, Close, Change, Volume, Value, Frequency, Index Individual, Offer/Offer Volume, Bid/Bid Volume, Listed Shares, Tradeble Shares, Weight For Index, Foreign Sell, Foreign Buy, and non-regular volume/value/frequency.
- Observation date: 2026-12-27 review. The indexed page did not expose a reliable market effective date or retrieval timestamp for the displayed 946-row dataset in the search result.

## Reconciliation against the dated candidate snapshots

- The repository's 2026-12-19 Daftar Saham workbook snapshot contains 945 unique codes.
- The 2026-12-18 Stock Summary workbook snapshot contains 946 unique codes, with GOTOM as the Stock Summary-only code.
- The current public Stock Summary page also displays 946 rows, but the page observation does not prove that its 946 codes are identical to the 2026-12-18 workbook, nor that it matches the 2026-12-19 Daftar Saham roster.
- Do not infer that GOTOM is the only current difference. A fresh downloaded export with an explicit market date and all rows is required for a code-level comparison.
- Do not replace the historical dated snapshots. Preserve each source file and retrieval metadata separately.

## What this page can and cannot establish

It can support a fresh inventory/reconciliation workflow once a complete export and effective date are captured. It exposes additional trading-summary fields such as foreign buy/sell, but this page alone does not provide a documented ordinary/common versus preferred classification, an authoritative board dictionary, or the lifecycle semantics of Remarks.

A row count of 946 is not a security classification and is not proof that all rows are ordinary shares. A Stock Summary row is also not, by itself, proof of active listing status or daily screening eligibility.

## Official IDX product data path

The IDX Data Services Catalogue & Pricelist 2027 lists these fields in the IDX Equity Delayed Order product:
- Stock Data: Stock Code, Stock Name, Security Type, Sub Sector, IPO Price, Base Price, Listed Shares, Tradable Listed Shares, Shares per Lot, Remark2, Weight.
- Stock Summary: Stock Code, Board Code, Previous Price, Highest Price, Lowest Price, Closing Price, Price Change, Traded Volume, Traded Value, Number of Trades, Opening Price, bid/offer fields, Security Status.

This establishes that the required field names exist in a licensed IDX product description. It does not provide the field enumerations, mapping semantics, effective-date rules, sample payload, or reuse rights for this project.

Official references:
- Public Stock Summary page: https://block.idx.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham
- IDX Data Services: https://www.idx.id/en/products/idx-data-services/
- IDX 2027 catalogue, page 5: https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf#page=5
- IDX Data Services contact: idxdata@idx.co.id

## Next actions

1. Obtain a complete current Stock Summary export with an explicit market date, source retrieval timestamp, and source file checksum.
2. Compare its 946 codes against the dated 945-code Daftar Saham snapshot and the 945-code review register; report additions, removals, and extras without auto-admission.
3. Obtain an official Stock Data / Stock Summary sample and full Security Type, Board Code, Security Status, and Remark2 dictionaries from IDX or an authorized redistributor.
4. Confirm effective-date semantics, delivery/backfill frequency, stable identifiers, and licence rights before implementing an automated adapter.
5. Keep all unverified instrument classes at REVIEW_REQUIRED. No Neon write, ETL run, Production change, or PR merge is authorized by this observation.

## Release decision

Universe remains **BLOCKED** for full ordinary-share coverage. The current 946-row public page is a new reconciliation lead, not an import-ready source. Keep the ordinary-share admission gate fail-closed and retain the 45-stock Preview master until a code-level verified allowlist and complete data coverage are established.
