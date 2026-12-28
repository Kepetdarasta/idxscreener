# STAGING OHLCV Live Read-only Audit — 2026-12-28

**Neon project:** `sparkling-poetry-33862294`  
**Branch:** `preview/integration/production-candidate-20261227` (`br-falling-dream-aojvu13q`)  
**Database:** `neondb`  
**Role:** `hybrid_preview_ro`  
**Mode:** SELECT-only via least-privilege role; no writes.

## Verified access configuration

The Preview-only Vercel variable `STAGING_OHLCV_READONLY_DATABASE_URL` was created as a sensitive secret scoped only to the Git branch `feature/full-ordinary-share-universe`. It points to the STAGING branch above, database `neondb`, through the Neon pooler and authenticates as `hybrid_preview_ro`.

Before adding the secret, role privileges were checked:
- CONNECT to database: true.
- USAGE on public schema: true.
- SELECT on `public.daily_ohlcv`: true.
- INSERT / UPDATE / DELETE on `public.daily_ohlcv`: false / false / false.

Vercel runtime health then returned HTTP 200, `ok=true`, environment `preview`, and all six checks passed: database, role, connect, schema, select, writesBlocked.

## Live database coverage (read-only query)

| Metric | Result |
|---|---:|
| Master stocks | 45 |
| Active master stocks | 45 |
| OHLCV rows | 4,579 |
| Stocks with OHLCV | 45 |
| Distinct trading dates | 103 |
| First trade date | 2026-06-22 |
| Latest trade date | 2026-12-23 |
| Positive-volume rows | 4,569 |
| Zero-volume rows | 10 |
| Null-volume rows | 0 |
| Negative-volume rows | 0 |
| Minimum candles per stock | 60 |
| Average candles per stock | 101.76 |
| Maximum candles per stock | 103 |
| Stocks with at least 400 positive-volume sessions | 0 |
| Stocks updated on 2026-12-23 | 45 |
| Stocks with positive volume on 2026-12-23 | 44 |

The 2026-12-23 exact-date screen eligibility is 44/45 stocks. One zero-volume row remains in history, consistent with Policy A. No stock meets the 400-active-session swing-history threshold.

## Preview smoke tests

The successful Preview deployment was tested:
- `/api/runtime-health`: HTTP 200, `ok=true`, six checks pass.
- `/`, `/all`, `/siklus`, `/kombinasi`, `/data-health`, `/heatmap`, `/watchlist`, `/stocks/EXCL`: HTTP 200; application content present; no generic application/server error detected.
- `/api/stocks?codes=EXCL,BBCA`: HTTP 200, two records returned.

Deployment: `dpl_E1cRxUJMy9tDF7yEJZLYVBuZY9Mr`  
Preview URL: https://idxscreener-px6ncakce-kepet.vercel.app  
Commit: `6e6c10726b84e0ce27ea33ad8c519ff986ea7c81`

## Interpretation and remaining blockers

This is a fresh read-only audit of the existing 45-stock STAGING master, not the full IDX universe. It confirms the Preview connection issue is resolved and coverage metrics can be queried safely. It does not validate or expand the 945-candidate ordinary-share universe.

The historical 916-stock / 290,216-row snapshot from 2026-12-07 belongs to a different prior database snapshot and must not be combined with these STAGING counts.

Remaining work:
1. Reconcile the 945-code candidate board metadata discrepancy.
2. Gather explicit public per-security evidence of ordinary-share class and current listing status.
3. Validate OHLCV source semantics and broader ticker coverage independently before any new import.
4. Prepare a separate STAGING import proposal only after evidence passes and explicit owner approval.

## Safety

No Production database was accessed or modified. No STAGING data was written, no ETL ran, no schema migration occurred, no schedule was activated, and no PR was merged or deployed to Production. The Vercel secret is scoped to Preview branch `feature/full-ordinary-share-universe` only.
