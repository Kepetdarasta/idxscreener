"""Read-only drill-down for screening/phase_history name mismatches.

STAGING ONLY. Uses explicit STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
Runs SELECT-only queries under transaction_read_only=on; always rolls back.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def show(title: str, rows: list[tuple], limit: int = 250) -> None:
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

            cur.execute("""
                WITH mismatches AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                           ph.phase AS history_phase, ph.id AS history_id,
                           ph.phase_start, ph.phase_end
                    FROM public.screening_results sr
                    JOIN public.phase_history ph
                      ON ph.stock_code = sr.stock_code
                     AND ph.phase_start <= sr.screen_date
                     AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                    WHERE sr.phase IS NOT NULL
                      AND ph.phase IS DISTINCT FROM sr.phase
                )
                SELECT * FROM mismatches
                ORDER BY stock_code, screen_date, history_id
            """)
            mismatches = cur.fetchall()
            show("EXACT SCREENING VS COVERING HISTORY MISMATCHES", mismatches)

            cur.execute("""
                WITH mismatches AS (
                    SELECT DISTINCT sr.stock_code, sr.screen_date
                    FROM public.screening_results sr
                    JOIN public.phase_history ph
                      ON ph.stock_code = sr.stock_code
                     AND ph.phase_start <= sr.screen_date
                     AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                    WHERE sr.phase IS NOT NULL
                      AND ph.phase IS DISTINCT FROM sr.phase
                ),
                affected AS (
                    SELECT stock_code, MIN(screen_date) AS first_mismatch,
                           MAX(screen_date) AS last_mismatch
                    FROM mismatches
                    GROUP BY stock_code
                )
                SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                       sr.signal_type, sr.signal_score, sr.close_price
                FROM public.screening_results sr
                JOIN affected a ON a.stock_code = sr.stock_code
                WHERE sr.screen_date BETWEEN a.first_mismatch - 5 AND a.last_mismatch + 5
                ORDER BY sr.stock_code, sr.screen_date
            """)
            screening_timeline = cur.fetchall()
            show("SCREENING TIMELINE FOR AFFECTED TICKERS (+/- 5 DAYS)", screening_timeline, 400)

            cur.execute("""
                WITH mismatches AS (
                    SELECT DISTINCT sr.stock_code
                    FROM public.screening_results sr
                    JOIN public.phase_history ph
                      ON ph.stock_code = sr.stock_code
                     AND ph.phase_start <= sr.screen_date
                     AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                    WHERE sr.phase IS NOT NULL
                      AND ph.phase IS DISTINCT FROM sr.phase
                )
                SELECT ph.stock_code, ph.id, ph.phase, ph.phase_start, ph.phase_end,
                       ph.price_at_start, ph.price_at_end, ph.detected_at, ph.updated_at
                FROM public.phase_history ph
                JOIN mismatches m ON m.stock_code = ph.stock_code
                ORDER BY ph.stock_code, ph.phase_start, ph.id
            """)
            histories = cur.fetchall()
            show("COMPLETE PHASE HISTORY FOR AFFECTED TICKERS", histories, 300)

            cur.execute("""
                WITH mismatches AS (
                    SELECT DISTINCT sr.stock_code
                    FROM public.screening_results sr
                    JOIN public.phase_history ph
                      ON ph.stock_code = sr.stock_code
                     AND ph.phase_start <= sr.screen_date
                     AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                    WHERE sr.phase IS NOT NULL
                      AND ph.phase IS DISTINCT FROM sr.phase
                )
                SELECT e.run_date, e.process_name, e.status,
                       e.stocks_total, e.stocks_success, e.stocks_failed,
                       LEFT(e.error_message, 300) AS error_message,
                       e.started_at, e.finished_at
                FROM public.etl_log e
                WHERE e.run_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-20'
                ORDER BY e.run_date, e.started_at
            """)
            etl_logs = cur.fetchall()
            show("ETL LOGS FOR OCTOBER MISMATCH WINDOW", etl_logs, 200)

        print("\nAudit complete. SELECT-only; transaction will be rolled back.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
