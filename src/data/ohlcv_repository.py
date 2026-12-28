"""Shared OHLCV normalization and Policy A eligibility rules.

This module is deliberately side-effect free: it does not fetch data or write to
Postgres. Raw bars (including zero-volume bars) are preserved; indicator sessions
and screening eligibility are derived views.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional

import pandas as pd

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
    # Reject structurally impossible candles before indicator calculations.
    # Keep the raw row in normalize_bars for auditability; only the indicator
    # session view excludes it.
    candle_shape_valid = (
        (frame["High"] >= frame["Low"])
        & (frame["High"] >= frame[["Open", "Close"]].max(axis=1))
        & (frame["Low"] <= frame[["Open", "Close"]].min(axis=1))
    )
    volume_valid = frame["Volume"].notna() & (frame["Volume"] >= 0)
    return prices_valid & candle_shape_valid & volume_valid


def build_indicator_sessions(data: Mapping[str, pd.DataFrame], as_of_date=None) -> Dict[str, pd.DataFrame]:
    """Build indicator-only frames; zero-volume and invalid-price sessions are excluded."""
    frames = truncate_bars(data, as_of_date)
    result = {}
    for ticker, frame in frames.items():
        active = _valid_price_rows(frame) & (frame["Volume"] > 0)
        selected = frame.loc[active].copy()
        if selected.empty:
            continue

        # Derive all shared ADMD features here, regardless of provider schema.
        # Neon raw rows do not carry Yahoo's feature-engineered columns; deriving
        # them at this repository boundary ensures every source has the same
        # input contract. Calculate only after Policy A filtering so zero-volume
        # records cannot contaminate return/volume rolling windows.
        selected["return_1d"] = selected["Close"].pct_change()
        selected["change_3d"] = selected["Close"].pct_change(3)
        selected["change_5d"] = selected["Close"].pct_change(5)
        selected["vol_avg20"] = selected["Volume"].rolling(20, min_periods=5).mean()
        selected["vol_ratio"] = selected["Volume"] / selected["vol_avg20"]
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


def fetch_ohlcv_batch(
    tickers,
    *,
    source: str,
    period: str | None = None,
    interval: str | None = None,
    use_cache: bool = True,
    start_date=None,
    end_date=None,
    connection_factory=None,
):
    """Fetch canonical raw bars from one explicitly selected source.

    neon_staging reads the persisted STAGING daily_ohlcv table using the
    dedicated read-only role. yahoo_finance is retained only for explicit
    provider-ingestion/research paths. No silent source fallback is permitted.
    """
    from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance

    codes = sorted({str(t).strip().upper() for t in (tickers or []) if str(t).strip()})
    if source == "neon_staging":
        from src.data.neon_ohlcv_reader import fetch_neon_staging_ohlcv

        return fetch_neon_staging_ohlcv(
            codes,
            start_date=start_date,
            end_date=end_date,
            connection_factory=connection_factory,
        )

    if source == "yahoo_finance":
        from src.data_fetcher.yfinance_fetcher import fetch_ohlcv

        if not codes:
            return CanonicalOhlcvBatch(
                bars={},
                provenance=SourceProvenance.yahoo_daily(),
            )
        kwargs = {"use_cache": use_cache}
        if period is not None:
            kwargs["period"] = period
        if interval is not None:
            kwargs["interval"] = interval
        raw = fetch_ohlcv(codes, **kwargs)
        return CanonicalOhlcvBatch(
            bars=normalize_bars(raw),
            provenance=SourceProvenance.yahoo_daily(),
        )

    raise ValueError(
        "Unsupported OHLCV source. Choose explicitly: neon_staging or yahoo_finance."
    )

