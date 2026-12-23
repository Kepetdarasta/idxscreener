"""Pure, fail-closed OHLCV freshness assessment for an explicit IDX session.

The caller must supply the expected BEI trading date from an authoritative
calendar. This module does not infer trading days from weekdays, access a
database, fetch market data, or write files.
"""
from __future__ import annotations

from collections import Counter
from typing import Mapping

import pandas as pd

from src.data.ohlcv_repository import normalize_bars, _valid_price_rows


FRESH = "FRESH"
NO_HISTORY = "NO_HISTORY"
MISSING_EXPECTED_DATE = "MISSING_EXPECTED_DATE"
ZERO_VOLUME = "ZERO_VOLUME"
INVALID_BAR = "INVALID_BAR"
FUTURE_DATA = "FUTURE_DATA"


def assess_ohlcv_freshness(
    bars: Mapping[str, pd.DataFrame],
    expected_trade_date,
    expected_tickers,
) -> dict:
    """Assess one explicit trading session against an explicit ticker universe.

    Status precedence:
    - NO_HISTORY: no bars available for the requested ticker.
    - FUTURE_DATA: latest available bar is later than the expected session.
    - MISSING_EXPECTED_DATE: latest bar is before expected session or the
      expected session is absent (including an interior gap).
    - INVALID_BAR: expected-date row has invalid OHLC geometry or null/negative
      volume.
    - ZERO_VOLUME: valid expected-date row has volume == 0.
    - FRESH: valid expected-date row has positive volume.

    Duplicate normalized trade dates are rejected because a daily repository
    must not silently count multiple observations for one ticker/session.
    """
    expected = pd.Timestamp(expected_trade_date)
    if pd.isna(expected):
        raise ValueError("expected_trade_date must be a valid date")
    expected = expected.normalize()

    frames = normalize_bars(bars)
    tickers = sorted({str(t).strip().upper() for t in (expected_tickers or []) if str(t).strip()})
    if not tickers:
        raise ValueError("expected_tickers must contain at least one ticker")

    results = {}
    for ticker in tickers:
        frame = frames.get(ticker)
        if frame is None or frame.empty:
            results[ticker] = {"status": NO_HISTORY, "latest_date": None}
            continue

        normalized_dates = frame.index.normalize()
        if normalized_dates.has_duplicates:
            raise ValueError(f"{ticker}: duplicate normalized daily trade dates")

        latest = normalized_dates.max()
        latest_text = latest.date().isoformat()
        if latest > expected:
            results[ticker] = {"status": FUTURE_DATA, "latest_date": latest_text}
            continue

        mask = normalized_dates == expected
        if not mask.any():
            results[ticker] = {
                "status": MISSING_EXPECTED_DATE,
                "latest_date": latest_text,
            }
            continue

        row = frame.loc[mask].iloc[0]
        row_frame = frame.loc[mask]
        valid_geometry = bool(_valid_price_rows(row_frame).iloc[0])
        if not valid_geometry:
            status = INVALID_BAR
        elif float(row["Volume"]) == 0:
            status = ZERO_VOLUME
        else:
            status = FRESH

        results[ticker] = {"status": status, "latest_date": latest_text}

    counts = Counter(item["status"] for item in results.values())
    return {
        "expected_trade_date": expected.date().isoformat(),
        "expected_ticker_count": len(tickers),
        "fresh_ticker_count": counts[FRESH],
        "status_counts": {status: counts.get(status, 0) for status in (
            FRESH, NO_HISTORY, MISSING_EXPECTED_DATE, ZERO_VOLUME, INVALID_BAR, FUTURE_DATA
        )},
        "is_complete": counts[FRESH] == len(tickers),
        "tickers": results,
    }
