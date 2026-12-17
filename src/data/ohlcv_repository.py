"""Shared OHLCV normalization and Policy A eligibility rules.

This module is deliberately side-effect free: it does not fetch data or write to
Postgres. Raw bars (including zero-volume bars) are preserved; indicator sessions
and screening eligibility are derived views.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional

import pandas as pd

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance

OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
PRICE_COLUMNS = ["Open", "High", "Low", "Close"]


def _date_key(value) -> pd.Timestamp:
    """Normalize a date without converting its timezone or shifting its day."""
    ts = pd.Timestamp(value)
    return ts.normalize()


def _same_trade_date(index: pd.DatetimeIndex, trade_date) -> pd.Series:
    cutoff = _date_key(trade_date)
    normalized = index.normalize()
    if normalized.tz is not None and cutoff.tz is None:
        cutoff = cutoff.tz_localize(normalized.tz)
    elif normalized.tz is None and cutoff.tz is not None:
        cutoff = cutoff.tz_localize(None)
    return normalized == cutoff


def normalize_bars(data: Mapping[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    """Return sorted, typed OHLCV frames while retaining zero-volume source rows.

    Duplicate dates for a ticker are rejected rather than silently double-counted.
    Rows with invalid prices are retained here for auditability and filtered from
    indicator/eligibility views.
    """
    normalized: Dict[str, pd.DataFrame] = {}
    for ticker, frame in (data or {}).items():
        if frame is None or frame.empty:
            continue
        missing = [column for column in OHLCV_COLUMNS if column not in frame.columns]
        if missing:
            raise ValueError(f"{ticker}: missing OHLCV columns: {missing}")

        out = frame.copy()
        out.index = pd.to_datetime(out.index)
        if not isinstance(out.index, pd.DatetimeIndex):
            raise ValueError(f"{ticker}: index must be datetime-like")
        if out.index.has_duplicates:
            duplicates = out.index[out.index.duplicated()].unique()
            raise ValueError(f"{ticker}: duplicate trade dates: {list(duplicates)}")

        for column in OHLCV_COLUMNS:
            out[column] = pd.to_numeric(out[column], errors="coerce")
        out.index.name = "Date"
        normalized[str(ticker).upper()] = out.sort_index()
    return normalized


def truncate_bars(data: Mapping[str, pd.DataFrame], as_of_date=None) -> Dict[str, pd.DataFrame]:
    """Remove future bars before any indicator calculations."""
    frames = normalize_bars(data)
    if as_of_date is None:
        return frames

    cutoff = _date_key(as_of_date)
    result = {}
    for ticker, frame in frames.items():
        idx = frame.index
        local_cutoff = cutoff
        if idx.tz is not None and local_cutoff.tz is None:
            local_cutoff = local_cutoff.tz_localize(idx.tz)
        elif idx.tz is None and local_cutoff.tz is not None:
            local_cutoff = local_cutoff.tz_localize(None)
        selected = frame.loc[idx.normalize() <= local_cutoff]
        if not selected.empty:
            result[ticker] = selected
    return result


def _valid_price_rows(frame: pd.DataFrame) -> pd.Series:
    prices_valid = frame[PRICE_COLUMNS].notna().all(axis=1) & (frame[PRICE_COLUMNS] > 0).all(axis=1)
    volume_valid = frame["Volume"].notna() & (frame["Volume"] >= 0)
    return prices_valid & volume_valid


def build_indicator_sessions(data: Mapping[str, pd.DataFrame], as_of_date=None) -> Dict[str, pd.DataFrame]:
    """Build indicator-only frames; zero-volume and invalid-price sessions are excluded."""
    frames = truncate_bars(data, as_of_date)
    result = {}
    for ticker, frame in frames.items():
        active = _valid_price_rows(frame) & (frame["Volume"] > 0)
        selected = frame.loc[active].copy()
        if selected.empty:
            continue

        # Recalculate known ADMD derived fields on active sessions only.
        # This prevents zero-volume raw rows from contaminating rolling windows.
        if "return_1d" in selected.columns:
            selected["return_1d"] = selected["Close"].pct_change()
        if "change_3d" in selected.columns:
            selected["change_3d"] = selected["Close"].pct_change(3)
        if "change_5d" in selected.columns:
            selected["change_5d"] = selected["Close"].pct_change(5)
        if "vol_avg20" in selected.columns:
            selected["vol_avg20"] = selected["Volume"].rolling(20, min_periods=5).mean()
        if "vol_ratio" in selected.columns:
            average = selected["Volume"].rolling(20, min_periods=5).mean()
            selected["vol_ratio"] = selected["Volume"] / average
        if "high_5d" in selected.columns:
            selected["high_5d"] = selected["High"].shift(1).rolling(5, min_periods=3).max()

        result[ticker] = selected
    return result


def get_eligible_bars(
    data: Mapping[str, pd.DataFrame],
    screening_date,
) -> Dict[str, pd.DataFrame]:
    """Return indicator histories only for tickers with a valid positive-volume bar
    exactly on screening_date. Missing-date and zero-volume tickers are excluded.
    """
    raw = truncate_bars(data, screening_date)
    indicator_frames = build_indicator_sessions(raw)
    eligible = {}
    for ticker, frame in indicator_frames.items():
        if _same_trade_date(frame.index, screening_date).any():
            eligible[ticker] = frame
    return eligible


def fetch_shared_ohlcv(
    tickers,
    *,
    period=None,
    interval=None,
    use_cache=True,
):
    """Fetch market bars through the canonical source adapter, then normalize once.

    The Yahoo fetcher remains the transport/cache implementation for now. All
    strategy modules call this repository boundary so a future authorized source
    can replace transport without changing ADMD or Swing detectors.
    """
    from src.data_fetcher.yfinance_fetcher import fetch_ohlcv

    kwargs = {"use_cache": use_cache}
    if period is not None:
        kwargs["period"] = period
    if interval is not None:
        kwargs["interval"] = interval
    raw = fetch_ohlcv(list(tickers or []), **kwargs)
    return normalize_bars(raw)


def fetch_canonical_ohlcv(
    tickers,
    *,
    period=None,
    interval=None,
    use_cache=True,
    fetched_at=None,
) -> CanonicalOhlcvBatch:
    """Fetch normalized raw bars with explicit Yahoo provenance metadata.

    This remains an in-memory adapter. It performs no database reads or writes.
    The legacy fetch_shared_ohlcv mapping API remains available for existing
    strategy consumers until they are migrated deliberately.
    """
    bars = fetch_shared_ohlcv(
        tickers,
        period=period,
        interval=interval,
        use_cache=use_cache,
    )
    return CanonicalOhlcvBatch(
        bars=bars,
        provenance=SourceProvenance.yahoo_daily(fetched_at=fetched_at),
    )
