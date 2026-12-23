# OHLCV freshness monitor — STAGING integration

**Branch:** `feature/hybrid-preview-foundation`  
**Scope:** bounded, read-only Neon STAGING fetch plus pure assessment. No writes, migrations, ETL execution, dashboard wiring, or deployment.

## Entry point

Use `src.data.ohlcv_freshness_service.build_staging_freshness_report`.

The caller must provide both:
1. `expected_trade_date`: an exact BEI trading date from an authoritative exchange calendar. Do not derive it from weekdays or the current date.
2. `approved_tickers`: an explicitly reviewed ordinary-share allowlist across IDX boards. There is no implicit universe and no LQ45 default.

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

The result includes the expected date, source/provenance, fetched timestamp, read-only marker, fresh count, per-status counts, completeness flag, and per-ticker status. Status definitions are in [the pure monitor contract](ohlcv-freshness-monitor-contract.md).

## Verification

Unit tests inject a fake fetcher. They verify explicit STAGING source selection, date/ticker forwarding, STAGING-only provenance, fail-closed behavior, and the absence of a write interface. They do not open a database connection.
