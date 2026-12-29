"""Yahoo Finance OHLCV downloader.

The legacy ADMD API remains compatible. Historical downloads use a separate,
provider-quote path with explicit `auto_adjust=False` and never read/write the ADMD processed cache.
"""
from __future__ import annotations

import logging
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg

logger = logging.getLogger(__name__)
OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def _normalize_tickers(tickers: List[str]) -> List[str]:
    return list(dict.fromkeys(str(t).strip().upper() for t in (tickers or []) if str(t).strip()))


def _period_start(period: str, today=None):
    """Best-effort calendar start for yfinance periods; None means unknown."""
    now = pd.Timestamp(today or pd.Timestamp.now()).normalize()
    value = str(period or "").strip().lower()
    if value == "ytd":
        return pd.Timestamp(year=now.year, month=1, day=1)
    match = re.fullmatch(r"(\d+)(d|mo|y)", value)
    if not match:
        return None
    amount, unit = int(match.group(1)), match.group(2)
    if unit == "d":
        return now - pd.Timedelta(days=amount)
    if unit == "mo":
        return now - pd.DateOffset(months=amount)
    return now - pd.DateOffset(years=amount)


def _cache_is_usable(frame: pd.DataFrame, period: str, today=None) -> bool:
    """Reject cache files that cannot cover the requested period or are stale."""
    if frame is None or frame.empty or not isinstance(frame.index, pd.DatetimeIndex):
        return False
    # Reject legacy adjusted-price cache files; only reuse caches tagged with the
    # current explicit auto_adjust=False source contract.
    if "source_version" not in frame.columns:
        return False
    if not frame["source_version"].eq("yahoo_auto_adjust_false").all():
        return False
    start = _period_start(period, today=today)
    if start is None:
        return False
    dates = pd.to_datetime(frame.index).normalize()
    # Allow five calendar days for holidays and provider boundary differences.
    if dates.min().tz is not None:
        start = start.tz_localize(dates.min().tz)
    if dates.min() > start + pd.Timedelta(days=5):
        return False
    latest = pd.Timestamp(today or pd.Timestamp.now()).normalize()
    last = dates.max()
    if latest.tzinfo is not None and last.tzinfo is None:
        latest = latest.tz_localize(None)
    elif latest.tzinfo is None and last.tzinfo is not None:
        latest = latest.tz_localize(last.tz)
    return last >= latest - pd.Timedelta(days=7)


def fetch_ohlcv(
    tickers: List[str],
    period: str = cfg.YFINANCE_PERIOD,
    interval: str = cfg.YFINANCE_INTERVAL,
    use_cache: bool = True,
) -> Dict[str, pd.DataFrame]:
    """Legacy ADMD fetcher; returns OHLCV plus derived ADMD feature columns."""
    codes = _normalize_tickers(tickers)
    if not codes:
        return {}

    cached = _load_cache() if use_cache else {}
    usable = {t: cached[t] for t in codes if t in cached and _cache_is_usable(cached[t], period)}
    stale_or_missing = [t for t in codes if t not in usable]

    if stale_or_missing:
        fresh = _download_batch(stale_or_missing, period, interval)
        if use_cache and fresh:
            _save_cache(fresh)
        # Do not silently fall back to stale cached data when a refresh fails.
        usable.update(fresh)

    return {t: usable[t] for t in codes if t in usable}


def fetch_single(
    ticker: str,
    period: str = cfg.YFINANCE_PERIOD,
    interval: str = cfg.YFINANCE_INTERVAL,
) -> Optional[pd.DataFrame]:
    result = _download_batch([str(ticker).strip().upper()], period, interval)
    return result.get(str(ticker).strip().upper())


def refresh_cache(tickers: List[str] = None) -> Dict[str, pd.DataFrame]:
    tickers = _normalize_tickers(tickers or cfg.DEFAULT_UNIVERSE)
    logger.info("Refresh cache: %s ticker...", len(tickers))
    data = _download_batch(tickers, cfg.YFINANCE_PERIOD, cfg.YFINANCE_INTERVAL)
    if data:
        _save_cache(data)
    logger.info("Cache diperbarui — %s ticker berhasil.", len(data))
    return data


