"""Rank ADMD and swing signals into an explainable combined watchlist.

This module is pure: it does not fetch market data, access a database, or write files.
Scores are heuristic priority scores, not probabilities or return forecasts.
"""
from __future__ import annotations

from typing import Optional

import pandas as pd


BULLISH_ADMD = {"Akumulasi", "Mark Up"}
BEARISH_ADMD = {"Distribusi", "Mark Down"}
BULLISH_SWING = {
    "Swing_Confirmed_Bullish",
    "Swing_Early_Bullish",
    "MA_Golden_Cross",
    "MACD_Bullish_Cross",
}
BEARISH_SWING = {
    "Swing_Exit_Warning",
    "MA_Death_Cross",
    "MACD_Bearish_Cross",
}

OUTPUT_COLUMNS = [
    "ticker", "rank", "category", "score", "admd_signal", "admd_strength",
    "swing_signal", "swing_strength", "close", "stop_price", "target_price",
    "trend_status", "risk_flags", "reason",
]


def _valid_frame(frame: Optional[pd.DataFrame]) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame()
    if "ticker" not in frame.columns or "signal" not in frame.columns:
        raise ValueError("Signal frame must contain ticker and signal columns")
    return frame.copy()


def _best_signal(frame: pd.DataFrame, ticker: str, bullish: set[str], bearish: set[str]):
    if frame.empty:
        return None, None, None, None, None, None
    rows = frame[frame["ticker"].astype(str).str.upper() == ticker].copy()
    if rows.empty:
        return None, None, None, None, None, None
    if "strength" not in rows.columns:
        rows["strength"] = 0.0
    rows["strength"] = pd.to_numeric(rows["strength"], errors="coerce").fillna(0.0)

    bull_rows = rows[rows["signal"].isin(bullish)].copy()
    bear_rows = rows[rows["signal"].isin(bearish)].copy()
    # Prefer the more actionable phase/setup when a detector emits both
    # an underlying phase and its later confirmation.
    bull_priority = {
        "Mark Up": 0, "Swing_Confirmed_Bullish": 0,
        "Swing_Early_Bullish": 1, "Akumulasi": 2,
        "MA_Golden_Cross": 3, "MACD_Bullish_Cross": 4,
    }
    def choose(candidates):
        if candidates.empty:
            return None, None, None
        candidates["_priority"] = candidates["signal"].map(bull_priority).fillna(99)
        row = candidates.sort_values(["_priority", "strength", "signal"], ascending=[True, False, True]).iloc[0]
        return str(row["signal"]), float(row["strength"]), row

    bull_signal, bull_strength, bull_row = choose(bull_rows)
    bear_signal, bear_strength, bear_row = choose(bear_rows)
    return bull_signal, bull_strength, bull_row, bear_signal, bear_strength, bear_row

