# IDX Screener — Project Baseline and Recovery Roadmap
**Assessment date:** 2026-12-15  
**Repository:** `Kepetdarasta/idxscreener`  
**Working branch:** `chore/staging-schema-audit-workflow`  
**Database scope:** Neon STAGING only

## 1. Executive status

The project has a substantially improved safety and CI foundation, but it is not production-ready and does not yet meet the original product objective: a hybrid investment/trading screener covering all verified ordinary shares listed on IDX.

The immediate objective is to complete and validate the data foundation before resuming feature expansion. No production deployment, production database write, ETL execution, or PR merge is authorized by this baseline.

## 2. Original product direction

IDX Screener is intended as a hybrid investment + trading system with a swing horizon of several days to several weeks. The agreed analysis priorities are:
1. Foreign Flow Analysis
2. Broker Summary Analysis
3. Fundamental Analysis
4. Wyckoff Enhancement
5. Financial Ratio & Valuation
6. Portfolio Tracking

The wider workflow should connect market/sector context, fundamentals, valuation, flow/broker activity, Wyckoff/technical structure, integrated scoring, and portfolio monitoring. The universe target is all listed ordinary shares across IDX boards, not an LQ45-only universe.

## 3. Verified engineering baseline

Latest relevant commit: `f22c1bf8b74b91265e977847ffbfd3eb06f4272e`.

### CI and application
- Application CI on commit `f22c1bf8`: Python compile passed; complete unittest discovery passed; 944-candidate read-only import-plan dry run passed; ESLint passed; TypeScript check passed; Next.js production build passed.
- Shared OHLCV Policy A tests passed.
- Neon STAGING schema metadata audit completed successfully in read-only mode.
- Vercel Preview for the branch reported Ready. This is not a production deployment and is not proof of data readiness.

### Safety controls
- ETL requires explicit STAGING target and `STAGING_DATABASE_URL`; it does not fall back to `DATABASE_URL`.
- Scheduled ETL trigger is disabled; workflow is manual with explicit confirmation.
- Legacy ticker-only `sync_stocks()` is blocked before SQL.
- Policy A retains zero-volume raw bars, excludes zero-volume sessions from indicators, and requires a positive-volume candle on the exact screening date for daily eligibility.
- No database write or ETL run is part of this assessment.

## 4. Universe and data baseline

### Candidate universe
- IDX workbook snapshot: 944 unique candidate codes.
- Company metadata joined to all 944 candidate codes.
- Listing-board metadata missing for 3 codes: BWPT, PYFA, MBMA. Do not infer or fill these values without authoritative evidence.
- KSEI reconciliation: 942 matches and 2 unmatched candidates (AMAN, PRIM). A KSEI match confirms directory membership only; it does not prove ordinary-share class.
- Verified ordinary-share admissions: 0.
- Verified current listing statuses: 0.
- Approved import-plan rows: 0. This is the intended fail-closed result, not a CI failure.

### Neon STAGING snapshot (read-only audit)
- `public.stocks`: 45 rows / 45 distinct codes.
- Source candidates already in master: 45.
- Source candidates missing from master: 899.
- Master codes absent from source snapshot: 0.
- Duplicate master codes among source matches: 0.
- Master rows missing board metadata: 45.
- Master rows with OHLCV: 45.
- Source candidates without OHLCV: 899.
- `daily_ohlcv`: 4,359 rows; first date 2026-06-22; latest date 2026-12-11.
- All 45 existing master rows were active in the audit snapshot.
- The stocks schema has no special-monitoring field.

These figures are a dated audit snapshot, not a live guarantee. Refresh the read-only audit before any future staging import plan is approved.

## 5. Feature readiness assessment

