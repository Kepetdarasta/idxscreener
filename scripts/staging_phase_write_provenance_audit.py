"""Read-only provenance correlation for screening and phase_history writes.

STAGING ONLY. SELECT-only transaction, explicitly rolled back.
Correlates phase_history detected_at/updated_at with etl_log execution windows.
It does not prove row-level causation because screening_results has no updated_at.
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


def show(cur, title: str, sql: str, params=(), limit: int = 500) -> None:
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required; DATABASE_URL is ignored.",
              file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT current_database(), current_setting('transaction_read_only'),
                       current_setting('TimeZone')
            """)
            db, read_only, timezone = cur.fetchone()
            if db != expected or read_only != "on":
                print(f"ABORT: database={db!r}, expected={expected!r}, read_only={read_only!r}",
                      file=sys.stderr)
                return 2

            print(f"STAGING VERIFIED: database={db}; transaction_read_only={read_only}; timezone={timezone}")
            print(f"WINDOW: {START} through {END}; tickers: {', '.join(TICKERS)}")

            show(cur, "PHASE ROWS WITH ETL RUN CONTAINING DETECTED_AT OR UPDATED_AT", """
                SELECT ph.stock_code, ph.id, ph.phase, ph.phase_start, ph.phase_end,
                       ph.detected_at, ph.updated_at,
                       d.id AS detected_run_id, d.process_name AS detected_process,
                       d.status AS detected_status, d.started_at AS detected_run_start,
                       d.finished_at AS detected_run_finish,
                       u.id AS updated_run_id, u.process_name AS updated_process,
                       u.status AS updated_status, u.started_at AS updated_run_start,
                       u.finished_at AS updated_run_finish
                FROM public.phase_history ph
                LEFT JOIN LATERAL (
                    SELECT id, process_name, status, started_at, finished_at
                    FROM public.etl_log
                    WHERE started_at <= ph.detected_at
                      AND finished_at >= ph.detected_at
                    ORDER BY started_at DESC, id DESC LIMIT 1
                ) d ON TRUE
                LEFT JOIN LATERAL (
                    SELECT id, process_name, status, started_at, finished_at
                    FROM public.etl_log
                    WHERE started_at <= ph.updated_at
                      AND finished_at >= ph.updated_at
                    ORDER BY started_at DESC, id DESC LIMIT 1
                ) u ON TRUE
                WHERE ph.stock_code = ANY(%s)
                  AND ph.phase_start BETWEEN %s AND %s
                ORDER BY ph.stock_code, ph.phase_start, ph.id
            """, (TICKERS, START, END))

            show(cur, "SCREENING CREATION TIME VS FULL_PIPELINE RUNS ON SAME RUN_DATE", """
                SELECT sr.stock_code, sr.screen_date, sr.phase, sr.created_at,
                       e.id AS etl_run_id, e.status, e.started_at, e.finished_at,
                       CASE WHEN e.started_at IS NOT NULL
                            THEN ROUND(EXTRACT(EPOCH FROM (sr.created_at - e.started_at))::numeric, 2)
                            ELSE NULL END AS seconds_after_run_start,
                       CASE WHEN e.finished_at IS NOT NULL
                            THEN ROUND(EXTRACT(EPOCH FROM (sr.created_at - e.finished_at))::numeric, 2)
                            ELSE NULL END AS seconds_after_run_finish
                FROM public.screening_results sr
                LEFT JOIN public.etl_log e
                  ON e.process_name = 'full_pipeline'
                 AND e.run_date = sr.screen_date
                 AND sr.created_at BETWEEN e.started_at - INTERVAL '10 minutes'
                                       AND COALESCE(e.finished_at, e.started_at) + INTERVAL '10 minutes'
                WHERE sr.stock_code = ANY(%s)
                  AND sr.screen_date BETWEEN %s AND %s
                ORDER BY sr.stock_code, sr.screen_date, e.started_at
            """, (TICKERS, START, END))

            show(cur, "FULL_PIPELINE RERUNS AFTER PHASE HISTORY WRITE ON SAME RUN_DATE", """
                SELECT ph.stock_code, ph.id AS phase_id, ph.phase, ph.phase_start,
                       ph.detected_at, e.id AS later_run_id, e.status,
                       e.started_at, e.finished_at
                FROM public.phase_history ph
                JOIN public.etl_log e
                  ON e.process_name = 'full_pipeline'
                 AND e.run_date = ph.phase_start
                 AND e.started_at > ph.detected_at
                WHERE ph.stock_code = ANY(%s)
                  AND ph.phase_start BETWEEN %s AND %s
                ORDER BY ph.stock_code, ph.phase_start, e.started_at
            """, (TICKERS, START, END))

            show(cur, "SCREENING CREATED_AT GROUPED BY SCREEN_DATE", """
                SELECT screen_date, created_at::date AS created_calendar_date,
                       COUNT(*) AS row_count, COUNT(DISTINCT stock_code) AS ticker_count,
                       MIN(created_at), MAX(created_at)
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                GROUP BY screen_date, created_at::date
                ORDER BY screen_date, created_calendar_date
            """, (TICKERS, START, END))

        print("\\nAudit complete. SELECT-only; transaction rolled back.")
        print("LIMITATION: created_at is insertion time, not last-update time; ON CONFLICT updates do not refresh it.")
        print("A missing ETL window match is not proof of an external write; etl_log timestamps and process coverage may be incomplete.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
