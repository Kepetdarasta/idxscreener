# IDX Screener Hybrid — Module Acceptance Matrix
**Assessment date:** 2026-12-19  
**Working branch:** `feature/hybrid-preview-foundation`  
**Database scope:** Neon STAGING only  
**Release posture:** development / Preview; not production-ready

## 1. Operating decisions

- The scheduled daily ETL trigger on `main` was removed on 2026-12-19 with the project owner's approval; manual workflow dispatch remains available. ETL code, secrets, and target were not changed.
- New development and validation remain on `feature/hybrid-preview-foundation`.
- The Preview database reader uses the dedicated `hybrid_preview_ro` role. GitHub Actions verified the exact database, role, transaction read-only setting, object grants, and returned counts on 2026-12-19.
- No ETL was executed by this work. No STAGING or Production database write, migration, role change, or PR merge was performed.
- Pull Request #3 remains Draft and unmerged.
- Universe master membership and daily screening eligibility are separate:
  - Master membership requires verified ordinary-share class and independently verified active listing status.
  - Daily eligibility follows Policy A: an exact-date candle and positive volume.
  - Zero-volume bars remain stored but do not count as indicator sessions.

## 2. Verified implementation and data baseline

### Engineering
- Earlier engineering baseline: commit `ad1986f4fb48899a6ce9b5087e1a06c09b4d7cba`; current working branch includes the 2026-12-19 workbook compatibility and 945-candidate snapshot changes.
- Application CI run `50464994293` passed both Python and web jobs on retry attempt 2. Python compile, the complete unit-test suite, the historical 944-candidate dry run, and the new 945-candidate dry run all passed. The first web attempt failed in Next.js/Turbopack Google font resolution; rerunning the unchanged web job passed ESLint, TypeScript, and production build. The run's tested code commit is `65d415c1abba769b224deccc66ef62a03eadcdac`; subsequent commits on this branch are documentation-only.
- Neon read-only workflow: success on 2026-12-19.
- Verified connection identity: database `neondb`, role `hybrid_preview_ro`, `transaction_read_only=on`.
- The role's verified access is limited to the seven Preview dashboard objects; DML and other write privileges were rejected by the workflow checks.

### Neon Preview data snapshot (read-only, 2026-12-19)
- `stocks`: 45 rows / 45 distinct tickers.
- `daily_ohlcv`: 4,447 rows / 45 tickers.
- Date coverage: 2026-06-22 through 2026-12-16.
- Volume rows: 4,438 positive, 9 zero, 0 null, 0 negative.
- Positive-volume session distribution: 33 tickers with 100 sessions, 10 with 99, one with 98, and PTPP with 50.
- PTPP's latest positive-volume date: 2026-10-02. It has no positive-volume bar on the global latest date.
- All 45 stock master rows have missing `board` metadata.
- This is a dated Preview snapshot, not a live-market completeness assertion and not full IDX coverage.
- No ticker currently meets the Swing tracker's 400-positive-session minimum across the observed 45-ticker set.

### Universe evidence
- The original 13 December source snapshot contains 944 candidates. The separate 19 December candidate snapshot contains 945 codes (the 944 prior codes plus ANDA); the new 945-row evidence register remains fully review-required.
- A KSEI Shares directory match is not evidence of ordinary/common class.
- The 19 December Daftar Saham roster now provides dated `ACTIVE_LISTED` evidence for all 945 codes in the new candidate snapshot. It does not provide instrument class or current trading/suspension status. Ordinary-share class remains unverified for all 945, so the approved ordinary-share allowlist remains empty. This means evidence is incomplete, not that the exchange has no ordinary shares.
- CNTB is a known preferred-stock exception in a separate IDX source and is not part of the 945-code candidate snapshot.
- Aggregate IDX Common/Other counts cannot be used to classify individual securities.


### Latest user-supplied workbook reconciliation and parser additions (2026-12-19)

