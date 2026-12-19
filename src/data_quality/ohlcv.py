"""Shared OHLCV validation and Indonesia-local ETL clock helpers.

Yahoo Finance volume is stored in shares. Traded value calculated from Yahoo
Finance OHLCV is an estimate (close * shares), not official IDX transaction
value. Keep that provenance explicit in the database.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

JAKARTA_TZ = ZoneInfo("Asia/Jakarta")


def jakarta_now() -> datetime:
    """Return timezone-aware current time in Asia/Jakarta."""
    return datetime.now(JAKARTA_TZ)


def utc_now_naive() -> datetime:
    """Return UTC wall-clock time without tzinfo for legacy TIMESTAMP columns.

    Use only while writing to legacy TIMESTAMP WITHOUT TIME ZONE columns whose
    established convention is UTC. New timestamp columns should be TIMESTAMPTZ.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def jakarta_today():
    """Return the current calendar date in Asia/Jakarta."""
    return jakarta_now().date()


def _finite_number(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError, OverflowError):
        return False


def validate_ohlcv(open_price, high_price, low_price, close_price, volume) -> tuple[bool, str | None]:
    """Validate a daily OHLCV observation; volume is expressed in shares."""
    values = (open_price, high_price, low_price, close_price)
    if not all(_finite_number(v) for v in values):
        return False, "non_finite_price"
    o, h, l, c = (float(v) for v in values)
    if min(o, h, l, c) <= 0:
        return False, "non_positive_price"
    if h < max(o, c, l):
        return False, "high_below_ohlc"
    if l > min(o, c, h):
        return False, "low_above_ohlc"
    if not _finite_number(volume) or float(volume) < 0:
        return False, "invalid_volume"
    return True, None



def classify_market_activity(
    observations,
    min_stale_sessions: int = 3,
    observation_dates=None,
    max_calendar_gap_days: int = 3,
) -> str:
    """Classify recent OHLCV activity without asserting an official suspension.

    observations are ordered oldest-to-newest and contain OHLCV tuples.
    If observation_dates are supplied, they must align with observations.
    A repeated flat/zero-volume pattern is flagged only when its trailing
    observations are no more than max_calendar_gap_days apart. This
    conservative calendar-gap guard avoids treating widely separated stored
    rows as consecutive trading sessions. It is not an exchange calendar:
    long public holidays may cause a false negative, never an official status.
    """
    if min_stale_sessions < 2:
        raise ValueError("min_stale_sessions must be at least 2")
    if max_calendar_gap_days < 1:
        raise ValueError("max_calendar_gap_days must be at least 1")
    if not observations:
        return "NO_OBSERVATIONS"
    if observation_dates is not None and len(observation_dates) != len(observations):
        raise ValueError("observation_dates must align with observations")

    latest = observations[-1]
    if len(latest) != 5:
        raise ValueError("each observation must contain OHLCV values")

    try:
        latest_volume = float(latest[4])
    except (TypeError, ValueError, OverflowError):
        return "INVALID_OBSERVATION"

    if not math.isfinite(latest_volume) or latest_volume < 0:
        return "INVALID_OBSERVATION"
    if latest_volume > 0:
        return "NORMAL"

    trailing = []
    trailing_indices = []
    for index in range(len(observations) - 1, -1, -1):
        observation = observations[index]
        if len(observation) != 5:
            break
        try:
            values = tuple(float(value) for value in observation)
        except (TypeError, ValueError, OverflowError):
            break
        if not all(math.isfinite(value) for value in values):
            break
        if values[4] != 0:
            break
        trailing.append(values[:4])
        trailing_indices.append(index)

    if len(trailing) < min_stale_sessions:
        return "ZERO_VOLUME"

    if not all(values == trailing[0] for values in trailing[:min_stale_sessions]):
        return "ZERO_VOLUME"

    if observation_dates is not None:
        recent_dates = [
            observation_dates[index]
            for index in reversed(trailing_indices[:min_stale_sessions])
        ]
        for previous, current in zip(recent_dates, recent_dates[1:]):
            if (current - previous).days > max_calendar_gap_days:
                return "ZERO_VOLUME"

    return "POSSIBLE_SUSPENSION"


def estimate_traded_value(close_price, volume_shares) -> int:
    """Estimate traded value in IDR using close * share volume.

    This is not official traded value and does not account for intraday prices,
    market segmentation, or corrections. Persist source metadata accordingly.
    """
    if not _finite_number(close_price) or not _finite_number(volume_shares):
        raise ValueError("close_price and volume_shares must be finite numbers")
    close_value = float(close_price)
    volume_value = float(volume_shares)
    if close_value <= 0 or volume_value < 0:
        raise ValueError("close_price must be positive and volume_shares non-negative")
    return int(round(close_value * volume_value))