def rank_combined(
    admd: Optional[pd.DataFrame],
    swing: Optional[pd.DataFrame],
    trend: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Return a deterministic combined ranking for the union of signal tickers.

    Points: ADMD strength up to 35, swing strength up to 35, and optional
    MA50 trend confirmation up to 30. Missing trend data is not treated as
    bearish and receives no points. Any explicit bearish signal marks the
    ticker as caution and prevents it from being labelled a bullish candidate.
    """
    admd = _valid_frame(admd)
    swing = _valid_frame(swing)
    trend = pd.DataFrame() if trend is None else trend.copy()
    if not trend.empty and "ticker" not in trend.columns:
        raise ValueError("Trend frame must contain ticker")

    tickers = sorted(
        set(admd.get("ticker", pd.Series(dtype=str)).astype(str).str.upper())
        | set(swing.get("ticker", pd.Series(dtype=str)).astype(str).str.upper())
    )
    if not tickers:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    trend_map = {}
    if not trend.empty:
        for _, row in trend.iterrows():
            code = str(row["ticker"]).upper()
            close = pd.to_numeric(pd.Series([row.get("close")]), errors="coerce").iloc[0]
            ma50 = pd.to_numeric(pd.Series([row.get("ma50")]), errors="coerce").iloc[0]
            trend_map[code] = (close, ma50)

    results = []
    for ticker in tickers:
        a_signal, a_strength, a_row, a_bear_signal, a_bear_strength, a_bear_row = _best_signal(admd, ticker, BULLISH_ADMD, BEARISH_ADMD)
        s_signal, s_strength, s_row, s_bear_signal, s_bear_strength, s_bear_row = _best_signal(swing, ticker, BULLISH_SWING, BEARISH_SWING)

        a_bull = a_signal in BULLISH_ADMD
        a_bear = a_bear_signal in BEARISH_ADMD
        s_bull = s_signal in BULLISH_SWING
        s_bear = s_bear_signal in BEARISH_SWING

        points_admd = (max(0.0, min(10.0, a_strength or 0.0)) / 10.0) * 35 if a_bull else 0.0
        points_swing = (max(0.0, min(10.0, s_strength or 0.0)) / 10.0) * 35 if s_bull else 0.0
        trend_status = "unknown"
        points_trend = 0.0
        if ticker in trend_map:
            close_t, ma50 = trend_map[ticker]
            if pd.notna(close_t) and pd.notna(ma50) and ma50 > 0:
                trend_status = "above_ma50" if close_t > ma50 else "below_ma50"
                points_trend = 30.0 if close_t > ma50 and (a_bull or s_bull) else 0.0

        score = round(points_admd + points_swing + points_trend, 1)
        risk_flags = []
        if a_bear:
            risk_flags.append("ADMD_BEARISH")
        if s_bear:
            risk_flags.append("SWING_BEARISH")
        if trend_status == "below_ma50":
            risk_flags.append("BELOW_MA50")

        if risk_flags and (a_bull or s_bull):
            category = "waspada"
        elif a_bull and s_bull and a_signal == "Mark Up" and s_signal == "Swing_Confirmed_Bullish":
            category = "konfirmasi_kuat"
        elif a_bull and s_bull:
            category = "konfirmasi_awal"
        elif a_bull or s_bull:
            category = "pantau"
        else:
            category = "waspada"

        # The trend input carries the canonical, unrounded latest close
        # from the shared OHLCV batch. Prefer it so ADMD detector display
        # rounding (e.g. Distribution/Mark Down) cannot alter the ranking row.
        close = None
        if ticker in trend_map and pd.notna(trend_map[ticker][0]):
            close = float(trend_map[ticker][0])
        else:
            # Fallback for callers that rank precomputed signals without trend data.
            for row in (s_row, a_row, s_bear_row, a_bear_row):
                if row is not None and pd.notna(row.get("close")):
                    close = float(row["close"])
                    break
        stop = float(s_row["stop_price"]) if s_row is not None and pd.notna(s_row.get("stop_price")) else None
        target = float(s_row["target_price"]) if s_row is not None and pd.notna(s_row.get("target_price")) else None

        reasons = []
        if a_signal:
            reasons.append(f"ADMD {a_signal} ({a_strength:.1f}/10)")
        if s_signal:
            reasons.append(f"Swing {s_signal} ({s_strength:.1f}/10)")
        if a_bear_signal:
            reasons.append(f"peringatan ADMD {a_bear_signal}")
        if s_bear_signal:
            reasons.append(f"peringatan Swing {s_bear_signal}")
        if trend_status != "unknown":
            reasons.append("close " + ("di atas" if trend_status == "above_ma50" else "di bawah") + " MA50")
        if not reasons:
            reasons.append("Tidak ada sinyal bullish terkonfirmasi")

        results.append({
            "ticker": ticker, "category": category, "score": score,
            "admd_signal": a_signal, "admd_strength": a_strength,
            "swing_signal": s_signal, "swing_strength": s_strength,
            "close": close, "stop_price": stop, "target_price": target,
            "trend_status": trend_status, "risk_flags": risk_flags,
            "reason": "; ".join(reasons),
        })

    priority = {"konfirmasi_kuat": 0, "konfirmasi_awal": 1, "pantau": 2, "waspada": 3}
    results.sort(key=lambda row: (priority[row["category"]], -row["score"], row["ticker"]))
    for rank, row in enumerate(results, start=1):
        row["rank"] = rank
    return pd.DataFrame(results, columns=OUTPUT_COLUMNS)



def run_combined(tickers=None, as_of_date=None, ohlcv=None, trend=None) -> pd.DataFrame:
    """Run the repository ADMD and Swing detectors over the same OHLCV batch.

    Supply canonical OHLCV frames to avoid any implicit Yahoo Finance fetch.
    The caller controls the source and screening date; no database writes occur.
    """
    if ohlcv is None:
        raise ValueError("run_combined requires caller-supplied OHLCV; implicit data fetching is disabled")
    from src.data.ohlcv_repository import get_eligible_bars, normalize_bars
    from src.signals.screener import run_all as run_admd
    from src.swing.swing_screener import run_swing

    raw = normalize_bars(ohlcv)
    screening_date = as_of_date
    if screening_date is None:
        dates = [frame.index[-1].date() for frame in raw.values() if not frame.empty]
        if not dates:
            return pd.DataFrame(columns=OUTPUT_COLUMNS)
        screening_date = max(dates)
    eligible = get_eligible_bars(raw, screening_date)
    if not eligible:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    admd_results = run_admd(
        tickers=tickers, use_cache=False, save_output=False,
        as_of_date=screening_date, ohlcv=eligible,
    )
    swing_results = run_swing(tickers=tickers, as_of_date=screening_date, ohlcv=eligible)
    if trend is None:
        trend_rows = []
        for ticker, frame in eligible.items():
            closes = pd.to_numeric(frame["Close"], errors="coerce")
            ma50 = closes.rolling(50, min_periods=50).mean().iloc[-1]
            trend_rows.append({
                "ticker": ticker,
                "close": float(closes.iloc[-1]),
                "ma50": float(ma50) if pd.notna(ma50) else None,
            })
        trend = pd.DataFrame(trend_rows, columns=["ticker", "close", "ma50"])
    return rank_combined(admd_results, swing_results, trend=trend)