| Workstream | Current assessment | Evidence needed to call it complete |
|---|---|---|
| Application foundation | CI/build pass | End-to-end smoke test with real STAGING data |
| Universe admission | Not ready | Per-code ordinary-share and listing evidence |
| OHLCV ETL | Partially ready | Full-universe coverage, history quality, freshness, duplicate and gap audit |
| Fundamental analysis | Not validated | Source lineage, calculations, coverage and sample-company reconciliation |
| Financial ratios & valuation | Not validated | Formula review, period alignment, missing-data policy and independent checks |
| Foreign flow | Blocked/incomplete | Reliable permitted source, semantics, coverage and reconciliation |
| Broker summary | Not validated | Source availability, broker-code mapping and reproducible aggregation |
| Wyckoff/technical | Partially implemented, integration unproven | Shared OHLCV integration, reproducible examples and edge-case tests |
| Integrated score/backtest | Not ready | Defined weights, missing-data treatment, out-of-sample backtest and risk metrics |
| Portfolio tracking | Not validated | Persisted positions, corporate actions, P&L and risk reconciliation |

Do not present a feature as operational merely because source files or UI components exist.

## 6. Immediate release and repository controls

Pull Request #2 remains **open, draft, and unmerged**. It currently represents a cumulative branch delta of 135 commits and 68 changed files relative to `main`, not a parser-only change. Do not merge this PR as a single release unit. Before any merge proposal, perform a file-by-file scope review and split/rebase work into coherent, independently testable changes where practical.

The latest CI pass does not validate the live IDX Stock Summary source contract. The parser remains provisional until an official sample/export is validated. Do not implement unauthorized scraping or bypass access controls.

## 7. Recovery roadmap and exit gates

### Phase 0 — Baseline and scope control
**Status: documented; ongoing.**
- Preserve this baseline.
- Keep all work on the staging branch.
- Review PR scope and isolate changes before any merge discussion.
- Keep production and database writes off-limits.

**Exit gate:** branch scope is understood, CI green, no unreviewed production-impacting change.

### Phase 1 — Official source validation and universe admission
**Next priority.**
- Obtain/validate an official IDX Stock Summary sample or authorized data export.
- Confirm parser field names, pagination, date semantics, and coverage against the sample.
- Obtain authoritative per-security class evidence and separate listing/trading status evidence.
- Resolve BWPT/PYFA/MBMA board metadata from official sources.
- Keep all unverified records pending; do not bulk-promote the 944 candidates.

**Exit gate:** source contract validated; evidence completeness and approved ordinary-share allowlist reported per code; import plan reviewed with zero writes.

### Phase 2 — Full-universe OHLCV readiness
- Design and review a STAGING-only import plan.
- Confirm target table constraints and schema compatibility.
- Build OHLCV ingestion and history coverage reports for admitted codes.
- Validate Policy A, freshness, duplicate dates, gaps, stale securities, zero-volume rows, and date alignment.

**Exit gate:** reproducible full-universe data-quality report and explicit approval before any STAGING write.

### Phase 3 — Analysis module validation
Validate each of the six priority modules independently, including data lineage, calculations, missing-data behavior, reproducible examples, and UI output.

**Exit gate:** module-level acceptance tests and documented coverage/limitations.

### Phase 4 — Integrated scoring and backtesting
Define score semantics, weights, data availability penalties, and risk filters. Run historical and out-of-sample tests with transaction-cost assumptions and report drawdown, expectancy, turnover, and robustness.

**Exit gate:** reproducible backtest and reviewed scoring methodology; no performance claims without evidence.

### Phase 5 — Portfolio and production readiness
Complete portfolio tracking, operational monitoring, backups, rollback, security review, and final regression tests.

**Exit gate:** explicit user approval for production deployment and any production database operation.

## 8. Operating rules

1. STAGING only until explicit approval changes the scope.
2. No ETL execution or database writes without explicit approval.
3. No merge to `main` or production deployment without explicit approval.
4. Never infer ordinary-share class from ticker presence, KSEI membership, board, or aggregate counts.
5. Keep listing status distinct from trading/suspension status.
6. Keep missing data visible; do not silently substitute or fabricate values.
7. Report verified results separately from assumptions and pending work.

## 9. Next concrete action

Continue Phase 1 with official-source validation. First inspect the existing IDX Stock Summary endpoint contract and parser readiness notes, then obtain an official sample or permitted export and validate the parser offline. In parallel, research issuer-specific official class/listing evidence without changing the review register to approved. Do not write to Neon STAGING.
