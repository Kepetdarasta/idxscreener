"""Read-only consistency audit for screening_results vs phase_history timestamps.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
The transaction is forced read-only and rolled back. No ETL execution or writes.

Focus: determine whether screening/phase mismatches correlate with reruns,
screening row recreation, or phase-history updates after screening creation.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

START = "2026-10-01"
END = "2026-10-20"
TICKERS = ["ACES", "BBCA", "BMRI", "BRPT", "GOTO", "JSMR", "SMGR", "TLKM", "UNTR"]


def show(cur, title: str, sql: str, params=(), limit: int = 250) -> list[tuple]:
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")
    return rows


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_db:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required.", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db, read_only = cur.fetchone()
            if db != expected_db or read_only != "on":
                print(
                    f"ABORT: database={db!r}, expected={expected_db!r}, "
                    f"transaction_read_only={read_only!r}",
                    file=sys.stderr,
                )
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={read_only}")

            show(cur, "SCREENING ROW TIMELINE", """
                SELECT stock_code, screen_date, phase, signal_type, created_at,
                       close_price, signal_score
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                ORDER BY stock_code, screen_date, created_at
            """, (TICKERS, START, END))

            show(cur, "PHASE HISTORY TIMELINE", """
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at, price_at_start, price_at_end
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start <= %s
                  AND (phase_end IS NULL OR phase_end >= %s)
                ORDER BY stock_code, phase_start, id
            """, (TICKERS, END, START))

            show(cur, "CURRENT SCREENING VS HALF-OPEN PHASE AT SCREEN DATE", """
                SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                       sr.created_at AS screening_created_at,
                       ph.id AS phase_id, ph.phase AS history_phase,
                       ph.phase_start, ph.phase_end, ph.detected_at, ph.updated_at,
                       ROUND(EXTRACT(EPOCH FROM (sr.created_at - ph.detected_at))::numeric, 1)
                           AS seconds_screening_after_phase_detected,
                       ROUND(EXTRACT(EPOCH FROM (sr.created_at - ph.updated_at))::numeric, 1)
                           AS seconds_screening_after_phase_updated
                FROM public.screening_results sr
                LEFT JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                WHERE sr.stock_code = ANY(%s)
                  AND sr.screen_date BETWEEN %s AND %s
                  AND sr.phase IS NOT NULL
                  AND (ph.id IS NULL OR ph.phase IS DISTINCT FROM sr.phase)
                ORDER BY sr.stock_code, sr.screen_date, ph.phase_start
            """, (TICKERS, START, END))

            show(cur, "SCREENING RECREATION COUNTS BY SCREEN DATE AND WRITE DATE", """
                SELECT screen_date, created_at::date AS row_write_date,
                       COUNT(*) AS rows, COUNT(DISTINCT stock_code) AS tickers,
                       MIN(created_at) AS first_write, MAX(created_at) AS last_write
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                GROUP BY screen_date, created_at::date
                ORDER BY screen_date, row_write_date
            """, (TICKERS, START, END))

            show(cur, "FULL PIPELINE RUNS NEAR THE MISMATCH WINDOW", """
                SELECT id, run_date, status, stocks_total, stocks_success, stocks_failed,
                       started_at, finished_at, error_message
                FROM public.etl_log
                WHERE process_name = 'full_pipeline'
                  AND run_date BETWEEN %s AND %s
                ORDER BY started_at, id
            """, (START, END))

            show(cur, "PHASE WRITES THAT OCCURRED AFTER SCREENING ROW CREATION", """
                SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                       sr.created_at AS screening_created_at,
                       ph.id, ph.phase AS history_phase, ph.phase_start, ph.phase_end,
                       ph.detected_at, ph.updated_at,
                       ROUND(EXTRACT(EPOCH FROM (ph.updated_at - sr.created_at))::numeric, 1)
                           AS seconds_phase_updated_after_screening
                FROM public.screening_results sr
                JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                 AND ph.updated_at > sr.created_at
                WHERE sr.stock_code = ANY(%s)
                  AND sr.screen_date BETWEEN %s AND %s
                ORDER BY sr.stock_code, sr.screen_date, ph.updated_at
            """, (TICKERS, START, END))

        print("\nAudit complete. SELECT-only; transaction rolled back.")
        print("Timestamp correlation is evidence, not proof of which process caused a change.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