- The Daftar Saham workbook contains 945 unique codes; the 13 December source candidate CSV contains 944. The latest directory adds `ANDA`; no previous candidate code is removed.
- The Stock Summary workbook contains 946 unique codes and one additional code relative to the directory: `GOTOM`. It remains a review-only extra and is not automatically added to the directory or master.
- `src/universe/idx_stock_summary_workbook.py` is a pure parser for both the Indonesian 16 December and English 18 December workbook headers. It recognizes `Kode Saham`, `Nilai`, `Frekuensi`, `Tertinggi`, `Terendah`, `Penutupan`, and other verified aliases; parses Indonesian month labels such as `Des`; takes `snapshot_date` explicitly; keeps `Last Trading Date` separate; and preserves raw fields and zero-volume values without classification or persistence.
- `tests/test_idx_stock_summary_workbook.py` covers English and Indonesian header vocabularies, alias conflicts, Indonesian month parsing, snapshot-date separation, zero/null numeric values, duplicate codes/row numbers, invalid dates/numbers, and missing headers. Offline whole-workbook validation parsed 946 rows and 946 unique codes for both 16 and 18 December, with all row dates matching each export date.
- `src/universe/idx_universe.py` now recognizes the exact Daftar Saham workbook headers `Nama Perusahaan`, `Tanggal Pencatatan`, and `Papan Pencatatan`; tests preserve missing board and review-required class status.
- The 13 December 944-candidate dry run remains as a historical check. A separate 19 December 945-candidate dry run now asserts 945 matched metadata rows, exactly two missing listing-board values (BWPT and INKP), zero approved ordinary shares, and no database writes. The new register is reconciled as a candidate inventory but its class/listing evidence remains unverified.

## 3. Module acceptance matrix

