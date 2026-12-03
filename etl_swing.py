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

import pandas as pd
from psycopg2.extras import execute_values

from etl_pipeline import get_conn, log_etl_run, sync_stocks
from src.data_quality.ohlcv import jakarta_today, utc_now_naive

logger = logging.getLogger(__name__)
PROCESS_NAME = "swing_signals"


def _num(v):
    """NaN/None -> None (NULL di database), selain itu float."""
    return None if v is None or pd.isna(v) else float(v)


def save_swing_signals(
    conn,
    df: pd.DataFrame,
    trade_date: date,
    processed_tickers: list[str] | None = None,
) -> int:
    """Replace signals only for symbols actually processed on trade_date.

    When processed_tickers is supplied, incomplete source coverage must not
    delete existing same-day signals for symbols whose OHLCV was unavailable.
    """
    rows = [
        (
            str(r["ticker"]).upper(), trade_date, r["signal"], r["direction"],
            float(r["close"]), float(r["strength"]), str(r.get("note", "")),
            _num(r.get("stop_price")), _num(r.get("target_price")),
        )
        for _, r in df.iterrows()
    ]
    processed = None if processed_tickers is None else sorted(
        {str(t).upper() for t in processed_tickers}
    )
    if processed is not None:
        row_tickers = {row[0] for row in rows}
        unexpected = row_tickers.difference(processed)
        if unexpected:
            raise ValueError(
                f"Signal rows contain unprocessed tickers: {sorted(unexpected)}"
            )

    with conn.cursor() as cur:
        if processed is None:
            cur.execute("DELETE FROM swing_signals WHERE signal_date = %s", (trade_date,))
        elif processed:
            cur.execute(
                "DELETE FROM swing_signals WHERE signal_date = %s AND stock_code = ANY(%s)",
                (trade_date, processed),
            )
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


def save_swing_trades(
    conn, rows: list, as_of: date, processed_tickers: list[str]
) -> int:
    """Perbarui snapshot hanya untuk ticker yang berhasil dievaluasi.

    Posisi ticker yang gagal di-fetch atau gagal dihitung tetap dipertahankan.
    Daftar kosong berarti tidak ada ticker yang aman diperbarui.
    """
    processed = sorted({str(t).upper() for t in processed_tickers})
    if not processed:
        logger.warning("Tracker tidak berhasil mengevaluasi ticker apa pun; snapshot swing_trades dipertahankan.")
        return 0

    cols = ("ticker", "status", "entry_date", "entry_price", "exit_date", "exit_price",
            "last_date", "last_price", "return_pct", "days_held", "worst_pct", "warning",
            "ma_cross_date", "macd_cross_date")
    tuples = [tuple(_py(r[c]) for c in cols) + (as_of,) for r in rows]
    row_tickers = {str(r["ticker"]).upper() for r in rows}
    unexpected = row_tickers.difference(processed)
    if unexpected:
        raise ValueError(f"Tracker rows contain unprocessed tickers: {sorted(unexpected)}")

    with conn.cursor() as cur:
        # Empty results are valid for successfully processed symbols: remove their
        # stale positions, but never touch symbols missing from this run.
        cur.execute("DELETE FROM swing_trades WHERE stock_code = ANY(%s)", (processed,))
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


def update_trend_tracker(conn, tickers: list, trade_date: date) -> int:
    """Lacak posisi MA5/MA20 + MACD dari histori panjang (SWING_TRACK_PERIOD) s.d. trade_date."""
    import config as cfg
    from src.data_fetcher.yfinance_fetcher import fetch_ohlcv
    from src.swing.trend_tracker import track_all
    from src.utils.asof import truncate_ohlcv

    ohlcv = fetch_ohlcv(tickers, period=getattr(cfg, "SWING_TRACK_PERIOD", "2y"), use_cache=False)
    ohlcv = truncate_ohlcv(ohlcv, trade_date) if ohlcv else {}
    if not ohlcv:
        logger.warning("Tracker posisi: tidak ada data harga — tabel swing_trades dibiarkan apa adanya")
        return 0
    rows, processed = track_all(ohlcv, return_processed=True)
    return save_swing_trades(conn, rows, trade_date, processed)


def run_swing_pipeline(trade_date: date = None, tickers: list = None) -> bool:
    from src.swing.swing_screener import load_history, run_swing

    trade_date = trade_date or jakarta_today()
    started_at = utc_now_naive()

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
        conn = get_conn()
        sync_stocks(conn, tickers)   # jaga FK stock_code kalau swing dijalankan lebih dulu

        ohlcv = load_history(tickers, as_of_date=trade_date)
        available_count = min(len(ohlcv), len(tickers))
        missing_count = max(0, len(tickers) - available_count)
        if not ohlcv:
            logger.warning(f"Tidak ada bar {trade_date} (libur bursa atau yfinance gagal) — skip")
            log_etl_run(
                conn, trade_date, PROCESS_NAME, "partial",
                total=len(tickers), success=0, failed=len(tickers),
                error="Tidak ada bar pada tanggal ini (libur bursa / yfinance gagal)",
                started_at=started_at,
            )
            return True

        logger.info(
            "Cakupan OHLCV swing: %s/%s saham tersedia; %s tidak tersedia",
            available_count, len(tickers), missing_count,
        )
        df = run_swing(tickers, as_of_date=trade_date, ohlcv=ohlcv)
        n = save_swing_signals(conn, df, trade_date, processed_tickers=list(ohlcv.keys()))

        # Pelacak posisi (tahan sampai MA cross down + MACD dead cross) — kegagalan tidak membatalkan sinyal harian
        try:
            n_pos = update_trend_tracker(conn, tickers, trade_date)
            logger.info(f"Tracker posisi swing: {n_pos} baris")
        except Exception as e:
            conn.rollback()
            logger.warning(f"Tracker posisi swing dilewati: {e}")

        log_status = "partial" if missing_count else "success"
        log_error = (
            f"{missing_count} ticker tidak memiliki histori OHLCV terbaru"
            if missing_count else None
        )
        # stocks_success/stocks_failed mengukur cakupan data OHLCV, bukan jumlah sinyal.
        log_etl_run(
            conn, trade_date, PROCESS_NAME, log_status,
            total=len(tickers), success=available_count, failed=missing_count,
            error=log_error, started_at=started_at,
        )
        logger.info(
            "ETL SWING SELESAI — %s: %s sinyal; OHLCV tersedia %s/%s saham",
            trade_date, n, available_count, len(tickers),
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
        today = jakarta_today()
        ok = True
        for i in range(args.backfill, -1, -1):
            d = today - timedelta(days=i)
            if d.weekday() < 5:
                ok = run_swing_pipeline(trade_date=d) and ok
        sys.exit(0 if ok else 1)
    else:
        target = date.fromisoformat(args.date) if args.date else jakarta_today()
        sys.exit(0 if run_swing_pipeline(trade_date=target) else 1)
