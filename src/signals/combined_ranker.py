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
    "ticker", "rank", "category", "score", "admd_signal", "admd_strength", "admd_status",
    "swing_signal", "swing_strength", "close", "stop_price", "target_price",
    "trend_status", "risk_flags", "reason", "market_structure", "smc_zone",
    "range_position", "momentum20", "volume_ratio20", "score_breakdown",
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

def _market_context(frame: pd.DataFrame) -> dict:
    """Calculate transparent price/volume proxies for SMC and market structure."""
    d = frame.sort_index().tail(120).copy()
    if len(d) < 60:
        return {
            "market_structure": "insufficient", "smc_zone": "insufficient",
            "range_position": None, "momentum20": None, "momentum60": None,
            "volume_ratio20": None, "ma50_rising": None,
        }
    highs = pd.to_numeric(d["High"], errors="coerce").tolist()
    lows = pd.to_numeric(d["Low"], errors="coerce").tolist()
    pivot_highs, pivot_lows = [], []
    for i in range(2, len(d) - 2):
        if all(highs[i] > x for x in highs[i-2:i]) and all(highs[i] >= x for x in highs[i+1:i+3]):
            pivot_highs.append(highs[i])
        if all(lows[i] < x for x in lows[i-2:i]) and all(lows[i] <= x for x in lows[i+1:i+3]):
            pivot_lows.append(lows[i])
    structure = "insufficient"
    if len(pivot_highs) >= 2 and len(pivot_lows) >= 2:
        if pivot_highs[-1] > pivot_highs[-2] and pivot_lows[-1] > pivot_lows[-2]:
            structure = "bullish"
        elif pivot_highs[-1] < pivot_highs[-2] and pivot_lows[-1] < pivot_lows[-2]:
            structure = "bearish"
        else:
            structure = "range"

    full = frame.sort_index()
    recent = full.tail(60)
    high, low = float(recent["High"].max()), float(recent["Low"].min())
    close = float(full["Close"].iloc[-1])
    position = (close - low) / (high - low) if high > low else None
    zone = "insufficient" if position is None else (
        "discount" if position <= 0.4 else "premium" if position >= 0.6 else "equilibrium"
    )
    closes = pd.to_numeric(full["Close"], errors="coerce")
    momentum20 = float((closes.iloc[-1] / closes.iloc[-21] - 1) * 100) if len(closes) > 20 and closes.iloc[-21] else None
    momentum60 = float((closes.iloc[-1] / closes.iloc[-61] - 1) * 100) if len(closes) > 60 and closes.iloc[-61] else None
    volumes = pd.to_numeric(full["Volume"], errors="coerce")
    avg_volume = float(volumes.iloc[-21:-1].mean()) if len(volumes) >= 21 else None
    volume_ratio = float(volumes.iloc[-1] / avg_volume) if avg_volume and avg_volume > 0 else None
    ma50 = closes.rolling(50, min_periods=50).mean()
    ma50_rising = bool(ma50.iloc[-1] > ma50.iloc[-11]) if len(ma50) >= 60 and pd.notna(ma50.iloc[-1]) and pd.notna(ma50.iloc[-11]) else None
    return {
        "market_structure": structure, "smc_zone": zone,
        "range_position": position, "momentum20": momentum20,
        "momentum60": momentum60, "volume_ratio20": volume_ratio,
        "ma50_rising": ma50_rising,
    }


