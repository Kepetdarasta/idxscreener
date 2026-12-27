# IDX Screener universe readiness checkpoint — 2026-12-27

## Scope

Read-only audit of the integration Preview branch and the dated IDX universe artifacts. No ETL was run, no database writes were performed, and no Production resource was changed.

## Verified source snapshot

- Candidate file: `data/universe/idx_universe_codes_20261219.csv`
- Candidate rows: 945
- Unique candidate codes: 945
- Evidence register: `data/universe/idx_security_evidence_review_register_20261219.csv`
- The dated register records all 945 codes as `ACTIVE_LISTED` in the 2026-12-19 IDX Daftar Saham snapshot.
- All 945 instrument classes remain `REVIEW_REQUIRED`. Directory membership is not proof of ordinary/common-share class and does not independently verify trading/suspension status.
- The 2026-12-19 Daftar Saham source has 945 rows; the 2026-12-18 Stock Summary has 946 rows, with `GOTOM` as the single Stock Summary-only code. GOTOM remains a separate review item.

## Preview master reconciliation

Read-only query on Neon Preview branch `preview/integration/production-candidate-20261227`, using the restricted `hybrid_preview_ro` role:

| Metric | Result |
|---|---:|
| Stock master rows | 45 |
| Active master rows | 45 |
| OHLCV rows | 4,534 |
| Distinct OHLCV stock codes | 45 |
| Latest OHLCV date | 2026-12-18 |
| Latest-date positive-volume rows | 44 |
| Latest-date zero-volume rows | 0 |
| Candidate codes | 945 |
| Candidate/master overlap | 45 |
| Candidate codes not in master | 900 |
| Master codes absent from candidate snapshot | 0 |

The 45 current master codes are all contained in the 945-code candidate snapshot. No candidate is admitted by this audit.

## Admission and screening policy

1. Ordinary-share master admission requires explicit verified common/ordinary-share evidence and independently verified active listing status.
2. Suspension is tracked separately and does not automatically remove an otherwise eligible ordinary share from the master.
3. Daily screening follows Policy A: a stock must have a candle on the exact screening date and volume greater than zero.
4. Zero-volume candles may remain in raw history but do not count as active indicator sessions.
5. Unknown or conflicting security types remain excluded from the verified ordinary-share allowlist.
6. Do not replace the full-universe requirement with a silent LQ45 fallback.

## Build and environment status

- GitHub Application CI for integration commit `dd84400ee10c5bfbcfdadeddfb97b38a7c48354c`: completed successfully.
- Vercel Preview deployment for the same commit: READY.
- Preview data remains dated 2026-12-18; the daily ETL schedule remains paused.
- No Production database write, Production deployment, PR merge, or ETL execution was performed.

## Remaining gates

- Obtain or validate authoritative per-security evidence for ordinary/common-share class and listing status for the 900 remaining candidates.
- Confirm the official data-service field definitions and permitted use before implementing an automated official feed.
- Build and test the verified ordinary-share allowlist importer in an isolated staging workflow; do not mass-import the 945 candidates.
- Resolve the difference between the current 45-code master and the full verified ordinary-share universe.
- Establish fresh OHLCV coverage for the admitted universe before claiming full-universe screening readiness.

## Conclusion

The Preview application and CI are green, but the project is not yet ready to claim full-universe Production readiness. The principal blocker is security-class verification and the resulting 900-code master gap, followed by stale OHLCV coverage. Keep the integration PR in Draft until these gates are resolved.

## Addendum — public Stock Summary observation (2026-12-27)

A current indexed observation of the official IDX public Stock Summary page at https://block.idx.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham shows the "All Stock" selector and 946 rows, attributed by the page to "Data Feed Reporting". Its visible fields include stock identity, trading summary, listed/tradable shares, foreign buy/sell, and non-regular trading fields.

This is a new reconciliation lead only. The page observation does not expose a reliable market effective date or prove that its 946 codes match the 2026-12-18 Stock Summary workbook. The 2026-12-19 Daftar Saham snapshot remains a separate 945-code dated source. Do not infer that GOTOM is necessarily the only current difference, and do not admit any new code based on row count.

The current page does not provide a documented ordinary/common-versus-preferred classification or a complete dictionary for Remarks. The 2027 IDX catalogue does list Security Type, Board Code, and Security Status in the IDX Equity Delayed Order product, but field enumerations, semantics, effective-date rules, sample payload, and data-use rights remain outstanding.

Detailed observation and next steps: `docs/idx-public-stock-summary-observation-20261227.md`.

No source file was overwritten. No ETL, database write, Production change, or merge was performed. Universe admission remains fail-closed; all 945 dated candidates remain REVIEW_REQUIRED for instrument class, and the 946-row observation is not an import-ready snapshot.

## Addendum — OHLCV write safety gate (2026-12-27)

