"""Pure, read-only OHLCV coverage metrics for offline audits.

Rows are observations already supplied by a caller. This module performs no
network access, database access, or persistence. Zero-volume bars remain in
history but do not count as active indicator sessions (Policy A).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any, Iterable


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    raise ValueError(f"unsupported trade_date: {value!r}")


def summarize_ohlcv_coverage(
    rows: Iterable[dict[str, Any]],
    *,
    screening_date: date | str | None = None,
    full_history_min_active_sessions: int = 400,
) -> dict[str, Any]:
    """Summarize stored coverage without conflating bars, sessions, or eligibility."""
    if full_history_min_active_sessions < 1:
        raise ValueError("full_history_min_active_sessions must be >= 1")

    by_stock: dict[str, dict[date, int | None]] = defaultdict(dict)
    all_dates: set[date] = set()
    zero_volume_rows = positive_volume_rows = null_volume_rows = negative_volume_rows = 0

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {index} must be an object")
        code = str(row.get("stock_code") or "").strip().upper()
        if not code:
            raise ValueError(f"row {index} missing stock_code")
        trade_day = _as_date(row.get("trade_date"))
        if trade_day in by_stock[code]:
            raise ValueError(f"duplicate OHLCV key: {code}/{trade_day.isoformat()}")
        raw_volume = row.get("volume")
        volume = None if raw_volume is None else int(raw_volume)
        by_stock[code][trade_day] = volume
        all_dates.add(trade_day)
        if volume is None:
            null_volume_rows += 1
        elif volume < 0:
            negative_volume_rows += 1
        elif volume == 0:
            zero_volume_rows += 1
        else:
            positive_volume_rows += 1

    latest_date = max(all_dates) if all_dates else None
    screen_day = _as_date(screening_date) if screening_date is not None else latest_date
    active_counts = {
        code: sum(volume is not None and volume > 0 for volume in bars.values())
        for code, bars in by_stock.items()
    }
    stored_counts = {code: len(bars) for code, bars in by_stock.items()}
    eligible = sorted(
        code for code, bars in by_stock.items()
        if screen_day is not None and bars.get(screen_day) is not None and bars[screen_day] > 0
    )
    threshold_eligible = sorted(
        code for code, count in active_counts.items()
        if count >= full_history_min_active_sessions
    )

    def distribution(counts: dict[str, int]) -> dict[str, int]:
        return {
            "min": min(counts.values()) if counts else 0,
            "average": round(sum(counts.values()) / len(counts), 2) if counts else 0,
            "max": max(counts.values()) if counts else 0,
        }

    return {
        "stock_count": len(by_stock),
        "candle_rows": sum(stored_counts.values()),
        "distinct_trading_dates": len(all_dates),
        "first_trade_date": min(all_dates).isoformat() if all_dates else None,
        "latest_trade_date": latest_date.isoformat() if latest_date else None,
        "screening_date": screen_day.isoformat() if screen_day else None,
        "zero_volume_rows": zero_volume_rows,
        "positive_volume_rows": positive_volume_rows,
        "null_volume_rows": null_volume_rows,
        "negative_volume_rows": negative_volume_rows,
        "stored_candles_per_stock": distribution(stored_counts),
        "active_sessions_per_stock": distribution(active_counts),
        "stocks_meeting_full_history_threshold": len(threshold_eligible),
        "full_history_min_active_sessions": full_history_min_active_sessions,
        "stocks_with_exact_date_positive_volume": len(eligible),
        "screen_eligible_stock_codes": eligible,
        "policy": (
            "Zero-volume rows are retained in stored history but excluded from "
            "active indicator sessions. Screening requires an exact screening-date "
            "candle with positive volume. Full-history threshold is measured using "
            "positive-volume sessions, not calendar days or stored zero-volume bars."
        ),
    }
