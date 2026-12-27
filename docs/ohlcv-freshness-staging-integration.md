# OHLCV freshness monitor — STAGING integration

**Branch:** `integration/production-candidate-20261227`  
**Scope:** bounded, read-only Neon STAGING fetch plus pure assessment and calendar-aware Data Health UI. No writes, migrations, ETL execution, or Production deployment side effects.

## Entry point

Use `src.data.ohlcv_freshness_service.build_staging_freshness_report`.

The caller must provide both:
1. `expected_trade_date`: an exact date that passes `require_idx_trading_day` in the reviewed IDX calendar. The supported baseline currently covers 2026 and 2027; unknown years, weekends, and exchange holidays are rejected before any fetch.
2. `approved_tickers`: an explicitly reviewed ordinary-share allowlist across IDX boards. There is no implicit universe and no LQ45 default.

Calendar provenance is returned with the report. Calendar sources and remaining evidence limitations are documented in [IDX trading calendar](idx-trading-calendar-2026.md).

The service calls the shared repository with `source="neon_staging"` and `end_date=expected_trade_date`. It accepts only canonical batches whose provenance is `neon_staging_daily_ohlcv`; it does not retry with Yahoo or another source.

## Connection safety

The default repository path uses the existing Neon STAGING reader, which requires:
- `IDX_ETL_TARGET=STAGING`
- `STAGING_OHLCV_READONLY_DATABASE_URL`
- Neon `neondb` endpoint authenticated as `hybrid_preview_ro`
- a transaction verified as read-only

There is no fallback to `DATABASE_URL` or `STAGING_DATABASE_URL`. Do not paste credentials into source files, logs, chat, or command output.

## Example (Python)

```python
from src.data.ohlcv_freshness_service import build_staging_freshness_report

# Supply these from reviewed, authoritative project inputs:
expected_trade_date = "YYYY-MM-DD"
approved_tickers = load_reviewed_ordinary_share_allowlist()

report = build_staging_freshness_report(expected_trade_date, approved_tickers)
print(report)
```

This example is an integration contract, not a command to connect. A real STAGING read should be separately authorized before execution. The service does not itself validate that a supplied ticker list came from the approved governance process; that remains the caller's responsibility.

## Report

The Python service result includes the expected date, calendar source, source/provenance, fetched timestamp, read-only marker, fresh count, per-status counts, completeness flag, and per-ticker status. The web Data Health page now independently applies the reviewed 2026–2027 exchange calendar and classifies each active master row into FRESH, ZERO_VOLUME, MISSING_EXPECTED_DATE, NO_HISTORY, INVALID_BAR, or FUTURE_DATA. It uses the most recent completed trading date strictly before the current Jakarta date so an in-progress session is not declared stale before EOD publication. The page only executes SELECT queries through the Preview read-only database guard; it does not call the Python service, run ETL, or write data. Status definitions are in [the pure monitor contract](ohlcv-freshness-monitor-contract.md).

## Verification

Unit tests inject a fake fetcher. They verify:
- supported trading dates pass through to the bounded STAGING fetch;
- weekends, exchange holidays, and unsupported calendar years are rejected before the fetcher is called;
- explicit STAGING source selection and date/ticker forwarding;
- STAGING-only provenance and fail-closed behavior;
- absence of a write interface.

No live Neon query is performed by these tests. A separate, read-only Preview audit on 2026-12-27 confirmed 45 active master rows, zero without history, zero rows on expected completed session 2026-12-23, 45 rows older than that date, and latest actual date 2026-12-18.
