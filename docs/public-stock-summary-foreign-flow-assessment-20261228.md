# Public IDX Stock Summary — Foreign Flow Feasibility

**Assessment date:** 2026-12-28  
**Policy:** Public data only  
**Status:** Candidate source identified; semantics and historical coverage not yet accepted.

## Public source evidence

The official IDX Stock Summary page is publicly indexed and exposes a user-facing Download control and the following columns among others:

- Stock Code and Company Name
- Last Trading Date
- Open, High, Low, Close, Change
- Volume, Value, Frequency
- Listed Shares and Tradeable Shares
- Foreign Sell and Foreign Buy
- Non Regular Volume, Non Regular Value, Non Regular Frequency

The current public page observation indexed on 23 November 2026 displayed 945 rows under All Stock. Source URL:

- https://www.idx.co.id/en/market-data/trading-summary/stock-summary

This is sufficient to identify a promising publicly accessible source for ticker-level foreign buy/sell observations. It is not proof of historical availability, unrestricted reuse, or field units/definitions.

## Existing parser support

`src/universe/idx_stock_summary_workbook.py` already normalizes the public workbook's numeric fields, including `foreign_buy` and `foreign_sell`, while preserving original source fields, snapshot date, last trading date, source filename, and retrieval timestamp.

The parser is offline only. It does not fetch the IDX website, persist data, or classify securities. A regression test now verifies that Foreign Buy/Sell values survive parsing unchanged. No net-flow calculation or unit conversion is performed.

## Acceptance gates before a Foreign Flow feature

1. Obtain multiple dated Stock Summary workbooks through the ordinary public Download interface, without credentials or special access.
2. Confirm whether Foreign Buy/Sell represent shares, lots, value, or another measure from publicly available field descriptions or internally consistent source evidence. Until confirmed, retain the fields as raw observations only.
3. Verify whether the fields cover regular trading only or include/exclude non-regular transactions; do not mix them with Non Regular fields.
4. Measure per-ticker coverage, null/zero behavior, duplicate codes, and date alignment across multiple dates.
5. Keep raw Foreign Buy and Foreign Sell separate. Only calculate net values after units, scope, and sign convention are validated.
6. Record source URL, snapshot date, retrieval timestamp, filename, checksum, and raw field names.
7. Do not create tables, run ingestion, or change the database until an offline source contract is accepted and a separate STAGING write approval is provided.

## Explicit limitations

- One current public page observation does not establish a historical archive or an automated public API.
- Public display of a field does not automatically establish unrestricted redistribution; follow publicly posted terms and access conditions.
- These fields are not broker summary data and must not be presented as broker-level activity.
- Do not infer investor ownership or beneficial ownership from daily Foreign Buy/Sell columns.
- If historical public workbooks are unavailable, the feature may be limited to the dates for which public snapshots are actually retained.

## Related policy and implementation

- `docs/public-data-only-policy-20261228.md`
- `docs/public-data-production-readiness-plan-20261228.md`
- `src/universe/idx_stock_summary_workbook.py`
- `tests/test_idx_stock_summary_workbook.py`

No external contact, purchase, credential request, DB write, ETL, migration, merge, or Production deployment was performed.
