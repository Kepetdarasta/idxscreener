# IDX Screener module readiness audit — 2026-12-15

**Repository:** `Kepetdarasta/idxscreener`  
**Branch inspected:** `chore/staging-schema-audit-workflow`  
**Scope:** source-code and schema inspection only. No database reads/writes, ETL execution, deployment, or live market-data requests were performed for this audit.

## 1. Executive conclusion

The current codebase contains two meaningful price/volume analysis tracks:
- ADMD/Wyckoff phase detection (accumulation, markup, distribution, markdown).
- Swing crossover analysis (MA and MACD), including a position tracker and a combined ADMD + swing page.

However, the agreed product priorities are not yet implemented as complete, validated modules. In particular, no dedicated implementation files for Fundamental Analysis, Financial Ratio & Valuation, Broker Summary Analysis, Foreign Flow ingestion/analysis, or Portfolio Tracking were found in the inspected branch tree. There are UI/data-query references to foreign flow, but the audited Neon schema snapshot did not contain the foreign_flow table.

The project must not be described as a complete hybrid investment screener yet. It is currently closer to a price/volume-based technical screening application with a partially integrated web dashboard.

## 2. Module-by-module findings

### A. Fundamental Analysis — NOT IMPLEMENTED / NOT VALIDATED
- No dedicated fundamental-analysis source module was present in the inspected repository tree.
- No audited ingestion or provenance pipeline for financial statements, earnings, balance sheets, cash flows, or corporate actions was identified.
- The current stock detail page data contract is centered on OHLCV, ADMD phase history, latest screening result, and technical checklist.

**Required next work:** define source coverage, reporting-period model, statement normalization, restatement handling, data lineage, and company-level reconciliation before calculating fundamental scores.

### B. Financial Ratio & Valuation — NOT IMPLEMENTED / NOT VALIDATED
- No dedicated ratio/valuation engine or tests were found in the inspected branch tree.
- No validated treatment for trailing twelve months, annual vs quarterly alignment, negative earnings, financial-sector ratios, or missing denominators was identified.

**Required next work:** agree formulas and sector-specific applicability first; then implement pure calculation functions with fixtures and independent reconciliation.

### C. Foreign Flow Analysis — INCOMPLETE / DATA BLOCKED
- `src/dashboard/db.py` contains a read-only query to `foreign_flow` and catches query failures by returning an empty dataframe.
- The previously completed Neon STAGING schema audit found no `foreign_flow` table.
- No dedicated foreign-flow collector or validated source adapter was identified in the inspected tree.
- A UI fallback to empty data can make the feature appear merely blank rather than clearly unavailable.

**Required next work:** source/licensing assessment, documented semantics (net value vs volume, regular vs non-regular market), source date/freshness, and explicit UI state for unavailable data. Do not create/populate the table until a source and schema design are reviewed.

### D. Broker Summary Analysis — NOT IMPLEMENTED / NOT VALIDATED
- No broker-summary ingestion, broker-code mapping, broker activity model, or broker analysis module was found in the inspected branch tree.
- No validated distinction between broker transaction data and investor beneficial ownership was identified.

**Required next work:** confirm an authoritative permitted source, define buy/sell aggregation and broker-code semantics, and add reproducible fixtures.

### E. Wyckoff / ADMD — PARTIALLY IMPLEMENTED
Files include:
- `src/signals/accumulation.py`
- `src/signals/markup.py`
- `src/signals/distribution.py`
- `src/signals/markdown.py`
- `src/signals/screener.py`
- `src/signals/risk_manager.py`

Observed implementation:
- Accumulation uses Bollinger Band width contraction, OBV slope, and optional volume dry-up.
- Mark Up requires prior accumulation, breakout above prior resistance, volume confirmation, and OBV confirmation.
- Distribution is a price-stagnation/slight-decline plus high-volume proxy.
- Risk manager derives entry, stop, target, and RR for Mark Up signals.
- Shared OHLCV Policy A is applied before signal detection.

Limitations:
- These are price/volume heuristics, not a complete Wyckoff event/structure model with validated Spring, UTAD, SOS, SOW, LPS, range boundaries, and phase context.
- No module-level end-to-end acceptance report against manually labeled market examples was identified.
- The actual input universe defaults to `config.DEFAULT_UNIVERSE`, which is explicitly `LQ45`.

**Required next work:** retain current ADMD as a clearly labeled heuristic baseline; do not overstate it as full Wyckoff until event/structure definitions and validation examples are added.

### F. Swing Analysis — IMPLEMENTED, NOT PROVEN PROFITABLE
Files include:
- `src/swing/ma_cross.py`
- `src/swing/macd_cross.py`
- `src/swing/swing_setup.py`
- `src/swing/swing_screener.py`
- `src/swing/trend_tracker.py`
- `etl_swing.py`

Observed implementation:
- MA5/MA20 and MACD crossover signals.
- Swing setup with ATR-derived stop/target.
- Tracker models pending/open/closed positions.
- Web pages expose Cross MA and ADMD+Swing combination.

Important caveat:
- The Cross MA page itself states that historical testing has not shown positive average returns after costs and says the signal is a trend marker, not a standalone buy signal.
- The tracker rules documented in code do not use a stop loss; worst adverse movement is recorded for visibility.
- Swing code also defaults to `config.DEFAULT_UNIVERSE` (LQ45).

