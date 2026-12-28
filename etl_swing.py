# =============================================================================
# etl_swing.py — ETL jalur SWING (MA cross & MACD cross, data harian)
#
# TERPISAH dari etl_pipeline.py (Wyckoff). Menulis hanya ke tabel swing_signals;
# tidak menyentuh screening_results / phase_history.
#
# Jalankan:
#   python etl_swing.py                    # hari ini
#   python etl_swing.py --date 2026-10-02  # tanggal tertentu
#   python etl_swing.py --backfill 10      # 10 hari kalender ke belakang
# =============================================================================

import logging
import sys
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
from psycopg2.extras import execute_values

from etl_pipeline import get_conn, log_etl_run

logger = logging.getLogger(__name__)
PROCESS_NAME = "swing_signals"


def _num(v):
    """NaN/None -> None (NULL di database), selain itu float."""
    return None if v is None or pd.isna(v) else float(v)


def save_swing_signals(conn, df: pd.DataFrame, trade_date: date) -> int:
    """Ganti seluruh sinyal swing pada trade_date (idempotent: re-run tidak menyisakan sinyal usang)."""
    rows = [
        (
            str(r["ticker"]).upper(), trade_date, r["signal"], r["direction"],
            float(r["close"]), float(r["strength"]), str(r.get("note", "")),
            _num(r.get("stop_price")), _num(r.get("target_price")),
        )
        for _, r in df.iterrows()
    ]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM swing_signals WHERE signal_date = %s", (trade_date,))
        if rows:
            execute_values(cur, """
                INSERT INTO swing_signals
                    (stock_code, signal_date, signal_type, direction, close_price, strength, note,
                     stop_price, target_price)
                VALUES %s
            """, rows)
    conn.commit()
    return len(rows)


def _py(v):
    """Tipe NumPy -> tipe Python murni (NumPy 2.x membuat psycopg2 menulis 'np.float64(...)' ke SQL)."""
    return v.item() if hasattr(v, "item") else v


def save_swing_trades(conn, rows: list, as_of: date) -> int:
    """Hitung-ulang-penuh: ganti seluruh isi swing_trades dalam satu transaksi."""
    cols = ("ticker", "status", "entry_date", "entry_price", "exit_date", "exit_price",
            "last_date", "last_price", "return_pct", "days_held", "worst_pct", "warning",
            "ma_cross_date", "macd_cross_date")
    tuples = [tuple(_py(r[c]) for c in cols) + (as_of,) for r in rows]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM swing_trades")
        if tuples:
            execute_values(cur, """
                INSERT INTO swing_trades
                    (stock_code, status, entry_date, entry_price, exit_date, exit_price,
                     last_date, last_price, return_pct, days_held, worst_pct, warning,
                     ma_cross_date, macd_cross_date, as_of)
                VALUES %s
            """, tuples)
    conn.commit()
    return len(tuples)


def update_trend_tracker(conn, tickers: list, trade_date: date) -> Optional[int]:
    """Lacak posisi MA5/MA20 + MACD dari histori panjang (SWING_TRACK_PERIOD) s.d. trade_date."""
    from src.data.ohlcv_repository import fetch_ohlcv_batch, get_eligible_bars
    from src.swing.trend_tracker import track_all

    batch = fetch_ohlcv_batch(
        tickers,
        source="neon_staging",
        end_date=trade_date,
    )
    # Policy A applies to tracker inputs too: only exact-date positive-volume
    # bars are eligible, while raw zero-volume history remains stored in Neon.
    ohlcv = get_eligible_bars(batch.bars, trade_date) if batch.bars else {}
    if not ohlcv:
        logger.warning(
            "Tracker posisi: tidak ada bar positif pada tanggal %s dari Neon STAGING; "
            "swing_trades dibiarkan apa adanya.",
            trade_date,
        )
        return None

    # save_swing_trades performs a full-table replacement. Do not replace a
    # two-year tracker with a partial universe or shorter Neon history: that
    # would erase or distort older positions. Every requested ticker must have
    # an exact-date positive-volume bar and sufficient persisted history.
    import config as cfg
    minimum = int(getattr(cfg, "SWING_TRACK_MIN_SESSIONS", 400))
    expected_codes = {str(code).strip().upper() for code in tickers if str(code).strip()}
    eligible_codes = set(ohlcv)
    missing_codes = sorted(expected_codes - eligible_codes)
    short_history = {
        code: len(frame)
        for code, frame in ohlcv.items()
        if len(frame) < minimum
    }
    if missing_codes or short_history:
        missing_sample = ", ".join(missing_codes[:8]) or "-"
        short_sample = ", ".join(
            f"{code}={count}" for code, count in sorted(short_history.items())[:8]
        ) or "-"
        logger.warning(
            "Tracker posisi tidak diperbarui: missing_exact_date=%d, short_history=%d, "
            "minimum=%d; missing=[%s]; short=[%s]. Tabel swing_trades tidak disentuh.",
            len(missing_codes), len(short_history), minimum,
            missing_sample, short_sample,
        )
        return None

    logger.info(
        "Tracker source=%s; tickers=%d; eligible=%d; minimum_sessions=%d",
        batch.provenance.source,
        len(batch.bars),
        len(ohlcv),
        minimum,
    )
    rows = track_all(ohlcv)
    # A completely empty recomputation for a non-empty universe is ambiguous:
    # it may indicate a broken calculation or unexpected input semantics.
    # Fail closed rather than deleting every previously persisted tracker row.
    if expected_codes and not rows:
        raise RuntimeError(
            "Swing tracker menghasilkan 0 baris untuk universe yang tidak kosong; "
            "swing_trades dipertahankan dan rekalkulasi dibatalkan."
        )
    return save_swing_trades(conn, rows, trade_date)