| Module / workstream | Current status | Required source and inputs | Schema / data dependency | Required tests and acceptance criteria |
|---|---|---|---|---|
| Ordinary-share universe and master | BLOCKED — ordinary/preferred class evidence incomplete; dated listing roster is now recorded | Per-code class from an authorized official IDX `Security Type` field (candidate product: `IDX Equity Delayed Order`) or reviewed issuer documents; 19 Dec IDX Daftar Saham roster now supplies dated `ACTIVE_LISTED` evidence for 945 candidates; separate `Security Status` sample needed to establish trading/suspension state | Evidence register stores class, listing, and trading state independently; no class inference from board, issuer, or KSEI directory membership | All 945 candidates have traceable dated listing evidence; instrument class remains review-required; unknown/conflicting class rows fail closed; suspended but listed ordinary shares remain master members; allowlist reproducible; no automatic admission |
| Official IDX Stock Summary parser | PROVISIONAL — Indonesian and English Excel workbook adapters pass the two supplied dated samples; JSON endpoint and source-use authorization remain unverified | Source provenance, IDX field definitions, permitted use, and additional dated samples; for JSON, an authorized response fixture with pagination metadata | Pure workbook adapter and raw source-field preservation; explicit snapshot date and separate last-trading date; no master-classification side effects | Full 16 and 18 December workbook samples parse to 946 unique rows each; exact date sets; zero volumes preserved; duplicate and conflicting headers rejected; field units and official source semantics documented; no live collector until access/use is authorized |
| OHLCV ingestion and canonical repository | BLOCKED for official value/frequency and volume-dependent liquidity analysis; price-series semantics remain provisional | Quantified 16 Dec comparison: 44 matching tickers; OHLC exact all-fields only 4/44; Open 44/44, High 41/44, Low 19/44, Close 7/44; Neon/IDX volume ratio median 0.4388, range 0.1661–0.8633; 44/44 IDX Value/Volume falls within Low–High; 4,447/4,447 Neon frequency fields zero; 1,994/2,048 positive value rows equal round(Close×Volume) | `daily_ohlcv` lacks row-level provider, fetched_at, volume-unit, adjustment-mode, value-source or frequency-source provenance; the current writer uses Yahoo `auto_adjust=True`, copies Volume directly, and writes value/frequency zero | Obtain official field definitions and licensed sample; decide adjusted/unadjusted price basis; validate volume units without assumed ×100; represent official, estimated and unavailable value distinctly; keep Policy A; no write/backfill/migration until separately approved. See `docs/staging-ohlcv-source-reconciliation-20261219.md` |
| Data freshness and data health | PARTIAL — Preview page exists | Expected market calendar and provider's publication/update semantics; latest expected trading date | Per-ticker OHLCV and master membership; source retrieval metadata | Distinguish fresh, stale, missing, unavailable, incomplete, and valid-empty; holidays/weekends not misclassified; report per ticker and global status; no silent empty-data fallback |
| ADMD / Wyckoff technical phase | PARTIAL — heuristic implementation | Canonical Neon STAGING OHLCV; agreed lookback and event definitions; manually reviewed labeled examples | OHLCV repository and derived features; `phase_history`, `screening_results` | Deterministic unit tests; known-example acceptance set; no zero-volume session in indicators; document that current ADMD rules are heuristics until full Wyckoff event/phase validation; no performance claim without backtest |
| Swing MA/MACD and tracker | PARTIAL — code exists; data coverage insufficient | Canonical OHLCV; minimum 400 positive-volume sessions per requested ticker; exact-date positive-volume bar; explicit strategy rules and costs | `daily_ohlcv`, `swing_trades`, `swing_signals` | MA/MACD fixtures; missing/short-history ticker blocks full-table replacement; all requested tickers must pass coverage; preserve prior tracker on failed gate; out-of-sample backtest includes costs, slippage, liquidity and drawdown |
| Fundamental analysis | NOT IMPLEMENTED / NOT VALIDATED | Permitted, authoritative issuer financial statements or licensed fundamentals feed; reporting period, publication date, restatement and corporate-action metadata | Proposed normalized income statement, balance sheet, cash-flow and filing/provenance model; not yet approved | Reconcile sample issuers to original reports; preserve fiscal periods and restatements; distinguish missing from zero; data coverage and as-of dates visible |
| Financial ratios and valuation | NOT IMPLEMENTED / NOT VALIDATED | Approved formula dictionary; sector classification; financial statements; price and shares-outstanding basis | Depends on validated fundamentals and price/corporate-action semantics | Unit tests for denominator zero/negative/missing; TTM vs annual/quarterly alignment; sector-specific applicability; independent sample reconciliation; valuation dates aligned |
| Foreign Flow Analysis | BLOCKED — source/table absent in audited snapshot | IDX Equity EoD catalogue lists Broker Statistics and Trading Summary by Investor; exact per-stock foreign buy/sell granularity, regular/non-regular scope, currency/unit and permitted use still require a data dictionary and sample | No validated `foreign_flow` table/source found in the prior schema audit; separate observation schema requires review | Obtain EoD product sample/data dictionary; reconcile dates/tickers and foreign definitions; no mixing of regular/non-regular activity; missing source shown as unavailable, not zero; licensing and display/non-display usage confirmed |
| Broker Summary Analysis | NOT IMPLEMENTED / NOT VALIDATED | Permitted broker summary source; broker-code dictionary; definition of buy/sell/net aggregation, market segment and unit | No validated broker-summary ingestion/schema found in the prior code audit | Reproducible aggregation from source fixture; mapping unknown broker codes visible; clarify broker activity is not beneficial ownership; licensing and redistribution verified |
| Integrated score / ranking | NOT READY — scale contract unresolved | Approved component definitions, weights, confidence and missing-data penalties | Existing technical strength 0–10 vs legacy `screening_results.signal_score` schema described as 0–100; canonical contract not agreed | One documented scale; missing modules not treated as zero-positive; versioned weights; no silent rescaling of historical values; rank stability and out-of-sample tests |
| Actual portfolio tracking | NOT IMPLEMENTED as user portfolio | User holdings, cash, transactions, fees/taxes, corporate actions and broker statements or user-entered records | Separate portfolio ledger; do not reuse `swing_trades` signal/backtest tracker as actual holdings | Reconcile positions, average cost, realized/unrealized P&L, cash and corporate actions to fixtures/statements; audit trail and portfolio risk metrics |
| Dashboard and Preview release | PARTIAL — CI and Preview deploy pass; end-to-end acceptance pending | Correct Preview URL and read-only role; explicit data availability/coverage states | Next.js pages and seven read-only database objects | Smoke-test pages with empty/partial/stale data; errors are visible; no accidental write routes; labels reflect partial/unavailable capabilities; accessibility and responsive checks |

## 4. Priority order and release gates

### Phase 1 — Universe and source validation (immediate priority)
1. Confirm the provenance, official field definitions, terms and permitted use for the supplied 16 and 18 December workbooks; obtain Security Type and independently verifiable listing-status evidence.
2. Continue offline parser tests across further dated samples and any authorized JSON contract; the supplied 16 and 18 December Excel samples already pass whole-workbook structural validation.
3. Resolve per-code ordinary-share class; the 19 December official Daftar Saham snapshot now covers the listed-status side for 945 codes, while trading/suspension status remains a separate dimension. Preserve unresolved instrument classes as review-required.
4. Do not change `DEFAULT_UNIVERSE` from LQ45 and do not import the 945 candidates merely because they appear in the directory.

**Exit gate:** dated source fixture, parser validation report, per-code evidence completeness report, and reproducible approved ordinary-share allowlist. Import plan remains read-only until separately approved.

