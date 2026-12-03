"""Read-only audit of all ETL process overlaps and phase_history write timing.

STAGING ONLY. Uses STAGING_DATABASE_URL, verifies database name and read-only
transaction, and always rolls back. Timing matches are correlations, not proof
of writer identity because phase_history has no etl_log run_id.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def dump(cur, title: str, sql: str, params=(), limit: int = 500) -> int:
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of all staging ETL processes and phase writes."
    )
    parser.add_argument("--start", default="2026-10-01")
    parser.add_argument("--end", default="2026-10-20")
    parser.add_argument(
        "--tickers",
        default="ACES,BBCA,BMRI,BRPT,GOTO,JSMR,SMGR,TLKM,UNTR",
    )
    args = parser.parse_args()
    tickers = sorted({x.strip().upper() for x in args.tickers.split(",") if x.strip()})
    if not tickers:
        print("ERROR: empty ticker list", file=sys.stderr)
        return 2

    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required", file=sys.stderr)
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
                print(
                    f"ABORT: database={db!r}, expected={expected!r}, "
                    f"transaction_read_only={read_only!r}",
                    file=sys.stderr,
                )
                return 2
            print(
                f"STAGING VERIFIED: database={db}; "
                f"transaction_read_only={read_only}; timezone={timezone}"
            )
            print(f"WINDOW: {args.start} through {args.end}; TICKERS: {', '.join(tickers)}")
            date_params = (args.start, args.end)

            dump(cur, "ALL ETL PROCESS COUNTS BY PROCESS / STATUS", """
                SELECT process_name, status, COUNT(*) AS runs,
                       MIN(started_at), MAX(finished_at),
                       SUM(COALESCE(stocks_total, 0)),
                       SUM(COALESCE(stocks_success, 0)),
                       SUM(COALESCE(stocks_failed, 0))
                FROM public.etl_log
                WHERE run_date BETWEEN %s AND %s
                GROUP BY process_name, status
                ORDER BY process_name, status
            """, date_params)

            dump(cur, "ALL ETL RUNS IN WINDOW", """
                SELECT id, run_date, process_name, status,
                       stocks_total, stocks_success, stocks_failed,
                       started_at, finished_at,
                       ROUND(EXTRACT(EPOCH FROM (finished_at - started_at))::numeric, 1)
                           AS duration_seconds
                FROM public.etl_log
                WHERE run_date BETWEEN %s AND %s
                ORDER BY started_at, id
            """, date_params, 1000)

            dump(cur, "OVERLAPPING RUNS ACROSS ANY PROCESS", """
                WITH runs AS (
                    SELECT id, run_date, process_name, status, started_at,
                           COALESCE(finished_at, NOW()) AS effective_end, finished_at
                    FROM public.etl_log
                    WHERE run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                )
                SELECT a.id, a.process_name, a.run_date, a.status,
                       a.started_at, a.finished_at,
                       b.id, b.process_name, b.run_date, b.status,
                       b.started_at, b.finished_at,
                       ROUND(EXTRACT(EPOCH FROM
                           (LEAST(a.effective_end, b.effective_end)
                            - GREATEST(a.started_at, b.started_at)))::numeric, 2)
                           AS overlap_seconds
                FROM runs a
                JOIN runs b ON a.id < b.id
                  AND a.started_at < b.effective_end
                  AND b.started_at < a.effective_end
                ORDER BY GREATEST(a.started_at, b.started_at), a.id, b.id
            """, date_params, 1000)

            dump(cur, "PHASE-RELATED PROCESS RUNS", """
                SELECT id, run_date, process_name, status, error_message,
                       started_at, finished_at
                FROM public.etl_log
                WHERE run_date BETWEEN %s AND %s
                  AND (
                    process_name ILIKE '%%phase%%'
                    OR process_name ILIKE '%%swing%%'
                    OR process_name ILIKE '%%screen%%'
                    OR process_name ILIKE '%%pipeline%%'
                  )
                ORDER BY started_at, id
            """, date_params, 1000)

            dump(cur, "PHASE_HISTORY INSERT / UPDATE EVENTS", """
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at,
                       CASE WHEN updated_at > detected_at THEN 'UPDATED_AFTER_INSERT'
                            ELSE 'INSERT_OR_UNCHANGED' END AS event_kind
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start BETWEEN %s AND %s
                ORDER BY detected_at, stock_code, id
            """, (tickers, args.start, args.end), 1000)

            dump(cur, "PHASE WRITE EVENTS FALLING INSIDE NON-FULL_PIPELINE RUNS", """
                WITH runs AS (
                    SELECT id, run_date, process_name, status, started_at,
                           COALESCE(finished_at, started_at) AS finished_at
                    FROM public.etl_log
                    WHERE run_date BETWEEN %s AND %s
                      AND process_name <> 'full_pipeline'
                      AND started_at IS NOT NULL
                ),
                events AS (
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'INSERT'::text AS event_kind, detected_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                    UNION ALL
                    SELECT stock_code, id, phase, phase_start,
                           'UPDATE'::text, updated_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.id AS etl_log_id, r.process_name, r.run_date, r.status,
                       r.started_at, r.finished_at,
                       e.stock_code, e.phase_id, e.phase, e.phase_start,
                       e.event_kind, e.event_at
                FROM runs r
                JOIN events e
                  ON e.event_at >= r.started_at AND e.event_at <= r.finished_at
                ORDER BY e.event_at, r.process_name, e.stock_code
            """, (
                args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
            ), 1000)

            dump(cur, "PHASE WRITES NEAR ANY OTHER ETL PROCESS (± 2 MINUTES)", """
                WITH runs AS (
                    SELECT id, run_date, process_name, status, started_at,
                           COALESCE(finished_at, started_at) AS finished_at
                    FROM public.etl_log
                    WHERE run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                events AS (
                    SELECT stock_code, id AS phase_id, phase, phase_start,
                           'INSERT'::text AS event_kind, detected_at AS event_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                    UNION ALL
                    SELECT stock_code, id, phase, phase_start,
                           'UPDATE'::text, updated_at
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.id, r.process_name, r.run_date, r.status,
                       r.started_at, r.finished_at,
                       e.stock_code, e.phase_id, e.phase, e.phase_start,
                       e.event_kind, e.event_at,
                       ROUND(EXTRACT(EPOCH FROM
                           (e.event_at - r.finished_at))::numeric, 2) AS seconds_from_finish
                FROM runs r
                JOIN events e
                  ON e.event_at BETWEEN r.started_at - INTERVAL '2 minutes'
                                    AND r.finished_at + INTERVAL '2 minutes'
                ORDER BY e.event_at, r.process_name, e.stock_code
            """, (
                args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
            ), 1500)

        print("\nAudit complete. SELECT-only; transaction will be rolled back.")
        print(
            "LIMITATION: ETL log timestamps can identify temporal overlap, but cannot prove "
            "which process wrote phase_history because that table has no run_id/source column."
        )
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