def run_swing_pipeline(trade_date: date = None, tickers: list = None) -> bool:
    from src.swing.swing_screener import load_history, run_swing

    trade_date = trade_date or date.today()
    started_at = datetime.now()

    if trade_date.weekday() >= 5:
        logger.info(f"Skip {trade_date} — weekend")
        return True

    if tickers is None:
        import config as cfg
        tickers = cfg.DEFAULT_UNIVERSE

    logger.info("=" * 60)
    logger.info(f"ETL SWING START — {trade_date} ({len(tickers)} ticker)")
    logger.info("=" * 60)

    conn = None
    try:
        # Fail before opening the writer connection or changing swing tables.
        from src.data.neon_ohlcv_reader import validate_staging_readonly_config
        validate_staging_readonly_config()
        conn = get_conn()
        # Swing consumes the already-reviewed stock master through daily_ohlcv.
        # Do not invoke the legacy ticker-only master writer from this pipeline.
        ohlcv = load_history(tickers, as_of_date=trade_date, source="neon_staging")
        if not ohlcv:
            logger.warning(f"Tidak ada bar {trade_date} (libur bursa atau yfinance gagal) — skip")
            log_etl_run(conn, trade_date, PROCESS_NAME, "partial", total=len(tickers),
                        error="Tidak ada bar positif pada tanggal ini di Neon STAGING (libur bursa / OHLCV belum tersedia)",
                        started_at=started_at)
            return True

        df = run_swing(tickers, as_of_date=trade_date, ohlcv=ohlcv)
        n = save_swing_signals(conn, df, trade_date)

        # Tracker adalah tahap terpisah: kegagalannya tidak membatalkan sinyal
        # harian yang sudah di-commit, tetapi harus tercermin sebagai partial.
        tracker_error = None
        try:
            n_pos = update_trend_tracker(conn, tickers, trade_date)
            if n_pos is None:
                tracker_error = (
                    "Tracker posisi tidak diperbarui karena data STAGING tidak "
                    "memenuhi gate; tabel swing_trades dipertahankan."
                )
                logger.warning(tracker_error)
            else:
                logger.info(f"Tracker posisi swing: {n_pos} baris")
        except Exception as e:
            conn.rollback()
            tracker_error = f"Tracker posisi swing gagal: {str(e)[:400]}"
            logger.warning(tracker_error, exc_info=True)

        run_status = "partial" if tracker_error else "success"
        log_etl_run(conn, trade_date, PROCESS_NAME, run_status,
                    total=len(ohlcv), success=n, error=tracker_error,
                    started_at=started_at)
        logger.info(
            "ETL SWING SELESAI — %s: %s, %s sinyal dari %s saham",
            trade_date, run_status, n, len(ohlcv),
        )
        return True

    except Exception as e:
        logger.error(f"ETL SWING ERROR: {e}", exc_info=True)
        if conn:
            try:
                conn.rollback()
                log_etl_run(conn, trade_date, PROCESS_NAME, "failed",
                            error=str(e)[:500], started_at=started_at)
            except Exception:
                pass
        return False
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ETL Swing (MA & MACD cross)")
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD. Default: hari ini")
    parser.add_argument("--backfill", type=int, default=0, help="Proses N hari kalender ke belakang")
    args = parser.parse_args()

    if args.backfill > 0:
        today = date.today()
        ok = True
        for i in range(args.backfill, -1, -1):
            d = today - timedelta(days=i)
            if d.weekday() < 5:
                ok = run_swing_pipeline(trade_date=d) and ok
        sys.exit(0 if ok else 1)
    else:
        target = date.fromisoformat(args.date) if args.date else date.today()
        sys.exit(0 if run_swing_pipeline(trade_date=target) else 1)
