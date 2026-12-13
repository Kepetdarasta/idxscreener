# =============================================================================
# src/signals/screener.py — Orchestrator ADMD (Wyckoff, jangka panjang)
# CATATAN: sinyal swing (MA cross / MACD cross) TIDAK didaftarkan di sini.
#          Lihat src/swing/swing_screener.py — sengaja dipisah.
# Murni berbasis harga + volume (OHLCV).
# =============================================================================

import logging
from pathlib import Path
from datetime import date
from typing import List
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as cfg
from src.signals import accumulation, distribution, markup, markdown, risk_manager
from src.data.ohlcv_repository import get_eligible_bars

logger = logging.getLogger(__name__)

SIGNAL_FUNCS = {
    "Akumulasi" : accumulation.detect,
    "Distribusi": distribution.detect,
    "Mark Up"   : markup.detect,
    "Mark Down" : markdown.detect,
}
SIGNAL_EMOJI = {
    "Akumulasi" : "🟢",
    "Distribusi": "🟠",
    "Mark Up"   : "🔵",
    "Mark Down" : "🔴",
}


def run_all(
    tickers: List[str] = None,
    use_cache: bool = True,
    save_output: bool = True,
    as_of_date: date = None,             # ← hitung sinyal "seolah-olah" pada tanggal ini (backfill)
) -> pd.DataFrame:
    from src.data_fetcher.yfinance_fetcher import fetch_ohlcv

    tickers = tickers or cfg.DEFAULT_UNIVERSE
    logger.info(f"Screening {len(tickers)} ticker — 4 sinyal ADMD")

    # 1. OHLCV
    logger.info("Step 1/2: Download OHLCV...")
    ohlcv = fetch_ohlcv(tickers, use_cache=use_cache)
    if not ohlcv:
        logger.error("Tidak ada data OHLCV.")
        return pd.DataFrame()

    # Shared Policy A: exact screening-date bar with positive volume is mandatory.
    screening_date = as_of_date
    if screening_date is None:
        latest_dates = [
            pd.Timestamp(frame.index[-1]).date()
            for frame in ohlcv.values()
            if frame is not None and not frame.empty
        ]
        if not latest_dates:
            return pd.DataFrame()
        screening_date = max(latest_dates)

    ohlcv = get_eligible_bars(ohlcv, screening_date)
    if not ohlcv:
        logger.warning(
            f"Tidak ada saham eligible pada {screening_date} "
            "(butuh candle exact-date dan volume > 0)."
        )
        return pd.DataFrame()

    # 2. Deteksi 4 sinyal
    logger.info("Step 2/2: Deteksi sinyal ADMD...")
    all_results = []
    for name, fn in SIGNAL_FUNCS.items():
        try:
            result = fn(ohlcv)
            if not result.empty:
                all_results.append(result)
                logger.info(f"  {SIGNAL_EMOJI[name]} {name}: {len(result)} sinyal")
            else:
                logger.info(f"  — {name}: tidak ada sinyal")
        except Exception as e:
            logger.error(f"  ✗ {name}: {e}")

    if not all_results:
        logger.warning("Tidak ada sinyal ditemukan.")
        return pd.DataFrame()

    combined = (
        pd.concat(all_results, ignore_index=True)
        .sort_values(["signal", "strength"], ascending=[True, False])
        .reset_index(drop=True)
    )

    # Stage 3: trade setup untuk Mark Up (Mark Up dengan RR rendah dibuang dari hasil)
    try:
        combined = risk_manager.attach_trade_setup(combined, ohlcv)
    except Exception as e:
        logger.error(f"  ✗ Stage 3 trade setup: {e}")

    if save_output:
        cfg.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        combined.to_csv(cfg.SIGNALS_OUTPUT_PATH, index=False)
        logger.info(f"Hasil disimpan → {cfg.SIGNALS_OUTPUT_PATH}")

    logger.info(f"Selesai — {len(combined)} sinyal")
    return combined


def run_single(
    signal_name: str,
    tickers: List[str] = None,
    use_cache: bool = True,
    as_of_date: date = None,
) -> pd.DataFrame:
    from src.data_fetcher.yfinance_fetcher import fetch_ohlcv

    if signal_name not in SIGNAL_FUNCS:
        raise ValueError(f"Signal tidak dikenal: '{signal_name}'. Pilih: {list(SIGNAL_FUNCS)}")

    tickers = tickers or cfg.DEFAULT_UNIVERSE
    raw = fetch_ohlcv(tickers, use_cache=use_cache)
    if not raw:
        return pd.DataFrame()

    screening_date = as_of_date
    if screening_date is None:
        latest_dates = [pd.Timestamp(frame.index[-1]).date() for frame in raw.values() if frame is not None and not frame.empty]
        if not latest_dates:
            return pd.DataFrame()
        screening_date = max(latest_dates)

    eligible = get_eligible_bars(raw, screening_date)
    return SIGNAL_FUNCS[signal_name](eligible) if eligible else pd.DataFrame()


def print_summary(df: pd.DataFrame) -> None:
    if df.empty:
        print("\n  Tidak ada sinyal ditemukan.\n")
        return

    print(f"\n{'='*65}")
    print(f"  IDX SCREENER — ADMD  ({len(df)} sinyal total)")
    print(f"{'='*65}")

    for signal, emoji in SIGNAL_EMOJI.items():
        subset = df[df["signal"] == signal]
        if subset.empty:
            continue
        print(f"\n{emoji} {signal.upper()} ({len(subset)} saham)")
        print(f"  {'Ticker':<7} {'Close':>9}  {'Str':>5}  Catatan")
        print(f"  {'-'*56}")
        for _, row in subset.iterrows():
            print(
                f"  {row['ticker']:<7} "
                f"Rp{row['close']:>8,.0f}  "
                f"{row['strength']:>5.1f}  "
                f"{row.get('note', '')}"
            )

    print(f"\n{'='*65}\n")
