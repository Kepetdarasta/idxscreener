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
) -> str:
    """Classify recent OHLCV activity without asserting an official suspension.

    observations must be ordered oldest-to-newest and contain tuples of
    (open, high, low, close, volume). Repeated identical OHLC with zero volume
    for at least min_stale_sessions trailing sessions is flagged as
    POSSIBLE_SUSPENSION. A single/latest zero-volume observation is only
    ZERO_VOLUME. This is a screening-quality flag, not an exchange status.
    """
    if min_stale_sessions < 2:
        raise ValueError("min_stale_sessions must be at least 2")
    if not observations:
        return "NO_OBSERVATIONS"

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
    for observation in reversed(observations):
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

    if len(trailing) >= min_stale_sessions and all(
        values == trailing[0] for values in trailing[:min_stale_sessions]
    ):
        return "POSSIBLE_SUSPENSION"
    return "ZERO_VOLUME"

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