def get_latest_price(tickers: List[str]) -> pd.DataFrame:
    data = fetch_ohlcv(tickers, use_cache=True)
    rows = []
    for ticker, frame in data.items():
        if frame.empty:
            continue
        last = frame.iloc[-1]
        rows.append({
            "ticker": ticker,
            "close": round(last["Close"], 0),
            "volume": int(last["Volume"]),
            "return_1d": round(last.get("return_1d", 0) * 100, 2),
            "vol_ratio": round(last.get("vol_ratio", 1), 2),
            "date": frame.index[-1].date(),
        })
    return pd.DataFrame(rows).set_index("ticker") if rows else pd.DataFrame(
        columns=["close", "volume", "return_1d", "vol_ratio", "date"]
    ).rename_axis("ticker")


def download_history(
    tickers: List[str],
    start_date,
    end_date,
    interval: str = "1d",
) -> Dict[str, pd.DataFrame]:
    """Download provider OHLCV for [start_date, end_date) with auto_adjust=False.

    This avoids yfinance applying its automatic OHLC adjustment, but does not
    prove that Yahoo has not already applied split/rights normalization. The
    canonical price-adjustment status therefore remains unknown pending audit.

    Zero-volume and structurally invalid rows are retained for later audit.
    Yahoo's end_date is exclusive. This function performs no database writes.
    """
    codes = _normalize_tickers(tickers)
    if not codes:
        return {}
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    if start.tzinfo is not None or end.tzinfo is not None:
        raise ValueError("start_date and end_date must be timezone-naive dates")
    if start >= end:
        raise ValueError("start_date must be earlier than end_date")
    return _download_history_batch(codes, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), interval)


def _download_history_batch(
    tickers: List[str], start_date: str, end_date: str, interval: str
) -> Dict[str, pd.DataFrame]:
    result: Dict[str, pd.DataFrame] = {}
    size = max(1, int(cfg.YFINANCE_BATCH_SIZE))
    batches = [tickers[i:i + size] for i in range(0, len(tickers), size)]

    for batch_no, batch in enumerate(batches, start=1):
        symbols = [ticker + cfg.YFINANCE_SUFFIX for ticker in batch]
        logger.info("Historical batch %s/%s: %s", batch_no, len(batches), batch)
        try:
            raw = yf.download(
                symbols[0] if len(symbols) == 1 else symbols,
                start=start_date,
                end=end_date,
                interval=interval,
                auto_adjust=False,
                group_by="ticker",
                progress=False,
                threads=False,
            )
            if raw is None or raw.empty:
                logger.warning("Historical batch %s returned no rows", batch_no)
                continue
            for ticker, symbol in zip(batch, symbols):
                try:
                    frame = _extract_ticker_frame(raw, symbol, multiple=len(symbols) > 1)
                    if frame is None:
                        logger.warning("%s missing from Yahoo response", ticker)
                        continue
                    normalized = _normalize_raw_frame(frame)
                    if normalized is not None and not normalized.empty:
                        result[ticker] = normalized
                    else:
                        logger.warning("%s returned no usable raw OHLCV rows", ticker)
                except Exception:
                    logger.exception("Failed parsing historical response for %s", ticker)
        except Exception:
            logger.exception("Historical Yahoo batch %s failed: %s", batch_no, batch)
        if batch_no < len(batches):
            time.sleep(1)

    logger.info("Historical download complete: %s/%s tickers", len(result), len(tickers))
    return result


def _extract_ticker_frame(raw: pd.DataFrame, symbol: str, multiple: bool) -> Optional[pd.DataFrame]:
    """Handle flat and both common yfinance MultiIndex column orientations."""
    if raw is None or raw.empty:
        return None
    if not isinstance(raw.columns, pd.MultiIndex):
        return raw.copy() if not multiple else None
    first = raw.columns.get_level_values(0)
    second = raw.columns.get_level_values(1)
    if symbol in first:
        return raw[symbol].copy()
    if symbol in second:
        return raw.xs(symbol, axis=1, level=1).copy()
    # Some yfinance versions return (Price, Ticker) even for one symbol.
    if not multiple and set(OHLCV_COLUMNS).issubset(set(first)):
        return raw.droplevel(1, axis=1).copy()
    return None


