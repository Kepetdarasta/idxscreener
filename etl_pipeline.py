# =============================================================================
# etl_pipeline.py — ETL Pipeline Stock Screening V2
#
# Menghubungkan screener v1 yang sudah ada ke database PostgreSQL (Neon).
# Jalankan manual:  python etl_pipeline.py
# Atau otomatis via scheduler (lihat scheduler.py)
#
# CATATAN: pipeline ini HANYA untuk jalur Wyckoff (jangka panjang).
# Sinyal swing (MA/MACD cross) ada di etl_swing.py — sengaja dipisah.
#
# Urutan proses:
#   1. Sync master saham  → tabel stocks
#   2. Fetch & simpan OHLCV harian → tabel daily_ohlcv
#   3. Jalankan screener ADMD → tabel screening_results
#   4. Deteksi & update fase → tabel phase_history
# =============================================================================

import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

# ── Path setup (sesuaikan jika struktur folder berbeda) ──────────────────────
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

# ── Logger ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(ROOT / "etl.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


# =============================================================================
# KONEKSI DATABASE
# =============================================================================

def get_conn():
    """Connect only to the explicitly named staging database."""
    url = os.getenv("STAGING_DATABASE_URL")
    expected_name = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_name:
        raise EnvironmentError(
            "STAGING_DATABASE_URL dan STAGING_DATABASE_NAME wajib diatur; "
            "DATABASE_URL tidak digunakan oleh pipeline ini."
        )
    conn = psycopg2.connect(url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            actual_name = cur.fetchone()[0]
        if actual_name != expected_name:
            raise RuntimeError(
                f"Database guard menolak koneksi: database aktual '{actual_name}' "
                f"berbeda dari STAGING_DATABASE_NAME '{expected_name}'."
            )
        logger.info("Database staging terverifikasi: %s", actual_name)
        return conn
    except Exception:
        conn.close()
        raise


# =============================================================================
# STEP 1 — SYNC MASTER SAHAM
# =============================================================================

STOCK_MASTER_CSV = ROOT / "data" / "universe" / "stocks_master.csv"

def _load_stock_master() -> dict:
    """Baca nama & sektor dari CSV. Return {kode: (nama, sektor, subsektor)}."""
    if not STOCK_MASTER_CSV.exists():
        logger.warning(f"       {STOCK_MASTER_CSV} tidak ditemukan — nama saham diisi kode.")
        return {}
    df = pd.read_csv(STOCK_MASTER_CSV, dtype=str).fillna("")
    master = {}
    for _, r in df.iterrows():
        code = r["stock_code"].strip().upper()
        if code:
            master[code] = (
                r["stock_name"].strip() or code,
                r["sector"].strip() or None,
                r["subsector"].strip() or None,
            )
    return master


def sync_stocks(conn, tickers: list[str]) -> None:
    """
    Upsert ticker ke tabel stocks dengan nama & sektor dari stocks_master.csv.
    Ticker yang tidak ada di CSV tetap masuk (nama = kode) dan tidak menimpa
    nama/sektor yang sudah terisi sebelumnya.
    """
    logger.info(f"[1/4] Sync master saham — {len(tickers)} ticker")
    master = _load_stock_master()

    rows = []
    for t in tickers:
        code = t.upper()
        name, sector, sub = master.get(code, (code, None, None))
        rows.append((code, name, sector, sub, True))

    missing = [t.upper() for t in tickers if t.upper() not in master]
    if missing:
        logger.warning(f"       {len(missing)} ticker belum ada di stocks_master.csv: {missing}")

    with conn.cursor() as cur:
        execute_values(cur, """
            INSERT INTO stocks (stock_code, stock_name, sector, subsector, is_active)
            VALUES %s
            ON CONFLICT (stock_code) DO UPDATE SET
                stock_name = CASE WHEN EXCLUDED.stock_name = EXCLUDED.stock_code
                                  THEN stocks.stock_name ELSE EXCLUDED.stock_name END,
                sector     = COALESCE(EXCLUDED.sector, stocks.sector),
                subsector  = COALESCE(EXCLUDED.subsector, stocks.subsector),
                updated_at = NOW()
        """, rows)
    conn.commit()
    logger.info("       Sync selesai.")

# =============================================================================
# STEP 2 — FETCH & SIMPAN OHLCV
# =============================================================================

def _save_ohlcv_quality_events(conn, events: list[tuple]) -> None:
    """Persist rejected/missing OHLCV observations for later diagnosis."""
    if not events:
        return
    from psycopg2.extras import execute_values

    with conn.cursor() as cur:
        execute_values(cur, """
            INSERT INTO data_quality_log
                (table_name, stock_code, observation_date, source_name,
                 severity, issue_code, details)
            VALUES %s
        """, events)



def fetch_and_save_ohlcv(conn, tickers: list[str], trade_date: date) -> tuple[int, int, list[str]]:
    """Fetch validated Yahoo Finance OHLCV. Volume is shares; value is an estimate."""
    from src.data_quality.ohlcv import estimate_traded_value, validate_ohlcv

    logger.info(f"[2/4] Fetch OHLCV — {trade_date}")
    try:
        import yfinance as yf
    except ImportError:
        logger.error("yfinance belum terinstall: pip install yfinance")
        return 0, len(tickers), []

    rows, rejected, saved_tickers, quality_events = [], 0, [], []
    tickers_yf = [f"{t}.JK" for t in tickers]
    for offset in range(0, len(tickers_yf), 20):
        batch = tickers_yf[offset:offset + 20]
        try:
            raw = yf.download(
                batch, start=trade_date, end=trade_date + timedelta(days=1),
                auto_adjust=False, progress=False, group_by="ticker", threads=False,
            )
        except Exception as exc:
            logger.error("yfinance batch %s failed: %s", batch, exc)
            rejected += len(batch)
            quality_events.extend(
                ("daily_ohlcv", t.removesuffix(".JK").upper(), trade_date, "yahoo_finance",
                 "error", "batch_fetch_failed", json.dumps({"error": str(exc)[:500]}))
                for t in batch
            )
            continue
        if raw is None or raw.empty:
            rejected += len(batch)
            quality_events.extend(
                ("daily_ohlcv", t.removesuffix(".JK").upper(), trade_date, "yahoo_finance",
                 "warning", "empty_batch_response", json.dumps({"batch_size": len(batch)}))
                for t in batch
            )
            continue

        for ticker_yf in batch:
            ticker = ticker_yf.removesuffix(".JK").upper()
            try:
                if isinstance(raw.columns, pd.MultiIndex):
                    if ticker_yf in raw.columns.get_level_values(0):
                        df_t = raw[ticker_yf]
                    elif len(batch) == 1 and "Open" in raw.columns.get_level_values(-1):
                        df_t = raw.xs(raw.columns.get_level_values(0)[0], axis=1, level=0)
                    else:
                        rejected += 1
                        quality_events.append((
                            "daily_ohlcv", ticker, trade_date, "yahoo_finance", "warning",
                            "ticker_missing_from_batch_response",
                            json.dumps({"batch": batch}),
                        ))
                        continue
                elif len(batch) == 1:
                    df_t = raw
                else:
                    rejected += 1
                    quality_events.append((
                        "daily_ohlcv", ticker, trade_date, "yahoo_finance", "warning",
                        "unexpected_batch_columns", json.dumps({"batch": batch}),
                    ))
                    continue
                day_rows = df_t.loc[df_t.index.date == trade_date] if not df_t.empty else pd.DataFrame()
                if day_rows.empty:
                    rejected += 1
                    quality_events.append((
                        "daily_ohlcv", ticker, trade_date, "yahoo_finance", "warning",
                        "no_bar_for_trade_date", json.dumps({"requested_date": str(trade_date)}),
                    ))
                    continue
                row = day_rows.iloc[-1]
                vals = [row.get(k) for k in ("Open", "High", "Low", "Close", "Volume")]
                valid, reason = validate_ohlcv(*vals)
                if not valid:
                    rejected += 1
                    logger.warning("%s rejected (%s)", ticker, reason)
                    quality_events.append((
                        "daily_ohlcv", ticker, trade_date, "yahoo_finance", "warning",
                        reason,
                        json.dumps({
                            "requested_date": str(trade_date),
                            "row_date": str(day_rows.index[-1].date()),
                            "values": {
                                field: str(value)
                                for field, value in zip(
                                    ("open", "high", "low", "close", "volume"), vals
                                )
                            },
                        }),
                    ))
                    continue
                op, hi, lo, close, volume = vals
                close, volume = float(close), int(volume)
                rows.append((
                    ticker, trade_date, float(op), float(hi), float(lo), close,
                    volume, estimate_traded_value(close, volume), None,
                    "shares", "yfinance_close_x_volume_estimate", "yahoo_finance",
                    datetime.now(timezone.utc),
                ))
                saved_tickers.append(ticker)
            except Exception as exc:
                rejected += 1
                logger.warning("%s skipped: %s", ticker, exc)
                quality_events.append((
                    "daily_ohlcv", ticker, trade_date, "yahoo_finance", "error",
                    "ticker_processing_error", json.dumps({"error": str(exc)[:500]}),
                ))

    if not rows:
        logger.warning("Tidak ada baris OHLCV valid untuk %s", trade_date)
        try:
            _save_ohlcv_quality_events(conn, quality_events)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return 0, rejected, []
    try:
        with conn.cursor() as cur:
            execute_values(cur, """
                INSERT INTO daily_ohlcv
                    (stock_code, trade_date, open_price, high_price, low_price,
                     close_price, volume, value, frequency, volume_unit,
                     value_source, source_name, ingested_at)
                VALUES %s
                ON CONFLICT (stock_code, trade_date) DO UPDATE SET
                    open_price = EXCLUDED.open_price, high_price = EXCLUDED.high_price,
                    low_price = EXCLUDED.low_price, close_price = EXCLUDED.close_price,
                    volume = EXCLUDED.volume, value = EXCLUDED.value,
                    frequency = EXCLUDED.frequency,
                    volume_unit = EXCLUDED.volume_unit, value_source = EXCLUDED.value_source,
                    source_name = EXCLUDED.source_name, ingested_at = EXCLUDED.ingested_at
            """, rows)
        _save_ohlcv_quality_events(conn, quality_events)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    logger.info("OHLCV tersimpan: %s; ditolak/tidak tersedia: %s", len(rows), rejected)
    return len(rows), rejected, saved_tickers


def load_ohlcv_from_db(
    conn,
    tickers: list[str],
    trade_date: date,
    lookback_days: int = 190,
) -> dict[str, pd.DataFrame]:
    """Read persisted OHLCV through trade_date and rebuild the screener features.

    This function is read-only. Yahoo Finance is not called here.
    A 190-calendar-day window approximates the existing six-month fetch horizon
    while allowing for weekends and exchange holidays.
    """
    from src.data_fetcher.yfinance_fetcher import _process_df

    normalized = sorted({str(t).strip().upper() for t in tickers if str(t).strip()})
    if not normalized:
        return {}

    start_date = trade_date - timedelta(days=lookback_days)
    with conn.cursor() as cur:
        cur.execute("""
            SELECT stock_code, trade_date, open_price, high_price, low_price,
                   close_price, volume
            FROM public.daily_ohlcv
            WHERE stock_code = ANY(%s)
              AND trade_date >= %s
              AND trade_date <= %s
            ORDER BY stock_code, trade_date
        """, (normalized, start_date, trade_date))
        rows = cur.fetchall()

    grouped: dict[str, list[tuple]] = {}
    for stock_code, observed_date, op, hi, lo, close, volume in rows:
        grouped.setdefault(str(stock_code).strip().upper(), []).append(
            (observed_date, op, hi, lo, close, volume)
        )

    result: dict[str, pd.DataFrame] = {}
    for ticker, observations in grouped.items():
        frame = pd.DataFrame(
            [
                {"Open": op, "High": hi, "Low": lo, "Close": close, "Volume": volume}
                for _day, op, hi, lo, close, volume in observations
            ],
            index=pd.to_datetime([item[0] for item in observations]),
        )
        frame.index.name = "Date"
        processed = _process_df(frame)
        if processed is not None and not processed.empty:
            result[ticker] = processed

    logger.info(
        "OHLCV DB loaded: %s/%s ticker, window %s..%s",
        len(result), len(normalized), start_date, trade_date,
    )
    return result


def assess_recent_market_activity(
    conn,
    tickers: list[str],
    trade_date: date,
    min_stale_sessions: int = 3,
) -> dict[str, str]:
    """Read recent stored OHLCV and log activity-quality warnings.

    Read-only: this function never inserts, updates, or deletes database rows.
    Results are diagnostic only and do not change screening eligibility.
    """
    from collections import defaultdict
    from src.data_quality.ohlcv import classify_market_activity

    normalized = sorted({str(t).strip().upper() for t in tickers if str(t).strip()})
    if not normalized:
        return {}

    with conn.cursor() as cur:
        cur.execute("""
            WITH ranked AS (
                SELECT stock_code, trade_date, open_price, high_price,
                       low_price, close_price, volume,
                       ROW_NUMBER() OVER (
                           PARTITION BY stock_code
                           ORDER BY trade_date DESC
                       ) AS rn
                FROM daily_ohlcv
                WHERE stock_code = ANY(%s)
                  AND trade_date <= %s
            )
            SELECT stock_code, trade_date, open_price, high_price,
                   low_price, close_price, volume
            FROM ranked
            WHERE rn <= 5
            ORDER BY stock_code, trade_date ASC
        """, (normalized, trade_date))
        rows = cur.fetchall()

    history = defaultdict(list)
    for stock_code, observation_date, op, hi, lo, close, volume in rows:
        history[str(stock_code).upper()].append(
            (observation_date, (op, hi, lo, close, volume))
        )

    statuses = {}
    for ticker in normalized:
        dated_observations = history.get(ticker, [])
        status = classify_market_activity(
            [values for _day, values in dated_observations],
            min_stale_sessions=min_stale_sessions,
            observation_dates=[day for day, _values in dated_observations],
        )
        statuses[ticker] = status
        if status == "POSSIBLE_SUSPENSION":
            logger.warning(
                "%s market activity warning: POSSIBLE_SUSPENSION "
                "(%s trailing observations; heuristic only, verify official IDX status)",
                ticker, min_stale_sessions,
            )
        elif status == "ZERO_VOLUME":
            logger.info("%s market activity: ZERO_VOLUME (diagnostic warning)", ticker)
        elif status == "INVALID_OBSERVATION":
            logger.warning("%s market activity: INVALID_OBSERVATION", ticker)

    return statuses


def fetch_and_save_index(conn, code: str = "IHSG", symbol: str = "^JKSE", period: str = "6mo") -> int:
    """Simpan penutupan harian IHSG ke market_index. Tidak kritis: gagal -> peringatan saja."""
    try:
        import yfinance as yf
        raw = yf.download(symbol, period=period, interval="1d", auto_adjust=True, progress=False)
        if raw is None or raw.empty:
            logger.warning(f"       Index {code}: data kosong dari Yahoo")
            return 0
        close = raw["Close"]
        if isinstance(close, pd.DataFrame):      # yfinance baru: kolom MultiIndex
            close = close.iloc[:, 0]
        close = close.dropna()
        rows = [(code, d.date(), float(v)) for d, v in close.items()]
        with conn.cursor() as cur:
            execute_values(cur, """
                INSERT INTO market_index (index_code, trade_date, close_price)
                VALUES %s
                ON CONFLICT (index_code, trade_date) DO UPDATE SET close_price = EXCLUDED.close_price
            """, rows)
        conn.commit()
        logger.info(f"       Index {code}: {len(rows)} hari tersimpan")
        return len(rows)
    except Exception as e:
        conn.rollback()
        logger.warning(f"       Index {code}: dilewati — {e}")
        return 0
    
# =============================================================================
# STEP 3 — JALANKAN SCREENER & SIMPAN HASIL
# =============================================================================

# Mapping sinyal v1 → phase di skema v2
SIGNAL_TO_PHASE = {
    "Akumulasi" : "accumulation",
    "Mark Up"   : "markup",
    "Distribusi": "distribution",
    "Mark Down" : "markdown",
}

def _wyckoff_only(df: pd.DataFrame) -> pd.DataFrame:
    """
    Sisakan hanya sinyal Wyckoff (ADMD) dan maksimal SATU sinyal per saham
    (strength tertinggi). Tanpa ini, saham yang kena dua sinyal di hari yang sama
    bikin ON CONFLICT error di screening_results dan fase bolak-balik di phase_history.
    """
    if df is None or df.empty:
        return pd.DataFrame()
    out = df[df["signal"].isin(SIGNAL_TO_PHASE.keys())].copy()
    if out.empty:
        return out
    out["_t"] = out["ticker"].astype(str).str.upper()
    return (
        out.sort_values("strength", ascending=False)
           .drop_duplicates("_t", keep="first")
           .drop(columns="_t")
           .reset_index(drop=True)
    )

# Prioritas fase bila satu saham muncul di beberapa sinyal pada hari yang sama
PHASE_PRIORITY = {"Mark Down": 4, "Mark Up": 3, "Distribusi": 2, "Akumulasi": 1}

def one_signal_per_ticker(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    d = df.copy()
    d["_prio"] = d["signal"].map(PHASE_PRIORITY).fillna(0)
    d = d.sort_values(["ticker", "_prio", "strength"], ascending=[True, False, False])
    return d.drop_duplicates("ticker", keep="first").drop(columns="_prio").reset_index(drop=True)

def _num(v):
    """NaN/None -> None (NULL di database), selain itu float."""
    return None if v is None or pd.isna(v) else float(v)

def run_screener_and_save(
    conn, tickers: list[str], trade_date: date,
    activity_statuses: dict[str, str] | None = None,
    ohlcv_data: dict[str, pd.DataFrame] | None = None,
) -> pd.DataFrame:
    """
    Jalankan screener ADMD dari v1, simpan hasilnya ke screening_results.
    Return DataFrame hasil screening.
    """
    logger.info(f"[3/4] Jalankan screener ADMD — {trade_date}")

    try:
        from src.signals.screener import run_all
    except ImportError as exc:
        raise RuntimeError("Tidak bisa import screener — proses screening dibatalkan") from exc

    df, detector_status = run_all(
        tickers=tickers, use_cache=False, save_output=False,
        as_of_date=trade_date, ohlcv_data=ohlcv_data,
        return_detector_status=True,
    )
    failed_detectors = [name for name, ok in detector_status.items() if not ok]
    if failed_detectors:
        raise RuntimeError(
            "ADMD detector failure(s); existing screening rows preserved: "
            + ", ".join(failed_detectors)
        )
    df = one_signal_per_ticker(df)
    df = _wyckoff_only(df)
    logger.info(f"       Screener selesai: {len(df)} sinyal; semua detektor berhasil")

    # Fetch close price dari DB untuk saham yang tidak ada di hasil screener
    # (screener hanya return saham yang punya sinyal)
    rows = []
    for _, row in df.iterrows():
        ticker  = str(row["ticker"]).upper()
        signal  = str(row.get("signal", ""))
        phase   = SIGNAL_TO_PHASE.get(signal, "unknown")
        close   = float(row.get("close",    0) or 0)
        score   = float(row.get("strength", 0) or 0)
        note    = str(row.get("note", ""))
        ticker_frame = (ohlcv_data or {}).get(ticker)
        latest_volume_ratio = row.get("vol_ratio")
        if latest_volume_ratio is None and ticker_frame is not None and not ticker_frame.empty:
            latest_volume_ratio = ticker_frame.iloc[-1].get("vol_ratio")

        rows.append((
            ticker,
            trade_date,
            close,
            _num(latest_volume_ratio),
            signal, # signal_type (nama asli dari v1)
            min(100, max(0, int(score * 10))),  # normalize 0–10 → 0–100
            phase,
            _num(row.get("range_high")),
            _num(row.get("range_low")),
            _num(row.get("entry_price")),
            _num(row.get("stop_loss")),
            _num(row.get("target_price")),
            _num(row.get("risk_reward_ratio")),
            (activity_statuses or {}).get(ticker, "NO_OBSERVATIONS"),
        ))

    # Replace this date's results for the successfully screened ticker set.
    # This also removes stale signals when a complete rerun produces no signal.
    with conn.cursor() as cur:
        cur.execute(
            "DELETE FROM screening_results WHERE screen_date = %s AND stock_code = ANY(%s)",
            (trade_date, tickers),
        )
        if rows:
            execute_values(cur, """
            INSERT INTO screening_results
                (stock_code, screen_date, close_price, volume_ratio, signal_type, signal_score, phase,
                 range_high, range_low, entry_price, stop_loss,target_price, risk_reward_ratio,
                 market_activity_status)
            VALUES %s
            ON CONFLICT (stock_code, screen_date) DO UPDATE SET
                close_price  = EXCLUDED.close_price,
                volume_ratio = EXCLUDED.volume_ratio,
                signal_type  = EXCLUDED.signal_type,
                signal_score = EXCLUDED.signal_score,
                phase             = EXCLUDED.phase,
                range_high        = EXCLUDED.range_high,
                range_low         = EXCLUDED.range_low,
                entry_price       = EXCLUDED.entry_price,
                stop_loss         = EXCLUDED.stop_loss,
                target_price      = EXCLUDED.target_price,
                risk_reward_ratio = EXCLUDED.risk_reward_ratio,
                market_activity_status = EXCLUDED.market_activity_status
            """, rows)
    logger.info(
        "       Screening results diganti untuk %s ticker: %s baris",
        len(tickers), len(rows),
    )
    return df


# =============================================================================
# STEP 4 — DETEKSI & UPDATE FASE
# =============================================================================

def update_phase_history(conn, df_screening: pd.DataFrame, trade_date: date) -> None:
    """
    Update phase_history. Aturan (Wyckoff = jangka panjang):
      - Fase berubah HANYA jika screener mendeteksi fase LAIN untuk saham itu.
      - Saham tanpa sinyal hari ini -> fase aktif dibiarkan berjalan (phase_end tetap NULL).
      - Fase lama ditutup di tanggal fase baru dimulai, dengan price_at_end = harga hari itu
        (tanggal & harga konsisten).
      - Idempotent: menjalankan ulang tanggal yang sama tidak menggandakan baris.
    """
    logger.info(f"[4/4] Update phase history — {trade_date}")

    # Match the winner-selection rule used before screening_results is persisted.
    # Without this, multiple ADMD detections for one ticker can produce different
    # phases in screening_results and phase_history.
    df = one_signal_per_ticker(df_screening)
    df = _wyckoff_only(df)
    if df.empty:
        logger.info("       Tidak ada sinyal Wyckoff hari ini, fase aktif dibiarkan berjalan.")
        return

    n_new = n_switch = 0
    with conn.cursor() as cur:
        for _, row in df.iterrows():
            ticker = str(row["ticker"]).upper()
            phase  = SIGNAL_TO_PHASE[row["signal"]]
            close  = float(row.get("close", 0) or 0)
            if close <= 0:
                continue

            # Serialize concurrent phase-history writers for this ticker until
            # the surrounding transaction commits or rolls back.
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"phase_history:{ticker}",),
            )

            cur.execute("""
                SELECT id, phase, phase_start
                FROM phase_history
                WHERE stock_code = %s AND phase_end IS NULL
                ORDER BY phase_start DESC LIMIT 1
            """, (ticker,))
            active = cur.fetchone()

            if active is None:
                cur.execute("""
                    INSERT INTO phase_history (stock_code, phase, phase_start, price_at_start)
                    VALUES (%s, %s, %s, %s)
                """, (ticker, phase, trade_date, close))
                n_new += 1
                continue

            active_id, active_phase, active_start = active

            if active_phase == phase:
                continue  # fase sama -> tetap berjalan

            if active_start > trade_date:
                logger.warning(f"       {ticker}: fase aktif dimulai {active_start} > {trade_date}, skip (backfill tidak berurutan?)")
                continue

            if active_start == trade_date:
                # re-run di hari yang sama dengan hasil berbeda -> koreksi in-place
                cur.execute("""
                    UPDATE phase_history
                    SET phase = %s, price_at_start = %s, updated_at = NOW()
                    WHERE id = %s
                """, (phase, close, active_id))
            else:
                cur.execute("""
                    UPDATE phase_history
                    SET phase_end = %s, price_at_end = %s, updated_at = NOW()
                    WHERE id = %s
                """, (trade_date, close, active_id))
                cur.execute("""
                    INSERT INTO phase_history (stock_code, phase, phase_start, price_at_start)
                    VALUES (%s, %s, %s, %s)
                """, (ticker, phase, trade_date, close))

            n_switch += 1
            logger.info(f"       {ticker}: {active_phase} → {phase}")

    logger.info(f"       Phase history updated: {n_new} fase baru, {n_switch} transisi.")