def rank_combined(
    admd: Optional[pd.DataFrame],
    swing: Optional[pd.DataFrame],
    trend: Optional[pd.DataFrame] = None,
    context: Optional[pd.DataFrame] = None,
    tickers: Optional[list[str]] = None,
) -> pd.DataFrame:
    """Return a deterministic ranking for every eligible ticker plus signal tickers.

    Score 0-100: ADMD 20, Swing 20, trend 15, market structure 15,
    SMC range location 10, momentum 10, and volume confirmation 10.
    Missing context receives no points and is labelled insufficient.
    """
    admd = _valid_frame(admd)
    swing = _valid_frame(swing)
    trend = pd.DataFrame() if trend is None else trend.copy()
    context = pd.DataFrame() if context is None else context.copy()
    if not trend.empty and "ticker" not in trend.columns:
        raise ValueError("Trend frame must contain ticker")
    if not context.empty and "ticker" not in context.columns:
        raise ValueError("Context frame must contain ticker")

    tickers = sorted(
        set(admd.get("ticker", pd.Series(dtype=str)).astype(str).str.upper())
        | set(swing.get("ticker", pd.Series(dtype=str)).astype(str).str.upper())
        | {str(t).upper() for t in (tickers or [])}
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

    context_map = {}
    if not context.empty:
        for _, row in context.iterrows():
            context_map[str(row["ticker"]).upper()] = row.to_dict()

    def momentum_points(value):
        if value is None or pd.isna(value):
            return 0.0
        return max(0.0, min(5.0, ((float(value) + 10.0) / 20.0) * 5.0))

    results = []
    for ticker in tickers:
        a_signal, a_strength, a_row, a_bear_signal, a_bear_strength, a_bear_row = _best_signal(admd, ticker, BULLISH_ADMD, BEARISH_ADMD)
        s_signal, s_strength, s_row, s_bear_signal, s_bear_strength, s_bear_row = _best_signal(swing, ticker, BULLISH_SWING, BEARISH_SWING)

        a_bull = a_signal in BULLISH_ADMD
        a_bear = a_bear_signal in BEARISH_ADMD
        s_bull = s_signal in BULLISH_SWING
        s_bear = s_bear_signal in BEARISH_SWING

        points_admd = max(0.0, min(10.0, a_strength or 0.0)) * 2 if a_bull else 0.0
        points_swing = max(0.0, min(10.0, s_strength or 0.0)) * 2 if s_bull else 0.0
        trend_status = "unknown"
        if ticker in trend_map:
            close_t, ma50 = trend_map[ticker]
            if pd.notna(close_t) and pd.notna(ma50) and ma50 > 0:
                trend_status = "above_ma50" if close_t > ma50 else "below_ma50"
        ctx = context_map.get(ticker, {})
        ma50_rising = ctx.get("ma50_rising")
        points_trend = (15.0 if ma50_rising is not None and not pd.isna(ma50_rising) and bool(ma50_rising) else 10.0) if trend_status == "above_ma50" else 0.0
        market_structure = ctx.get("market_structure", "insufficient")
        smc_zone = ctx.get("smc_zone", "insufficient")
        points_structure = 15.0 if market_structure == "bullish" else 7.0 if market_structure == "range" else 0.0
        points_smc = 10.0 if smc_zone == "discount" else 7.0 if smc_zone == "equilibrium" else 3.0 if smc_zone == "premium" else 0.0
        points_momentum = momentum_points(ctx.get("momentum20")) + momentum_points(ctx.get("momentum60"))
        volume_ratio = ctx.get("volume_ratio20")
        points_volume = max(0.0, min(10.0, float(volume_ratio) * 5.0)) if volume_ratio is not None and pd.notna(volume_ratio) else 0.0
        score_breakdown = {
            "admd": round(points_admd, 1), "swing": round(points_swing, 1),
            "trend": points_trend, "structure": points_structure, "smc": points_smc,
            "momentum": round(points_momentum, 1), "volume": round(points_volume, 1),
        }
        score = round(sum(score_breakdown.values()), 1)
        risk_flags = []
        if a_bear:
            risk_flags.append("ADMD_BEARISH")
        if s_bear:
            risk_flags.append("SWING_BEARISH")
        if trend_status == "below_ma50":
            risk_flags.append("BELOW_MA50")
        if market_structure == "bearish":
            risk_flags.append("BEARISH_MARKET_STRUCTURE")

        has_bull = a_bull or s_bull
        if risk_flags and has_bull:
            category = "waspada"
        elif score >= 75 and a_signal == "Mark Up" and s_signal == "Swing_Confirmed_Bullish" and market_structure == "bullish" and trend_status == "above_ma50":
            category = "konfirmasi_kuat"
        elif score >= 60 and a_bull and s_bull and market_structure != "bearish" and trend_status != "below_ma50":
            category = "konfirmasi_awal"
        elif score >= 45 and has_bull and market_structure != "bearish" and trend_status != "below_ma50":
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
        if market_structure != "insufficient":
            reasons.append(f"struktur {market_structure}")
        if smc_zone != "insufficient":
            reasons.append(f"zona SMC {smc_zone}")
        if ctx.get("momentum20") is not None and pd.notna(ctx.get("momentum20")):
            reasons.append(f"momentum 20 sesi {float(ctx['momentum20']):.1f}%")
        if not reasons:
            reasons.append("Tidak ada sinyal bullish terkonfirmasi")

        results.append({
            "ticker": ticker, "category": category, "score": score,
            "admd_signal": a_signal, "admd_strength": a_strength if a_strength is not None else a_bear_strength,\n            "admd_status": a_signal or a_bear_signal,
            "swing_signal": s_signal, "swing_strength": s_strength,
            "close": close, "stop_price": stop, "target_price": target,
            "trend_status": trend_status, "risk_flags": risk_flags,
            "reason": "; ".join(reasons),
            "market_structure": market_structure, "smc_zone": smc_zone,
            "range_position": ctx.get("range_position"),
            "momentum20": ctx.get("momentum20"),
            "volume_ratio20": ctx.get("volume_ratio20"),
            "score_breakdown": score_breakdown,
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
    context_rows = [{"ticker": ticker, **_market_context(frame)} for ticker, frame in eligible.items()]
    return rank_combined(
        admd_results, swing_results, trend=trend,
        context=pd.DataFrame(context_rows), tickers=list(eligible),
    )