**Required next work:** preserve this caveat in the UI; rerun a reproducible out-of-sample backtest with transaction costs, slippage, liquidity constraints, and drawdown metrics before making performance claims.

### G. Portfolio Tracking — NOT IMPLEMENTED AS A USER PORTFOLIO
- `swing_trades` is a technical-signal position tracker, not a user portfolio ledger.
- No audited holdings, cash balance, transactions, average-cost, realized/unrealized P&L, corporate-action adjustment, or portfolio risk module was found in the inspected tree.

**Required next work:** design a separate user-owned portfolio model; do not conflate strategy backtest positions with actual user holdings.

## 3. Cross-cutting issues that must be resolved

### 3.1 Universe scope is still LQ45 in runtime defaults
- `config.py` defines `DEFAULT_UNIVERSE = LQ45`.
- `src/signals/screener.py` and `src/swing/swing_screener.py` use `cfg.DEFAULT_UNIVERSE` when tickers are not supplied.
- Therefore, the agreed all-ordinary-shares scope is not active in the current runtime defaults.
- Do not simply replace LQ45 with all 944 candidates: first complete the per-code ordinary-share/listing admission gate and generate an approved allowlist.

### 3.2 Score scale mismatch risk
- `schema_v2.sql` describes `screening_results.signal_score` as a 0–100 score.
- ADMD detectors and swing setup code emit strength values on a 0–10 scale.
- Web code reads `signal_score` as `score` and displays it without a verified conversion contract.
- Before using the score in an integrated ranking, define one canonical scale, migration/backfill rules, and UI labels. Do not silently multiply or reinterpret historical scores.

### 3.3 Legacy Streamlit swing database connector
- `src/dashboard/db_swing.py` reads `DATABASE_URL` from environment or Streamlit secrets.
- This is a legacy read-only query path separate from the ETL STAGING guard. It is not constrained by the same explicit `IDX_ETL_TARGET=STAGING` check.
- Do not use it for staging validation unless its connection target is explicitly verified. Prefer the audited Neon STAGING workflow and web runtime configuration under controlled credentials.

### 3.4 Silent fallbacks can conceal missing data
- `src/dashboard/db.py::get_foreign_flow()` catches all exceptions and returns an empty dataframe.
- `web/lib/data.ts::getIndexSeries()` catches query errors and returns an empty list.
- These patterns keep pages rendering but can hide schema/source failures. UI should distinguish `unavailable`, `not configured`, `stale`, and `valid but empty`.

### 3.5 Data source and unit semantics
- OHLCV is fetched through yfinance using IDX ticker suffix configuration.
- Confirm volume unit, adjusted/unadjusted price behavior, corporate-action effects, trading-date timezone, and source freshness before using the same values for valuation or historical performance.
- Do not mix foreign/broker values, regular and non-regular market activity, or lot/share units without an explicit data dictionary.

## 4. Current capability map

| Capability | Code present | Data source validated | End-to-end validated | Readiness |
|---|---:|---:|---:|---|
| ADMD technical phase | Yes | Partial (Yahoo OHLCV path) | Not fully | Partial |
| MA/MACD swing | Yes | Partial (Yahoo OHLCV path) | Not fully | Partial |
| Fundamental analysis | No dedicated module | No | No | Not ready |
| Financial ratios/valuation | No dedicated module | No | No | Not ready |
| Foreign flow | Query/UI reference only | No | No | Blocked |
| Broker summary | No dedicated module | No | No | Not ready |
| Full ordinary-share universe | Admission tooling only | Per-code evidence incomplete | No | Blocked |
| User portfolio tracking | No | No | No | Not ready |
| Integrated score | Legacy field and technical strengths exist | No canonical validated score contract | No | Not ready |

## 5. Recommended order of work

1. Finish official IDX source/sample validation and per-code universe admission. Keep the allowlist fail-closed.
2. Establish an OHLCV data-quality baseline and source/freshness policy for the approved universe.
3. Stabilize ADMD and swing as two distinct technical modules; document limitations and verify date/volume semantics.
4. Build fundamental statement ingestion and reconciliation.
5. Build financial ratios and valuation with sector-aware formulas and tests.
6. Add foreign flow and broker summary only after permitted sources and data definitions are established.
7. Define integrated score after all component scales and missing-data rules are stable.
8. Build a separate actual portfolio ledger and monitoring module.
9. Run reproducible out-of-sample backtests and operational acceptance before production approval.

## 6. Safety and release status

- This audit changed no application code and performed no DB writes or ETL.
- Keep PR #2 Draft and unmerged; its branch delta is broad (135 commits / 68 files relative to `main` at the inspected baseline).
- Keep Neon STAGING only for future approved testing.
- Do not change `DEFAULT_UNIVERSE` from LQ45 until the approved ordinary-share allowlist exists.
- Do not enable foreign/broker data collection until source rights and schema are reviewed.
- No production deployment is recommended at this point.

## 7. Immediate next deliverable

Create a module acceptance matrix with explicit owner inputs, source dependency, schema dependency, tests, and acceptance criteria. Then address the universe/source blocker before adding new feature code.