### Phase 2 — OHLCV quality and history readiness
1. Reconcile price adjustment and corporate-action behavior. Current writer sets `auto_adjust=True`, which yfinance defines as automatic OHLC adjustment; persisted rows lack row-level provider/adjustment provenance, so the historical lineage remains unproven.
2. Resolve volume semantics. On 16 December, the IDX workbook's `Nilai / Volume` was within Low–High for all 44 matched codes; `Nilai / (Volume × 100)` was in range for none. This supports workbook Volume as shares in that sample. Neon volume still differs from the workbook by a non-constant ratio (median 0.4388; range 0.1661–0.8633). Do not apply a global lot multiplier.
3. Resolve value/frequency provenance. All 4,447 Neon bars have `frequency=0`; 2,399 have `value=0`; 1,994 of the 2,048 positive-value rows equal `round(close_price × volume)`, so most positive values appear estimated, not validated official turnover.
4. Obtain an authorized IDX sample/data dictionary for `Traded Volume`, `Traded Value`, `Number of Trades`, `Shares per Lot`, `Security Type`, and `Security Status`; verify usage terms before implementing any collector.
5. Design provider, fetched_at, volume-unit, price-adjustment, value-source and frequency-source provenance. Distinguish official values, proxy estimates and unavailable values. Any schema/write plan requires separate approval.
6. Produce coverage, duplicate, gap, zero-volume, stale-ticker and exact-date eligibility reports for the approved universe.
7. Collect sufficient history before any Swing full-table recomputation.

**Exit gate:** approved source semantics and full-universe data-quality report. Any STAGING write requires separate explicit approval.

Design documents added on 2026-12-19:
- `docs/staging-ohlcv-source-reconciliation-20261219.md` — same-date 44-ticker OHLCV/volume/value/frequency comparison and historical value-proxy audit.
- `docs/ohlcv-provenance-contract-proposal-20261219.md` — proposed batch provenance, adjustment/volume-unit tracking, and unavailable-vs-zero field semantics. This remains design-only; no migration or backfill is authorized.

### Phase 3 — Technical module acceptance
- Validate ADMD/Wyckoff and Swing independently using the same canonical OHLCV.
- Use reproducible manually reviewed chart examples and test fixtures.
- Complete cost-aware out-of-sample backtesting before making performance claims.

### Phase 4 — Fundamental, valuation, flow and broker modules
- Approve source rights and data dictionary before designing ingestion.
- Build and validate each module independently.
- Do not create/populate missing data tables merely to make dashboard pages appear complete.

### Phase 5 — Scoring, portfolio and release
- Freeze component scales and missing-data behavior before integrated ranking.
- Build an actual portfolio ledger independently from technical signal tracking.
- Complete end-to-end Preview acceptance, security review, operational monitoring and rollback plan before any Production request.

## 5. Immediate dependency on the user / external sources

The next item that cannot be safely fabricated by code is an actual official IDX Stock Summary export or authorized data-feed sample. A user may provide a sanitized Excel/CSV export (no credentials) for offline parser validation. For commercial/production data use, IDX data-use and licensing permission must be confirmed separately.

No connection strings, passwords, tokens, or other secrets belong in this repository or in chat.

## 6. Safety and change log for this deliverable

- This matrix is documentation only.
- No ETL run was initiated.
- No database writes, migrations, or role/secret changes were performed.
- The active scheduled ETL on `main` was left unchanged per user decision.
- No Production database or Production environment was accessed.
- PR #3 remains Draft and unmerged.


## 7. Official IDX source research update — 2026-12-19

A review of current official IDX pages and the **IDX Data Services Catalogue & Pricelist 2027 (Rev. 3)** identifies more concrete source options. These findings improve the source plan but do not grant automatic permission to scrape, store, display, or redistribute data.

### Public website observations

- The official IDX Daftar Saham page currently appears in the public index with 944 rows and these visible fields: code, company name, listing date, shares, and listing board. It does not expose a per-code ordinary/preferred security-type field in the visible table.
- The official Stock Summary page appears in the public index with a 23 November 2026 timestamp and 945 rows. Its visible download/table fields include remarks, last trading date, listed/tradable shares, daily price/volume/value/frequency, Foreign Buy/Sell, and Non-Regular volume/value/frequency.
- The 944-row Daftar Saham view and 945-row Stock Summary view are different views/snapshots. Do not force them into a one-to-one join or assume the one-row difference represents a specific security. Obtain both source files, effective dates, and source metadata before reconciliation.
- A visible Download control is evidence of a user-facing download feature, not a verified machine API contract or an unrestricted automation/redistribution license.

