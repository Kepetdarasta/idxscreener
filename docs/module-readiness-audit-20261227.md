# IDX Screener Hybrid — Module Readiness Audit (2026-12-27)

**Branch:** `integration/production-candidate-20261227`  
**Audited commit:** `ebbeed62f09d050688012c4a649ff29da340f8fc`  
**Scope:** repository source and schema inspection only; no database connection or writes.  
**Release posture:** Preview / development; not Production-ready.

## Executive finding

The current application has a working technical-analysis/screener foundation, but the five business modules below are not production-ready. Several have no implementation at all; Foreign Flow has legacy presentation/query scaffolding but no validated backing table or ingestion contract. A UI label, query stub, or documentation reference is not evidence of a working data product.

## Evidence inspected

- Database definition: `schema_v2.sql`.
- Legacy Streamlit data access: `src/dashboard/db.py`.
- Legacy Streamlit dashboard: `src/dashboard/app.py`, `src/dashboard/components.py`, `dashboard.py`.
- Current Next.js data access and pages: `web/lib/data.ts`, `web/lib/types.ts`, `web/app/**`, `web/components/StockDetail.tsx`.
- ETL and screening entry points: `etl_pipeline.py`, `run_screening.py`, `src/signals/**`.
- Repository tree at the audited commit: only `schema_v2.sql` and `scripts/audit_staging_stocks.sql` are SQL files; current web pages are `all`, `cross-ma`, `data-health`, `heatmap`, `kombinasi`, `siklus`, stock detail, and watchlist.

## Module-by-module status

| Module | Evidence in repository | Actual status | Blocking requirements |
|---|---|---|---|
| Fundamental Analysis | No normalized statement tables, filing ingestion, financial-statement parser, fundamental service/API, or Next.js fundamental page found. | **NOT IMPLEMENTED** | Authoritative/licensed statements; issuer and period identifiers; publication timestamps; restatement history; corporate-action/share-count context; field dictionary and source provenance. |
| Financial Ratio & Valuation | No ratio/valuation service, formula registry, valuation API, or web page found. Existing technical price analysis is not fundamental valuation. | **NOT IMPLEMENTED** | Depends on validated financial statements, price timestamp, shares outstanding, debt/cash definitions, TTM/annual alignment, sector applicability, and documented formulas. |
| Foreign Flow Analysis | Legacy `src/dashboard/db.py:get_foreign_flow()` queries `foreign_flow(stock_code, trade_date, foreign_net_value)`; its own exception handler returns an empty frame when the table/query is unavailable. Legacy dashboard has a chart and narrative describing foreign-flow-dependent signals, but `schema_v2.sql` defines no `foreign_flow` table and no verified ingestion path was found. Current Next.js stock detail/API does not expose foreign flow. | **LEGACY UI / QUERY STUB; DATA NOT VALIDATED** | Official per-stock foreign buy/sell sample and dictionary; confirm investor classification, regular/non-regular market scope, lot/share and value units, net calculation, publication time, coverage, corrections, and public display/derived-data rights. Never translate absent data into zero. |
| Broker Summary Analysis | No broker-summary source adapter, ingestion, schema table, broker-code dictionary, service, API, or page found in inspected source tree. Catalogue mapping alone is not implementation. | **NOT IMPLEMENTED** | Authorized per-stock broker buy/sell volume/value data; field/unit definitions; broker code dictionary and effective dates; market-segment rules; correction and coverage semantics; display and derived-data rights. |
| Portfolio Tracking | No actual user portfolio ledger, holdings/transactions/cash/fees/corporate-action model, portfolio API, or page found. Swing signals and backtest outputs are not a user's actual holdings. | **NOT IMPLEMENTED** | Separate private portfolio ledger or statement import; transaction and cash reconciliation; fees/taxes; corporate actions; average cost; realized/unrealized P&L; audit history and privacy/access controls. |

## Important distinction: legacy foreign-flow claims

- `src/dashboard/app.py` invokes `db.get_foreign_flow()` and conditionally renders a chart; this proves only a presentation path.
- `src/dashboard/db.py` queries a table not defined in `schema_v2.sql` and suppresses query errors by returning an empty DataFrame. That behavior is unsafe as a production data contract because unavailable data can look like a normal empty result.
- `dashboard.py` documents `ff_net_3d/5d/20d`, `ff_net_cumulative`, and foreign-flow-dependent signal scoring, but those fields are absent from the current `schema_v2.sql` table definitions. Documentation text is not proof that those columns exist in the audited database.
- The current Next.js app reads technical OHLCV, phase history and screening outputs; it does not surface the legacy foreign-flow chart.

## What is implemented and should be preserved

- Technical OHLCV/Policy A path, Wyckoff phase and swing signal scaffolding.
- Current Next.js screener, stock detail, watchlist, heatmap, cycle and data-health pages.
- Read-only Preview data access and freshness checks.
- The Yahoo OHLCV writer fail-closed gate. Do not remove this gate until source semantics, licensing, provenance and sample reconciliation are approved.
- Current CI run #279 on audited commit `ebbeed62f09d050688012c4a649ff29da340f8fc` completed successfully. This confirms the existing code passes CI; it does not establish completeness or correctness of the five modules above.

## Recommended implementation order

1. **Finish source contracts before coding ingestion.** Obtain official data dictionaries, dated samples, coverage, units, correction semantics and written rights for public display and derived signals. No purchase or external outreach is authorized by this audit.
2. **Build a shared source/provenance layer.** Every imported record should retain provider, product, retrieval/publication timestamps, effective date, source row/reference, unit, transformation version and availability state.
3. **Fundamental statements → ratio/valuation.** Implement normalized statement facts first, reconcile issuer samples to original filings, then implement versioned formulas with TTM/annual/quarterly rules and missing/zero distinctions.
4. **Foreign flow → broker summary.** Treat them as separate datasets. Do not infer per-stock foreign flow from market-wide investor summaries; do not infer broker ownership or beneficial ownership from broker activity.
5. **Portfolio tracking separately.** Use user-specific holdings/transactions and corporate actions; do not reuse signals, backtest trades or broker statistics as portfolio positions.
6. **Expose honest UI states.** Use explicit `NOT_CONFIGURED`, `UNAVAILABLE`, `STALE`, `PARTIAL`, and `FRESH` states. Missing records must never be displayed as numeric zero.
7. **Acceptance tests and Preview only.** Test source fixtures, reconciliation, coverage, permissions and empty/partial/stale behavior. Do not merge or promote Production until the owner explicitly approves.

## Safety / actions not taken

- No Neon database was queried or modified during this audit.
- No migration, ETL, backfill, source subscription, purchase, or external email was performed.
- No GitHub PR merge and no Vercel Production deployment/promotion was performed.
- Scheduled ETL remains paused; the Yahoo OHLCV writer remains blocked.


## Follow-up implementation — fundamental data contract foundation (2026-12-27)

Added an offline, source-neutral contract foundation:
- `src/fundamentals/contracts.py` defines immutable provenance and statement-fact records.
- `tests/test_fundamental_contracts.py` covers reported zero vs unavailable/missing, timezone-aware source timestamps, period validation, currency requirements, and consolidation/restatement dimensions.
- `docs/fundamental-canonical-contract-20261227.md` records the field contract, safeguards and acceptance sequence.

This is **not** an IDX Data Reference adapter and does not claim source-field compatibility. No schema migration, DB persistence, ETL, ratio/valuation formula, or public page was added. Source dictionaries/samples and rights remain prerequisites. Tests run offline and require CI verification.
