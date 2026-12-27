"""Versioned, fail-closed IDX exchange-day calendar.

2026 is transcribed from IDX Announcement Peng-00171/BEI.POP/09-2025.
2027 is transcribed from IDX Announcement Peng-00169/BEI.POP/09-2026 and its
reported 17 September 2026 correction (Peng-00171/BEI.POP/09-2026).
Both calendars may be amended by later exchange notices.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

CALENDAR_SOURCES = {
    2026: {
        "announcement": "Peng-00171/BEI.POP/09-2025",
        "announced_on": "2025-09-23",
        "url": (
            "https://www.idxcarbon.co.id/document/share/158/"
            "0a901391-a0ad-4ca5-930e-2788cb7eb27f"
        ),
        "published_trading_days": 239,
        "source_status": "official_exchange_announcement_document",
    },
    2027: {
        "announcement": "Peng-00169/BEI.POP/09-2026",
        "announced_on": "2026-09-16",
        "correction": "Peng-00171/BEI.POP/09-2026",
        "correction_announced_on": "2026-09-17",
        "url": "https://www.idxchannel.com/market-news/dear-investor-ini-kalender-libur-bursa-efek-indonesia-2027",
        "cross_check_url": "https://market.bisnis.com/read/20260917/7/2004918/kalender-libur-bursa-efek-indonesia-bei-terbaru-2027-cek-jadwal-perdagangan-saham",
        "published_trading_days": 241,
        "source_status": "official_announcement_cross_checked_secondary_transcriptions",
    },
}

# Exchange closure dates from IDX Announcement Peng-00171/BEI.POP/09-2025.
EXCHANGE_HOLIDAYS_2026 = {
    "2026-01-01": "Tahun Baru 2026 Masehi",
    "2026-01-16": "Isra Mikraj Nabi Muhammad SAW",
    "2026-02-16": "Cuti Bersama Tahun Baru Imlek 2577 Kongzili",
    "2026-02-17": "Tahun Baru Imlek 2577 Kongzili",
    "2026-03-18": "Cuti Bersama Hari Suci Nyepi Tahun Baru Saka 1948",
    "2026-03-19": "Hari Suci Nyepi Tahun Baru Saka 1948",
    "2026-03-20": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-03-23": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-03-24": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-04-03": "Wafat Yesus Kristus",
    "2026-05-01": "Hari Buruh Internasional",
    "2026-05-14": "Kenaikan Yesus Kristus",
    "2026-05-15": "Cuti Bersama Kenaikan Yesus Kristus",
    "2026-05-27": "Idul Adha 1447 Hijriah",
    "2026-05-28": "Cuti Bersama Idul Adha 1447 Hijriah",
    "2026-06-01": "Hari Lahir Pancasila",
    "2026-06-16": "1 Muharam Tahun Baru Islam 1448 Hijriah",
    "2026-08-17": "Proklamasi Kemerdekaan",
    "2026-08-25": "Maulid Nabi Muhammad SAW",
    "2026-12-24": "Cuti Bersama Kelahiran Yesus Kristus",
    "2026-12-25": "Kelahiran Yesus Kristus",
    "2026-12-31": "Libur Bursa akhir tahun",
}

# IDX Announcement Peng-00169/BEI.POP/09-2026; correction reported 17 Sep 2026.
EXCHANGE_HOLIDAYS_2027 = {
    "2027-01-01": "Tahun Baru 2027 Masehi",
    "2027-01-05": "Isra Mikraj Nabi Muhammad SAW 1448 Hijriah",
    "2027-02-05": "Cuti Bersama Tahun Baru Imlek 2578 Kongzili",
    "2027-03-08": "Hari Suci Nyepi Tahun Baru Saka 1949",
    "2027-03-09": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-10": "Idul Fitri 1448 Hijriah",
    "2027-03-11": "Idul Fitri 1448 Hijriah",
    "2027-03-12": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-15": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-25": "Cuti Bersama Wafat Yesus Kristus",
    "2027-03-26": "Wafat Yesus Kristus",
    "2027-05-06": "Kenaikan Yesus Kristus",
    "2027-05-17": "Idul Adha 1448 Hijriah",
    "2027-05-18": "Cuti Bersama Idul Adha 1448 Hijriah",
    "2027-05-19": "Cuti Bersama Hari Raya Waisak 2571 BE",
    "2027-05-20": "Hari Raya Waisak 2571 BE",
    "2027-06-01": "Hari Lahir Pancasila",
    "2027-08-17": "Proklamasi Kemerdekaan",
    "2027-12-24": "Cuti Bersama Kelahiran Yesus Kristus",
    "2027-12-31": "Libur Bursa akhir tahun",
}

EXCHANGE_HOLIDAYS_BY_YEAR = {
    2026: EXCHANGE_HOLIDAYS_2026,
    2027: EXCHANGE_HOLIDAYS_2027,
}
SUPPORTED_YEARS = frozenset(CALENDAR_SOURCES)


def _coerce_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("expected_date must use YYYY-MM-DD") from exc
    raise TypeError("expected_date must be a date, datetime, or YYYY-MM-DD string")


def get_idx_exchange_day_status(value: date | datetime | str) -> dict[str, Any]:
    """Return the calendar status without guessing outside verified coverage."""
    day = _coerce_date(value)
    iso = day.isoformat()
    source = CALENDAR_SOURCES.get(day.year)

    if source is None:
        return {
            "date": iso,
            "status": "UNSUPPORTED_CALENDAR",
            "is_trading_day": None,
            "reason": f"No reviewed official IDX calendar is loaded for {day.year}.",
            "calendar_source": None,
        }

    if day.weekday() >= 5:
        return {
            "date": iso,
            "status": "WEEKEND",
            "is_trading_day": False,
            "reason": "Saturday/Sunday; no regular IDX trading.",
            "calendar_source": source["announcement"],
        }

    holiday = EXCHANGE_HOLIDAYS_BY_YEAR[day.year].get(iso)
    if holiday:
        return {
            "date": iso,
            "status": "EXCHANGE_HOLIDAY",
            "is_trading_day": False,
            "reason": holiday,
            "calendar_source": source["announcement"],
        }

    return {
        "date": iso,
        "status": "TRADING_DAY",
        "is_trading_day": True,
        "reason": "Weekday not listed as an exchange holiday in the reviewed calendar.",
        "calendar_source": source["announcement"],
    }


def require_idx_trading_day(value: date | datetime | str) -> date:
    """Validate a caller-supplied expected date; fail closed on unknown dates."""
    result = get_idx_exchange_day_status(value)
    if result["is_trading_day"] is not True:
        raise ValueError(
            f"{result['date']} is not an approved IDX trading date: "
            f"{result['status']} ({result['reason']})"
        )
    return date.fromisoformat(result["date"])


def list_idx_trading_days(year: int) -> list[date]:
    """List weekdays excluding reviewed closures for a supported calendar year."""
    if year not in SUPPORTED_YEARS:
        raise ValueError(f"No reviewed official IDX calendar is loaded for {year}.")

    current = date(year, 1, 1)
    end = date(year, 12, 31)
    days: list[date] = []
    while current <= end:
        if get_idx_exchange_day_status(current)["is_trading_day"] is True:
            days.append(current)
        current += timedelta(days=1)

    expected = CALENDAR_SOURCES[year]["published_trading_days"]
    if len(days) != expected:
        raise RuntimeError(
            f"Calendar integrity check failed: computed {len(days)} trading days; "
            f"IDX announcement states {expected}."
        )
    return days
