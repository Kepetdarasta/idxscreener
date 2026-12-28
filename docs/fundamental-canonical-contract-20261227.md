# Fundamental Analysis — Canonical Contract Design (2026-12-27)

## Status

**Foundation only. No production source adapter, persistence, ratios, or valuation formulas are enabled.**

The first implementation adds:
- `src/fundamentals/contracts.py`: immutable, source-neutral dataclasses for financial-statement provenance and statement facts.
- `tests/test_fundamental_contracts.py`: offline contract tests.

This is deliberately not a parser for IDX Data Reference. The official product's actual field dictionary, sample payload, period semantics, units, restatement behavior, and usage rights have not yet been supplied/validated.

## Contract dimensions

### Source provenance
Each fact carries:
- provider and product identifiers;
- timezone-aware retrieval timestamp;
- optional timezone-aware publication timestamp;
- source record reference and optional HTTPS document URL;
- optional source version.

### Financial statement fact
Each fact carries:
- normalized stock code;
- statement family: income statement, balance sheet, or cash flow;
- explicit period start/end, period type, and fiscal year;
- source line-item code and source label (no guessed mapping);
- fact status: `REPORTED`, `NOT_REPORTED`, `UNAVAILABLE`, or `NOT_APPLICABLE`;
- Decimal value and explicit unit; currency required for currency-denominated facts;
- original raw value/unit for traceability;
- consolidation scope and restatement status;
- source provenance.

## Critical data rules

1. A reported zero is a valid numeric fact and remains `Decimal("0")`.
2. Missing, unavailable, and not-applicable facts carry `value=None`; they must never be coerced to zero.
3. No automatic conversion from IDR million/thousand, shares/lots, percent/basis points, or per-share values is performed.
4. Original and restated statements are separate facts; no silent overwrite or latest-row-wins rule.
5. Consolidated and parent-only reports are kept distinct.
6. Publication time and retrieval time are distinct to prevent look-ahead bias in historical screening/backtests.
7. Source line-item codes and labels are preserved. A standardized accounting taxonomy mapping must be separately reviewed against official samples.
8. The contract does not assert whether a period is quarter-to-date, year-to-date, or trailing twelve months beyond the explicit source period type. No TTM derivation is implemented.

## Not yet implemented

- IDX Data Reference adapter/parser;
- issuer filing/document extraction;
- canonical account taxonomy and mapping review;
- database schema or migration;
- ingestion job, backfill, or API;
- TTM calculation, ratio formulas, valuation model, or dashboard;
- licensing and public display/derived-data approval.

## Acceptance sequence

1. Obtain a written IDX sample and complete data dictionary with permission to use it for development/testing.
2. Build a sanitized source fixture that retains the source's actual field names and unit definitions.
3. Map every source field into this contract, retaining original values and source references.
4. Reconcile representative issuers and reporting periods to the original filings, including at least one restatement and parent-only vs consolidated example where available.
5. Add explicit period derivation rules only after the source confirms whether reported values are quarterly, cumulative YTD, or annual.
6. Add a database migration only after the source contract is accepted; migration dry-run and any STAGING write require separate approval.
7. Implement versioned ratios after financial facts are validated. Each ratio must define numerator, denominator, period alignment, currency/unit, applicability, and missing/zero/negative handling.
8. Add historical as-of tests proving that only information published by the screen date can affect that day's result.

## Verification

The contract tests are offline and do not connect to Neon or any external source. CI is the required execution path for the branch. No ETL, migration, subscription, email, PR merge, or Production action is part of this foundation work.


## Addendum — point-in-time availability guard (2026-12-28)

Added `is_reported_fact_available_as_of(fact, as_of)` to the source-neutral contract:
- A numeric fact is eligible only when its status is `REPORTED`, it has a numeric value, and its source publication timestamp is known and no later than the screening cutoff.
- A missing publication timestamp fails closed; retrieval time is never substituted for publication time.
- An unavailable/not-reported fact is never treated as a numeric fact.
- Tests cover exact publication cutoff, one minute before publication, missing publication timestamp, non-reported facts, and timezone-aware cutoff.

This guard is a reusable primitive for historical screening/backtests and does not yet connect to the screening engine or database. A full as-of engine still needs issuer filing versioning, restatement handling, source correction policy, and integration tests.
