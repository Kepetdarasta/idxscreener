# IDX exchange trading calendar — 2026–2027 reviewed baseline

**Status:** implemented as a local, deterministic calendar utility; not wired into the dashboard, ETL, or freshness service yet.

## Sources and provenance

### 2026
- IDX Announcement: **Peng-00171/BEI.POP/09-2025**, dated 23 September 2025.
- Title: Kalender Libur Bursa Tahun 2026.
- Primary document: https://www.idxcarbon.co.id/document/share/158/0a901391-a0ad-4ca5-930e-2788cb7eb27f
- Published total: **239 trading days**.
- The announcement explicitly allows later amendments if Bank Indonesia clearing operations or government holiday decisions change.

### 2027
- IDX Announcement: **Peng-00169/BEI.POP/09-2026**, dated 16 September 2026.
- Correction notice: **Peng-00171/BEI.POP/09-2026**, reported 17 September 2026; reported as a correction to wording, not trading dates.
- Published total: **241 trading days**.
- Cross-checked transcriptions:
  - IDXChannel, 17 September 2026: https://www.idxchannel.com/market-news/dear-investor-ini-kalender-libur-bursa-efek-indonesia-2027
  - Bisnis.com, 17 September 2026: https://market.bisnis.com/read/20260917/7/2004918/kalender-libur-bursa-efek-indonesia-bei-terbaru-2027-cek-jadwal-perdagangan-saham
- The original 2027 PDF was not located in the public IDX search during this implementation. The announcement number, dates, and 241-day total are independently cross-checked against the two reports above; the primary PDF should be attached to the project evidence register when obtained.

## Implementation

`src/data/idx_trading_calendar.py` provides:
- `get_idx_exchange_day_status(date)`: `TRADING_DAY`, `EXCHANGE_HOLIDAY`, `WEEKEND`, or `UNSUPPORTED_CALENDAR`.
- `require_idx_trading_day(date)`: accepts only an explicitly supported exchange trading date.
- `list_idx_trading_days(year)`: generates dates and checks the result against the published annual total (239 for 2026; 241 for 2027).

The 22 weekday closure dates in 2026 and 20 weekday closure dates in 2027 are transcribed from the exchange calendars. Weekends are classified separately.

## Fail-closed policy

- No weekday heuristic is allowed outside a reviewed calendar year.
- 2028 and later currently return `UNSUPPORTED_CALENDAR`; they are not presumed to be trading days.
- Later exchange amendments must be recorded as a new dated calendar revision, with source and effective date retained.
- 2027's original exchange PDF remains an evidence follow-up; its calendar is cross-checked against two independent transcriptions of the cited official announcement.
- A calendar status does not prove that a particular security traded; stock-specific eligibility remains governed by verified ordinary-share master membership and Policy A.
- This calendar utility does not connect to Neon, write data, run ETL, or infer missing candles.

## Verification

Unit tests assert:
- 239 trading days in 2026 and 241 in 2027;
- 30 December 2026 and 30 December 2027 are the last trading days in their years;
- 31 December 2026 and 31 December 2027 are exchange holidays;
- 4 January 2027 is open, 5 January is closed, and 6 January is open;
- weekends and holidays are not trading dates;
- unsupported future years fail closed.