# =============================================================================
# LOGGING ETL RUN
# =============================================================================

def log_etl_run(conn, run_date: date, process: str, status: str,
                total: int = 0, success: int = 0, failed: int = 0,
                error: str = None, started_at: datetime = None) -> None:
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO etl_log
                (run_date, process_name, status, stocks_total, stocks_success,
                 stocks_failed, error_message, started_at, finished_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
        """, (run_date, process, status, total, success, failed, error, started_at))
    conn.commit()


# =============================================================================
# MAIN — PIPELINE UTAMA
# =============================================================================

def run_pipeline(trade_date: date = None, tickers: list[str] = None) -> bool:
    """
    Jalankan full ETL pipeline untuk satu tanggal.

    Parameters
    ----------
    trade_date : date yang diproses, default = hari ini
    tickers    : list ticker, default = dari config DEFAULT_UNIVERSE

    Returns
    -------
    True jika berhasil, False jika ada error kritis
    """
    from src.data_quality.ohlcv import jakarta_today, utc_now_naive
    trade_date = trade_date or jakarta_today()
    started_at = utc_now_naive()

    # Skip weekend
    if trade_date.weekday() >= 5:
        logger.info(f"Skip {trade_date} — hari libur (weekend)")
        return True

    # Load tickers dari config jika tidak diisi
    if tickers is None:
        try:
            import config as cfg
            tickers = cfg.DEFAULT_UNIVERSE
        except ImportError:
            logger.error("Tidak bisa import config.py — pastikan file ada")
            return False

    logger.info("=" * 60)
    logger.info(f"ETL PIPELINE START — {trade_date} ({len(tickers)} ticker)")
    logger.info("=" * 60)

    conn = None
    try:
        conn = get_conn()

        # Step 1 — Master saham
        sync_stocks(conn, tickers)

        # Step 2 — OHLCV
        n_ohlcv, n_rejected, valid_tickers = fetch_and_save_ohlcv(conn, tickers, trade_date)
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO data_source_log
                    (process_name, source_name, requested_for, status,
                     records_received, records_saved, records_rejected, details)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            """, (
                "daily_ohlcv", "yahoo_finance", trade_date,
                "success" if n_ohlcv and not n_rejected else ("partial" if n_ohlcv else "failed"),
                n_ohlcv + n_rejected, n_ohlcv, n_rejected,
                json.dumps({"volume_unit": "shares", "value_is_estimate": True}),
            ))
        conn.commit()
        fetch_and_save_index(conn)  # IHSG (tidak kritis)
        if n_ohlcv == 0:
            # Libur bursa (atau yfinance gagal): jangan lanjut, kalau tidak sinyal data lama
            # akan tersimpan dengan label tanggal ini.
            logger.warning(f"OHLCV kosong untuk {trade_date} — step 3-4 di-skip")
            log_etl_run(
                conn, trade_date, "full_pipeline", "partial", total=len(tickers),
                failed=len(tickers), error="OHLCV kosong (libur bursa atau yfinance gagal) — step 3-4 di-skip",
                started_at=started_at,
            )
            return False

        # Diagnostic only: warn on repeated flat OHLC / zero-volume observations.
        # This does not change screening eligibility or mutate stored OHLCV.
        activity_statuses = assess_recent_market_activity(
            conn, tickers, trade_date
        )
        flagged = [
            ticker for ticker, status in activity_statuses.items()
            if status == "POSSIBLE_SUSPENSION"
        ]
        if flagged:
            logger.warning(
                "Possible suspended/stale activity detected (not official status): %s",
                flagged,
            )

        # Step 3 — Read the persisted database rows; do not download OHLCV again.
        screening_ohlcv = load_ohlcv_from_db(conn, valid_tickers, trade_date)
        db_tickers = sorted(screening_ohlcv)
        if not db_tickers:
            raise RuntimeError(
                f"Tidak ada histori OHLCV yang cukup di daily_ohlcv sampai {trade_date}; "
                "screening dibatalkan agar tidak memakai cache/Yahoo sebagai fallback."
            )
        df_result = run_screener_and_save(
            conn, db_tickers, trade_date,
            activity_statuses=activity_statuses,
            ohlcv_data=screening_ohlcv,
        )

        # Attach diagnostic status to the in-memory screening result for downstream
        # consumers. This is intentionally not persisted to screening_results yet:
        # that requires a separately reviewed additive migration and view update.
        if not df_result.empty and "ticker" in df_result.columns:
            df_result["market_activity_status"] = (
                df_result["ticker"]
                .astype(str)
                .str.upper()
                .map(activity_statuses)
                .fillna("NO_OBSERVATIONS")
            )
            status_counts = df_result["market_activity_status"].value_counts().to_dict()
            logger.info("Market activity status on screening results: %s", status_counts)
            flagged_results = df_result[
                df_result["market_activity_status"].isin(
                    ["ZERO_VOLUME", "POSSIBLE_SUSPENSION", "INVALID_OBSERVATION", "NO_OBSERVATIONS"]
                )
            ]
            for _, flagged_row in flagged_results.iterrows():
                logger.warning(
                    "Screening result quality warning: %s status=%s; "
                    "signal remains unchanged pending review",
                    str(flagged_row["ticker"]).upper(),
                    flagged_row["market_activity_status"],
                )

        # Step 4 — Phase history
        update_phase_history(conn, df_result, trade_date)
        # Screening replacement and phase transitions are one atomic unit.
        conn.commit()

        # Log sukses
        log_etl_run(
            conn, trade_date, "full_pipeline", "partial" if n_rejected else "success",
            total=len(tickers), success=n_ohlcv, failed=max(n_rejected, len(tickers) - n_ohlcv),
            error=(f"{n_rejected} ticker tidak memiliki OHLCV valid" if n_rejected else None),
            started_at=started_at
        )

        logger.info("=" * 60)
        logger.info(f"ETL PIPELINE SELESAI — {trade_date}")
        logger.info(f"  OHLCV   : {n_ohlcv} saham; rejected/unavailable: {n_rejected}")
        logger.info(f"  Sinyal  : {len(df_result)} saham")
        logger.info("=" * 60)
        return True

    except Exception as e:
        logger.error(f"ETL PIPELINE ERROR: {e}", exc_info=True)
        if conn:
            try:
                conn.rollback()
                log_etl_run(
                    conn, trade_date, "full_pipeline", "failed",
                    error=str(e)[:500], started_at=started_at
                )
            except Exception:
                pass
        return False

    finally:
        if conn:
            conn.close()


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ETL Pipeline Stock Screening V2")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Tanggal proses (YYYY-MM-DD). Default: hari ini"
    )
    parser.add_argument(
        "--backfill",
        type=int,
        default=0,
        help="Proses N hari ke belakang. Contoh: --backfill 5"
    )
    args = parser.parse_args()

    if args.backfill > 0:
        # Mode backfill: proses beberapa hari sekaligus
        from src.data_quality.ohlcv import jakarta_today
        today = jakarta_today()
        for i in range(args.backfill, -1, -1):
            d = today - timedelta(days=i)
            if d.weekday() < 5:  # skip weekend
                run_pipeline(trade_date=d)
    else:
        # Mode normal: proses satu hari
        from src.data_quality.ohlcv import jakarta_today
        target = date.fromisoformat(args.date) if args.date else jakarta_today()
        success = run_pipeline(trade_date=target)
        sys.exit(0 if success else 1)