def _normalize_raw_frame(frame: pd.DataFrame) -> Optional[pd.DataFrame]:
    """Select and type OHLCV only; do not drop zero-volume or invalid rows."""
    if frame is None or frame.empty:
        return None
    if isinstance(frame.columns, pd.MultiIndex):
        return None
    missing = [column for column in OHLCV_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError("Yahoo response missing OHLCV columns: " + ", ".join(missing))
    out = frame[OHLCV_COLUMNS].copy()
    out.index = pd.to_datetime(out.index)
    out.index.name = "Date"
    for column in OHLCV_COLUMNS:
        out[column] = pd.to_numeric(out[column], errors="coerce")
    # Remove only fully empty provider rows. Keep zero volume and partial/invalid
    # OHLC rows so the downstream quality report can account for them.
    out = out.dropna(how="all", subset=OHLCV_COLUMNS).sort_index()
    return out


def _download_batch(tickers: List[str], period: str, interval: str) -> Dict[str, pd.DataFrame]:
    """Legacy feature-engineered batch downloader."""
    result: Dict[str, pd.DataFrame] = {}
    codes = _normalize_tickers(tickers)
    size = max(1, int(cfg.YFINANCE_BATCH_SIZE))
    batches = [codes[i:i + size] for i in range(0, len(codes), size)]

    for batch_no, batch in enumerate(batches, start=1):
        symbols = [ticker + cfg.YFINANCE_SUFFIX for ticker in batch]
        logger.info("Batch %s/%s: %s", batch_no, len(batches), batch)
        try:
            raw = yf.download(
                symbols[0] if len(symbols) == 1 else symbols,
                period=period,
                interval=interval,
                auto_adjust=False,
                group_by="ticker",
                progress=False,
                threads=False,
            )
            if raw is None or raw.empty:
                continue
            for ticker, symbol in zip(batch, symbols):
                try:
                    frame = _extract_ticker_frame(raw, symbol, multiple=len(symbols) > 1)
                    if frame is None:
                        logger.warning("%s missing from Yahoo response", ticker)
                        continue
                    processed = _process_df(frame)
                    if processed is not None:
                        result[ticker] = processed
                except (KeyError, TypeError, ValueError):
                    logger.warning("%s missing or invalid in Yahoo response", ticker, exc_info=True)
                except Exception:
                    logger.exception("%s failed to parse Yahoo response", ticker)
        except Exception:
            logger.exception("Yahoo batch %s failed: %s", batch_no, batch)
        if batch_no < len(batches):
            time.sleep(1)
    logger.info("Download selesai: %s/%s ticker berhasil.", len(result), len(codes))
    return result


def _process_df(df: pd.DataFrame) -> Optional[pd.DataFrame]:
    """Legacy ADMD feature engineering; historical raw path does not call this."""
    try:
        out = _normalize_raw_frame(df)
        if out is None:
            return None
        out = out.dropna(subset=["Close", "Volume"])
        if len(out) < 5:
            return None
        out["return_1d"] = out["Close"].pct_change()
        out["change_3d"] = out["Close"].pct_change(3)
        out["change_5d"] = out["Close"].pct_change(5)
        out["vol_avg20"] = out["Volume"].rolling(20, min_periods=5).mean()
        out["vol_ratio"] = out["Volume"] / out["vol_avg20"]
        out["high_5d"] = out["High"].shift(1).rolling(5, min_periods=3).max()
        out["source_version"] = "yahoo_auto_adjust_false"
        return out
    except Exception:
        logger.warning("_process_df error", exc_info=True)
        return None


def _save_cache(data: Dict[str, pd.DataFrame]) -> None:
    cfg.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    saved = 0
    for ticker, frame in data.items():
        try:
            frame.to_parquet(cfg.DATA_PROCESSED_DIR / (ticker + ".parquet"))
            saved += 1
        except Exception:
            logger.warning("Gagal simpan cache %s", ticker, exc_info=True)
    logger.info("Cache disimpan: %s/%s file → %s", saved, len(data), cfg.DATA_PROCESSED_DIR)


def _load_cache() -> Dict[str, pd.DataFrame]:
    if not cfg.DATA_PROCESSED_DIR.exists():
        return {}
    data = {}
    for path in cfg.DATA_PROCESSED_DIR.glob("*.parquet"):
        try:
            data[path.stem.upper()] = pd.read_parquet(path)
        except Exception:
            logger.warning("Gagal baca cache %s", path.stem, exc_info=True)
    return data


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format=cfg.LOG_FORMAT)
    sample = ["BBCA", "BBRI", "TLKM", "ASII", "BMRI"]
    data = fetch_ohlcv(sample, period="30d", use_cache=False)
    for ticker, frame in data.items():
        last = frame.iloc[-1]
        print(f"{ticker}: {len(frame)} rows, close={last['Close']:,.0f}")