Official page references:
- https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- https://www.idx.co.id/en/market-data/trading-summary/stock-summary

### IDX Data Services Catalogue & Pricelist 2027 (Rev. 3)

The catalogue lists relevant licensed product fields and product families:

1. **IDX Equity Delayed Order** includes trade rows with Stock Code, Board Code, Trade Price, Trade Volume, Buyer Code, Seller Code, Buyer/Seller Type (Investor Type), and Stock Data including Security Type, Sub Sector, Listed Shares, Tradable Listed Shares, Shares per Lot and Remark2. Its Stock Summary fields include Board Code and Security Status.
2. **IDX Equity Delayed Summary** includes Stock Data fields including Security Type and Listed Shares, and Stock Summary fields including Stock Code, Stock Name, Board Code, prices, volume and value.
3. **IDX Equity EoD** is described with Equity Orderbook Summary, Broker Statistics, Index Constituent, Index Summary, Recapitulation, Trading Summary by Investor, and Public Trade Detail.
4. **IDX Data Reference for Enterprise** is described as including Financial Statements, Corporate Actions, routine listed-company reports, material disclosures, and company suspension/unsuspension reports.
5. The catalogue distinguishes Display and Non-Display usage. It defines Non-Display Category 1 for algorithmic/semi-automated/program trading and Category 2 for quantitative analysis, portfolio valuation and risk management. It states distribution restrictions for these categories and contains specific conditions for indirect delayed/EoD Category 2 use. Product suitability, agreement scope, fee, allowed retention, and any display or redistribution must be confirmed with IDX/authorized redistributor in writing before implementation.

Official catalogue:
- https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf

### Consequence for project architecture

- The public Daftar Saham and public Stock Summary pages remain discovery and sample-validation sources. They are not enough on their own to provide a verified machine-readable ordinary-share master plus authorized historical OHLCV feed.
- A licensed IDX delayed stock-data product appears to contain the exact `Security Type` and `Board Code` fields needed to resolve the per-code classification/board gap, subject to obtaining an actual authorized sample and validating definitions/effective dates.
- The IDX Equity EoD product description includes Broker Statistics and Trading Summary by Investor, making it a candidate source for Broker Summary and some investor-flow research. It does not prove that the exact foreign-flow-by-stock fields required by our strategy are included; a detailed field specification and sample are still required.
- IDX Data Reference is a candidate source for fundamental statements, corporate actions, and issuer disclosures, subject to its field specification, license and reporting-period coverage.
- Do not implement a collector or create/populate new database tables on the basis of a catalogue description alone. First obtain a field-level specification, sample, terms and authorized delivery path.

### Updated next gate

The most efficient next source-validation path is to request from IDX Data Services or an authorized redistributor:
- a sanitized sample of Stock Data containing Security Type, Board Code, Security Status and Shares per Lot;
- a Stock Summary / EoD sample with market date and raw field definitions;
- a Broker Statistics / Trading Summary by Investor field dictionary and sample;
- a Data Reference sample or field list for financial statements and corporate actions;
- written confirmation covering internal quantitative use, display, storage/history, and any redistribution.

The user may also provide an official public Download export for offline parser testing. Do not place credentials in chat or repository. Until a sample and permission scope are verified, the relevant adapters remain disabled and all unresolved security classifications remain review-required.


## 8. Binding policy override — public data only (2026-12-28)

This addendum supersedes every earlier statement in this historical matrix that recommends obtaining licensed samples, contacting IDX/vendors, requesting data dictionaries or usage rights, or confirming terms through outreach.

- Use only data that ordinary users can access publicly without payment, subscription, special credentials, or institutional/vendor contact.
- Do not purchase, subscribe, license, request samples, request quotes, or contact IDX, brokers, redistributors, vendors, or institutions for data.
- Public Stock Summary and Daftar Saham pages/downloads may be evaluated as public sources, subject to their publicly posted terms and field semantics. Public reach alone does not prove unrestricted reuse.
- Where public sources do not expose ordinary-share class, Security Status, broker-level trades, investor-category flow, or sufficient fundamentals, mark the relevant fields/features unavailable or limited. Do not infer missing facts or substitute paid/private feeds.
- The former paid acquisition plan is retired. See `docs/public-data-only-policy-20261228.md` and `docs/public-data-production-readiness-plan-20261228.md`.
- Any STAGING write, ETL run, PR merge, Production database operation, or Production deployment remains subject to separate explicit owner approval.

This is the governing policy for all future work. Historical product/pricing research elsewhere in this file is retained only as context and is not an active task list.
