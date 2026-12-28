# Web Runtime vs Neon STAGING Schema Audit — 2026-12-15

## Scope and evidence

Read-only review of the Next.js application SQL and the GitHub Actions artifact
`idxscreener-staging-schema-metadata-138` from workflow run
`49470695548` (commit `79a4e0dc2c40f3abc83c628ae1cfe5a9e3851c48`).

The artifact reports database `neondb`, generated at
`2026-12-15T05:24:55Z`. No database writes, ETL, merge, or deployment were
performed. This audit does not inspect Vercel environment-variable values.

## Application SQL compatibility

| Application query | Required objects/columns | STAGING metadata | Result |
|---|---|---|---|
| Header IHSG | `market_index(index_code, trade_date, close_price)` | Present | Compatible |
| Screener stock master | `stocks(stock_code, stock_name, sector, is_active)` | Present | Compatible |
| Screener latest signal | `v_screening_latest(stock_code, signal_score, phase, risk_reward_ratio, screen_date)` | View present; all referenced columns appear in its definition | Compatible |
| Daily price changes | `daily_ohlcv(stock_code, trade_date, close_price)` | Present | Compatible |
| Stock detail OHLCV | `daily_ohlcv(stock_code, trade_date, high_price, low_price, close_price, volume)` | Present | Compatible |
| Stock detail phase history | `phase_history(stock_code, phase, phase_start, phase_end, duration_days, price_at_start, price_at_end, price_change_pct)` | Present | Compatible |
| Stock detail latest setup | `screening_results(stock_code, screen_date, phase, signal_score, entry_price, stop_loss, target_price, risk_reward_ratio)` | Present | Compatible |

The application queries in `web/lib/data.ts` therefore match the captured
STAGING table/view column metadata. This is a metadata-level compatibility
finding, not proof that every query has been executed successfully against
the live database.

## Read-only role and security observations

The captured metadata lists `dashboard_ro` with SELECT grants on:
- `stocks`, `daily_ohlcv`, `market_index`, `phase_history`,
  `screening_results`, `v_active_phases`, and `v_screening_latest`.

The artifact reports row-level security disabled on the captured public tables.
The web application uses server-side `DATABASE_URL` in `web/lib/db.ts`.
The source comment says this should be the `dashboard_ro` connection, but
neither the code nor this artifact proves which credential is configured in
Vercel. The actual Vercel variable must be verified in the deployment
environment without exposing its value. It must be a read-only STAGING
credential until production release is separately approved.

## Current data limitations in STAGING

The same workflow artifact reports:
- Database: `neondb`.
- `stocks`: 45 rows, 45 distinct codes, all active.
- All 45 stock rows have OHLCV; 899 of the 944 source candidates are absent
  from the master and have no OHLCV.
- All 45 master rows lack listing-board metadata.
- The special-monitoring field is absent.
- `daily_ohlcv`: 4,359 rows, from 2026-06-22 through 2026-12-11.

Thus the web's current data queries are structurally compatible, but the
application is not yet demonstrating the agreed full ordinary-share universe.
It can only display the current 45-row STAGING master and its available data.

## Runtime behavior and release gates

- `web/app/layout.tsx` sets `dynamic = "force-dynamic"`, appropriate for
  request-time server reads from Neon.
- `web/lib/db.ts` constructs the Neon client from `DATABASE_URL`; no runtime
  target guard exists in the web app.
- CI's Next.js build uses a dummy `DATABASE_URL`; this validates compilation
  and build, not live STAGING connectivity or query execution.
- No evidence in this audit confirms the Vercel Preview deployment is wired
  to STAGING or that a Preview smoke test has passed.

### Decision

**Schema compatibility: PASS at metadata/query-column level.**

**Runtime connectivity and environment isolation: NOT VERIFIED.**

**Full-universe/data readiness: NOT READY.**

**Production deployment: HOLD.** Before any release, verify the Vercel Preview
environment is configured with the STAGING `dashboard_ro` connection, run
read-only smoke tests for the screener, stock detail, and IHSG header, and
record the observed result. Keep production deployment and all database writes
blocked until explicitly approved.
