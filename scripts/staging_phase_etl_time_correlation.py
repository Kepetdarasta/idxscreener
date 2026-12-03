"""Read-only time-correlation audit between ETL runs and phase_history writes.

STAGING ONLY. No writes; transaction is forced read-only and rolled back.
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


def show(cur, title: str, sql: str, params=(), limit: int = 300) -> None:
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
            db, read_only = cur.fetchone()
            if db != expected or read_only != "on":
                print(
                    f"ABORT: db={db!r}, expected={expected!r}, read_only={read_only!r}",
                    file=sys.stderr,
                )
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={read_only}")

            show(cur, "AFFECTED TICKER PHASE EVENTS", """
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at,
                       CASE WHEN updated_at > detected_at THEN 'UPDATED_AFTER_INSERT'
                            ELSE 'INSERT_OR_UNCHANGED' END AS write_pattern
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start <= %s
                  AND (phase_end IS NULL OR phase_end >= %s)
                ORDER BY stock_code, detected_at, id
            """, (TICKERS, END, START))

            show(cur, "PHASE EVENTS FALLING INSIDE FULL_PIPELINE EXECUTIONS", """
                WITH runs AS (
                    SELECT id AS etl_log_id, run_date, started_at, finished_at,
                           status, stocks_total, stocks_success, stocks_failed
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                phase_events AS (
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'detected_at'::text AS event_type, detected_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                    UNION ALL
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'updated_at'::text AS event_type, updated_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.etl_log_id, r.run_date, r.status, r.started_at, r.finished_at,
                       e.stock_code, e.phase_id, e.phase, e.phase_start,
                       e.event_type, e.event_at
                FROM runs r
                JOIN phase_events e
                  ON e.event_at >= r.started_at
                 AND e.event_at <= COALESCE(r.finished_at, r.started_at)
                ORDER BY r.started_at, e.event_at, e.stock_code
            """, (START, END, TICKERS, TICKERS), 500)

            show(cur, "PHASE EVENTS WITH NEAREST FULL_PIPELINE RUN", """
                WITH runs AS (
                    SELECT id AS etl_log_id, run_date, status, started_at, finished_at
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                events AS (
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'detected_at'::text AS event_type, detected_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                    UNION ALL
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'updated_at'::text AS event_type, updated_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT e.stock_code, e.phase_id, e.phase, e.phase_start,
                       e.event_type, e.event_at,
                       nearest.etl_log_id, nearest.run_date, nearest.status,
                       nearest.started_at, nearest.finished_at,
                       ROUND(EXTRACT(EPOCH FROM (e.event_at - nearest.started_at))::numeric, 1)
                           AS seconds_after_run_start,
                       CASE WHEN e.event_at BETWEEN nearest.started_at
                                   AND COALESCE(nearest.finished_at, nearest.started_at)
                            THEN 'INSIDE_RUN'
                            ELSE 'OUTSIDE_RUN' END AS timing_relation
                FROM events e
                LEFT JOIN LATERAL (
                    SELECT r.*
                    FROM runs r
                    ORDER BY ABS(EXTRACT(EPOCH FROM (e.event_at - r.started_at)))
                    LIMIT 1
                ) nearest ON TRUE
                ORDER BY e.event_at, e.stock_code, e.phase_id
            """, (START, END, TICKERS, TICKERS), 500)

            show(cur, "RUN COUNTS AND PHASE EVENT MATCH COUNTS", """
                WITH runs AS (
                    SELECT id, run_date, status, started_at, finished_at
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                events AS (
                    SELECT stock_code, detected_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                    UNION ALL
                    SELECT stock_code, updated_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.id, r.run_date, r.status, r.started_at, r.finished_at,
                       COUNT(e.event_at) AS phase_events_during_run,
                       COUNT(DISTINCT e.stock_code) AS affected_tickers_during_run
                FROM runs r
                LEFT JOIN events e
                  ON e.event_at >= r.started_at
                 AND e.event_at <= COALESCE(r.finished_at, r.started_at)
                GROUP BY r.id, r.run_date, r.status, r.started_at, r.finished_at
                ORDER BY r.started_at
            """, (START, END, TICKERS, TICKERS), 200)

        print("\nAudit complete. SELECT-only; transaction rolled back.")
        print("NOTE: timestamp proximity is correlation, not proof of causation; etl_log has no run_id on phase_history.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
