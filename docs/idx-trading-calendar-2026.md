# IDX exchange trading calendar — 2026 reviewed baseline

**Status:** implemented as a local, deterministic calendar utility; not wired into the dashboard, ETL, or freshness service yet.

## Authoritative source

- IDX Announcement: **Peng-00171/BEI.POP/09-2025**, dated 23 September 2025.
- Title: Kalender Libur Bursa Tahun 2026.
- Source document: https://www.idxcarbon.co.id/document/share/158/0a901391-a0ad-4ca5-930e-2788cb7eb27f
- Published total: **239 trading days** in 2026.
- The announcement explicitly says the calendar may be amended later if Bank Indonesia clearing operations or government holiday decisions change.

## Implementation

`src/data/idx_trading_calendar.py` provides:
- `get_idx_exchange_day_status(date)`: `TRADING_DAY`, `EXCHANGE_HOLIDAY`, `WEEKEND`, or `UNSUPPORTED_CALENDAR`.
- `require_idx_trading_day(date)`: accepts only an explicitly supported exchange trading date.
- `list_idx_trading_days(2026)`: generates the 2026 dates and checks the result against IDX's published count of 239.

The 22 weekday closure dates are transcribed from the announcement. Weekends are classified separately.

## Fail-closed policy

- No weekday heuristic is allowed outside a reviewed calendar year.
- Dates in 2027 currently return `UNSUPPORTED_CALENDAR`; they are not presumed to be trading days.
- A future official amendment must be recorded as a new dated calendar revision, with its source and effective date retained.
- A calendar status does not prove that a particular security traded; stock-specific eligibility remains governed by verified ordinary-share master membership and Policy A.
- This calendar utility does not connect to Neon, write data, run ETL, or infer missing candles.

## Verification

Unit tests assert:
- 239 trading days in 2026;
- 30 December is the last trading day in the year;
- 31 December is an exchange holiday;
- weekends and holidays are not trading dates;
- unknown 2027 dates fail closed.
