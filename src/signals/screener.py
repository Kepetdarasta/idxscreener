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
from src.utils.asof import truncate_ohlcv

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
    ohlcv_data: dict[str, pd.DataFrame] = None,
    return_detector_status: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, dict[str, bool]]:
    tickers = tickers or cfg.DEFAULT_UNIVERSE
    logger.info(f"Screening {len(tickers)} ticker — 4 sinyal ADMD")

    # 1. OHLCV: caller-supplied persisted data takes precedence; otherwise
    # retain the existing standalone Yahoo/cache behavior for manual screening.
    if ohlcv_data is None:
        from src.data_fetcher.yfinance_fetcher import fetch_ohlcv
        logger.info("Step 1/2: Download OHLCV...")
        ohlcv = fetch_ohlcv(tickers, use_cache=use_cache)
    else:
        logger.info("Step 1/2: Use OHLCV supplied by caller (database source).")
        normalized = {str(key).strip().upper(): value for key, value in ohlcv_data.items()}
        ohlcv = {ticker: normalized[ticker] for ticker in tickers if ticker in normalized}

    if not ohlcv:
        logger.error("Tidak ada data OHLCV.")
        empty = pd.DataFrame()
        return (empty, {name: False for name in SIGNAL_FUNCS}) if return_detector_status else empty

    # Potong data ke as_of_date supaya backfill menghasilkan sinyal yang benar per tanggal
    if as_of_date is not None:
        ohlcv = truncate_ohlcv(ohlcv, as_of_date)
        if not ohlcv:
            logger.warning(f"Tidak ada data OHLCV sampai {as_of_date}.")
            empty = pd.DataFrame()
            return (empty, {name: False for name in SIGNAL_FUNCS}) if return_detector_status else empty

    # 2. Deteksi 4 sinyal
    logger.info("Step 2/2: Deteksi sinyal ADMD...")
    all_results = []
    detector_status: dict[str, bool] = {}
    for name, fn in SIGNAL_FUNCS.items():
        try:
            result = fn(ohlcv)
            if result is None:
                raise RuntimeError("detector returned None instead of a DataFrame")
            if not isinstance(result, pd.DataFrame):
                raise TypeError(f"detector returned {type(result).__name__}, expected DataFrame")
            detector_status[name] = True
            if not result.empty:
                all_results.append(result)
                logger.info(f"  {SIGNAL_EMOJI[name]} {name}: {len(result)} sinyal")
            else:
                logger.info(f"  — {name}: tidak ada sinyal")
        except Exception as e:
            detector_status[name] = False
            logger.exception(f"  ✗ {name}: {e}")

    if not all_results:
        logger.warning("Tidak ada sinyal ditemukan.")
        empty = pd.DataFrame()
        return (empty, detector_status) if return_detector_status else empty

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
    return (combined, detector_status) if return_detector_status else combined


def run_single(
    signal_name: str,
    tickers: List[str] = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    from src.data_fetcher.yfinance_fetcher import fetch_ohlcv

    if signal_name not in SIGNAL_FUNCS:
        raise ValueError(f"Signal tidak dikenal: '{signal_name}'. Pilih: {list(SIGNAL_FUNCS)}")

    tickers = tickers or cfg.DEFAULT_UNIVERSE
    ohlcv   = fetch_ohlcv(tickers, use_cache=use_cache)

    return SIGNAL_FUNCS[signal_name](ohlcv)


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
