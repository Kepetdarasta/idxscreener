"""Read-only audit comparing screening creation timestamps with phase history events.

STAGING ONLY. SELECT statements only; transaction is forced read-only and rolled back.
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


def show(cur, title: str, sql: str, params=(), limit: int = 400) -> None:
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required.", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db, ro = cur.fetchone()
            if db != expected or ro != "on":
                print(f"ABORT: db={db!r}, expected={expected!r}, read_only={ro!r}", file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={ro}")

            show(cur, "SCREENING ROWS FOR AFFECTED TICKERS WITH WRITE TIMESTAMPS", """
                SELECT stock_code, screen_date, phase, created_at, close_price, signal_score
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                ORDER BY stock_code, screen_date, created_at
            """, (TICKERS, START, END), 500)

            show(cur, "MISMATCHES WITH SCREENING AND PHASE WRITE TIMESTAMPS", """
                SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                       sr.created_at AS screening_created_at,
                       ph.id AS phase_id, ph.phase AS history_phase,
                       ph.phase_start, ph.phase_end,
                       ph.detected_at, ph.updated_at,
                       ROUND(EXTRACT(EPOCH FROM (sr.created_at - ph.detected_at))::numeric, 1)
                           AS screening_seconds_after_phase_detected,
                       ROUND(EXTRACT(EPOCH FROM (sr.created_at - ph.updated_at))::numeric, 1)
                           AS screening_seconds_after_phase_updated
                FROM public.screening_results sr
                JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                WHERE sr.stock_code = ANY(%s)
                  AND sr.screen_date BETWEEN %s AND %s
                  AND sr.phase IS NOT NULL
                  AND ph.phase IS DISTINCT FROM sr.phase
                ORDER BY sr.stock_code, sr.screen_date, ph.id
            """, (TICKERS, START, END), 500)

            show(cur, "SCREENING CREATION COUNTS BY DATE AND TIMESTAMP", """
                SELECT screen_date, created_at::date AS created_date,
                       COUNT(*) AS rows_created,
                       COUNT(DISTINCT stock_code) AS tickers
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                GROUP BY screen_date, created_at::date
                ORDER BY screen_date, created_date
            """, (TICKERS, START, END), 300)

            show(cur, "FULL PIPELINE RUNS IN THE SAME PERIOD", """
                SELECT id, run_date, status, stocks_total, stocks_success, stocks_failed,
                       started_at, finished_at, error_message
                FROM public.etl_log
                WHERE process_name = 'full_pipeline'
                  AND run_date BETWEEN %s AND %s
                ORDER BY started_at, id
            """, (START, END), 300)

        print("\nAudit complete. SELECT-only; transaction rolled back.")
        print("Interpret timestamps as correlation evidence, not definitive causation.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
