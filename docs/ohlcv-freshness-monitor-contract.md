# OHLCV freshness monitor — implementation contract

**Branch:** `feature/hybrid-preview-foundation`  
**Scope:** pure assessment logic; no database connection, ETL, schema change, network request, or deployment.

## Purpose

Assess whether each ticker in an explicitly supplied ordinary-share universe has a valid, positive-volume candle on one explicitly supplied BEI trading date. The expected date must come from an authoritative BEI calendar; the monitor must not treat every weekday as a trading day.

## Status contract

| Status | Meaning |
|---|---|
| `FRESH` | Valid OHLC geometry and positive volume on the expected date |
| `ZERO_VOLUME` | Expected-date candle exists and is structurally valid, but volume is zero |
| `MISSING_EXPECTED_DATE` | No candle exists on the expected date |
| `NO_HISTORY` | No OHLCV history exists for the ticker |
| `INVALID_BAR` | Expected-date candle has invalid OHLC geometry or null/negative volume |
| `FUTURE_DATA` | Latest available observation is later than the expected date |

The report includes counts, per-ticker statuses, expected date, and an `is_complete` flag. Completeness is true only if every expected ticker is FRESH.

## Relationship to Policy A

Raw zero-volume bars remain stored and auditable. They are not fresh for screening and are not active indicator sessions. A missing expected-date candle does not deactivate the ticker in the security master; it only excludes it from that day's screen.

## Boundaries

- The function is pure and consumes canonical OHLCV frames.
- It performs no database reads/writes and no network calls.
- It does not infer BEI holidays or expected trading dates.
- It does not establish source provenance, price-adjustment policy, or volume units.
- It is not yet wired to the dashboard or scheduled ETL.
- A later read-only STAGING adapter may supply the frames and an approved universe/calendar, but connection and integration require a separate audited step.

## Acceptance

Unit tests cover fresh, missing, no-history, zero-volume, invalid-candle, future-data, normalized ticker input, empty universe, and duplicate daily dates.