The legacy Yahoo Finance OHLCV persistence path has been disabled in the integration branch. `etl_pipeline.fetch_and_save_ohlcv()` now fails closed before fetching data or opening a database cursor because adjusted-price behavior, IDX volume units, row-level provenance, and value/frequency semantics are not reconciled. A regression test asserts this guard. The `schema_v2.sql` source comments were corrected to stop claiming that volume is in lots and to warn that zero value/frequency can mean unavailable.

This is not a database migration: `schema_v2.sql` was not executed, and no database column comments or rows were changed. Existing historical data remains untouched. Read-only Preview queries and Data Health remain available. No ETL was run and no schedule was resumed.

Detailed record: `docs/ohlcv-write-block-20261227.md`.

Re-enable requires an authorized field dictionary and usage rights, multi-date official sample reconciliation, a chosen price/volume contract, explicit provenance statuses, tested writer/repository/API/UI behavior, a reviewed dry run, and separate owner approval for any STAGING write.

## Addendum — official IDX data acquisition plan (2026-12-27)

Reviewed the current IDX Data Services site and 2027 catalogue. The product map now identifies:
- IDX Equity Delayed Order for security type, board, status, shares-per-lot, official EOD OHLCV, traded value/frequency, and trade/order fields with broker/investor-type identifiers.
- IDX Equity EoD for Broker Statistics and Trading Summary by Investor.
- IDX Equity EoD Recapitulation as a narrower investor-summary/recapitulation option.
- IDX Data Reference for Enterprise for financial statements, corporate actions, listed-company routine reports, material disclosures, and suspension/unsuspension reports.

The catalogue states that the revised product catalogue, license fees, and general terms take effect 1 January 2027. It distinguishes public Display use from internal-only Non-Display use. Since IDX Screener has a public website, the exact rights for raw market fields and derived indicators/signals must be confirmed in writing. No product has been selected or purchased.

Published local fee references in the 2027 catalogue include IDR 11,000,000/month main connection for IDX Equity EoD, IDR 1,400,000/month main connection for IDX Equity EoD Recapitulation, and IDR 20,000,000/month main connection for IDX Data Reference for Enterprise. These are catalogue figures, not a project quote; connection, tax, onboarding, usage, and redistribution costs require confirmation.

Detailed procurement sequence and vendor questions: `docs/idx-data-acquisition-plan-20261227.md`.

No email was sent, no subscription purchased, no feed credentials requested, and no database/Production action performed.

### Fee clarification

The catalogue also specifies a security deposit equal to 300% of the applicable subscription fee and a one-month free trial for a new subscription. The extracted product fee table does not make the billing period sufficiently clear, so the written quote must confirm the period and all additional charges.


## Addendum — module readiness audit (2026-12-27)

Audited the repository at commit `ebbeed62f09d050688012c4a649ff29da340f8fc` across `schema_v2.sql`, legacy Streamlit data access/dashboard, current Next.js data/API/pages, ETL and signal modules.

- Fundamental Analysis: not implemented; no normalized statements, filing ingestion, API or page found.
- Financial Ratio & Valuation: not implemented; no formula/service/API/page found. Depends on validated statements and a documented price/share-count basis.
- Foreign Flow: legacy Streamlit chart/query scaffold exists, but `get_foreign_flow()` queries `foreign_flow` which is absent from `schema_v2.sql`; query errors are caught and returned as an empty DataFrame. The legacy UI/documentation references foreign-flow metrics, but no validated ingestion/data contract was found. Current Next.js detail does not expose the feature.
- Broker Summary: no validated adapter, schema, ingestion, API or page found.
- Actual Portfolio Tracking: no private holdings/transaction/cash ledger, API or page found; swing signals/backtest artifacts are not actual portfolio positions.

This is a source-code audit only; no database was queried or changed. Detailed evidence, blockers and implementation sequence: `docs/module-readiness-audit-20261227.md`.

Next order: source dictionaries/samples/rights → provenance model → fundamentals → ratios/valuation → foreign flow and broker summary → private portfolio ledger → Preview acceptance tests. No source purchase, external email, migration, ETL, merge or Production promotion was performed. Existing Yahoo OHLCV writer gate remains in place.


## Addendum — Fundamental Analysis contract foundation (2026-12-27)

Implemented an offline, source-neutral canonical contract only:
- `src/fundamentals/contracts.py`: financial statement provenance and fact records.
- `tests/test_fundamental_contracts.py`: tests for reported zero vs unavailable, timezone-aware timestamps, period validation, currency requirements, consolidation scope, and restatement status.
- Design: `docs/fundamental-canonical-contract-20261227.md`.

No IDX-specific parser or source adapter was written because the official sample/dictionary and field-level rights are not yet validated. No DB schema/migration, ingestion, ETL, ratio/valuation formulas, or public UI was added. CI verification is pending for this code addition; all tests are offline. No database or Production action was performed.
