"""Read-only audit for overlapping full_pipeline executions and phase/screening writes.

STAGING ONLY. Uses a read-only PostgreSQL transaction and always rolls it back.
This establishes timing correlation, not definitive causation: phase_history and
screening_results do not store an ETL run_id.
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


def show(cur, title: str, sql: str, params=(), limit: int = 300) -> int:
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")
    return len(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only audit for overlapping staging ETL runs and phase writes."
    )
    parser.add_argument("--start", default="2026-10-01", help="Start date inclusive (YYYY-MM-DD)")
    parser.add_argument("--end", default="2026-10-20", help="End date inclusive (YYYY-MM-DD)")
    parser.add_argument(
        "--tickers",
        default="ACES,BBCA,BMRI,BRPT,GOTO,JSMR,SMGR,TLKM,UNTR",
        help="Comma-separated affected tickers; default is the October audit set.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    tickers = sorted({item.strip().upper() for item in args.tickers.split(",") if item.strip()})
    if not tickers:
        print("ERROR: ticker list is empty.", file=sys.stderr)
        return 2

    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required.", file=sys.stderr)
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
                    f"ABORT: db={db!r}, expected={expected!r}, read_only={read_only!r}",
                    file=sys.stderr,
                )
                return 2
            print(
                f"STAGING VERIFIED: database={db}; transaction_read_only={read_only}; "
                f"timezone={timezone}"
            )
            print(f"WINDOW: {args.start} through {args.end}; TICKERS: {', '.join(tickers)}")

            run_filter = (args.start, args.end)
            show(cur, "FULL_PIPELINE RUNS IN AUDIT WINDOW", """
                SELECT id, run_date, status, stocks_total, stocks_success, stocks_failed,
                       started_at, finished_at,
                       ROUND(EXTRACT(EPOCH FROM (finished_at - started_at))::numeric, 1)
                           AS duration_seconds
                FROM public.etl_log
                WHERE process_name = 'full_pipeline'
                  AND run_date BETWEEN %s AND %s
                ORDER BY started_at, id
            """, run_filter, 500)

            show(cur, "OVERLAPPING FULL_PIPELINE RUN PAIRS", """
                WITH runs AS (
                    SELECT id, run_date, status, started_at,
                           COALESCE(finished_at, NOW()) AS effective_end,
                           finished_at
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                )
                SELECT a.id, a.run_date, a.status, a.started_at, a.finished_at,
                       b.id, b.run_date, b.status, b.started_at, b.finished_at,
                       ROUND(EXTRACT(EPOCH FROM
                           (LEAST(a.effective_end, b.effective_end)
                            - GREATEST(a.started_at, b.started_at)))::numeric, 1)
                           AS overlap_seconds
                FROM runs a
                JOIN runs b ON a.id < b.id
                  AND a.started_at < b.effective_end
                  AND b.started_at < a.effective_end
                ORDER BY GREATEST(a.started_at, b.started_at)
            """, run_filter, 500)

            show(cur, "SCREENING ROW CREATION TIMESTAMPS FOR AFFECTED TICKERS", """
                SELECT stock_code, screen_date, phase, signal_type, created_at
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                ORDER BY created_at, stock_code
            """, (tickers, args.start, args.end), 1000)

            show(cur, "PHASE HISTORY WRITE TIMESTAMPS FOR AFFECTED TICKERS", """
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at,
                       CASE WHEN updated_at > detected_at THEN 'UPDATED_AFTER_INSERT'
                            ELSE 'INSERT_OR_UNCHANGED' END AS write_pattern
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start <= %s
                  AND (phase_end IS NULL OR phase_end >= %s)
                ORDER BY detected_at, stock_code, id
            """, (tickers, args.end, args.start), 1000)

            show(cur, "SCREENING AND PHASE WRITES FALLING INSIDE FULL_PIPELINE RUNS", """
                WITH runs AS (
                    SELECT id AS etl_log_id, run_date, status, started_at,
                           COALESCE(finished_at, started_at) AS finished_at
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                writes AS (
                    SELECT 'screening_results'::text AS table_name, stock_code,
                           screen_date AS data_date, phase,
                           created_at AS write_at, id AS row_id
                    FROM public.screening_results
                    WHERE stock_code = ANY(%s)
                      AND screen_date BETWEEN %s AND %s
                    UNION ALL
                    SELECT 'phase_history'::text, stock_code, phase_start, phase,
                           detected_at, id
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                    UNION ALL
                    SELECT 'phase_history_updated'::text, stock_code, phase_start, phase,
                           updated_at, id
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.etl_log_id, r.run_date, r.status, r.started_at, r.finished_at,
                       w.table_name, w.stock_code, w.row_id, w.data_date, w.phase, w.write_at
                FROM runs r
                JOIN writes w
                  ON w.write_at >= r.started_at AND w.write_at <= r.finished_at
                ORDER BY w.write_at, r.etl_log_id, w.stock_code
            """, (
                args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
            ), 1500)

            show(cur, "RUNS WITH MULTIPLE WRITES FOR THE SAME TICKER NEAR THE RUN WINDOW", """
                WITH runs AS (
                    SELECT id, run_date, status, started_at,
                           COALESCE(finished_at, started_at) AS finished_at
                    FROM public.etl_log
                    WHERE process_name = 'full_pipeline'
                      AND run_date BETWEEN %s AND %s
                      AND started_at IS NOT NULL
                ),
                writes AS (
                    SELECT stock_code, created_at AS write_at, 'screening'::text AS kind
                    FROM public.screening_results
                    WHERE stock_code = ANY(%s)
                      AND screen_date BETWEEN %s AND %s
                    UNION ALL
                    SELECT stock_code, detected_at, 'phase_insert'::text
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                    UNION ALL
                    SELECT stock_code, updated_at, 'phase_update'::text
                    FROM public.phase_history
                    WHERE stock_code = ANY(%s)
                      AND phase_start BETWEEN %s AND %s
                      AND updated_at IS DISTINCT FROM detected_at
                )
                SELECT r.id, r.run_date, r.started_at, r.finished_at,
                       w.stock_code, COUNT(*) AS writes_in_run,
                       ARRAY_AGG(w.kind || '@' || w.write_at::text ORDER BY w.write_at)
                           AS write_events
                FROM runs r
                JOIN writes w
                  ON w.write_at BETWEEN r.started_at AND r.finished_at
                GROUP BY r.id, r.run_date, r.started_at, r.finished_at, w.stock_code
                HAVING COUNT(*) > 1
                ORDER BY r.started_at, w.stock_code
            """, (
                args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
                tickers, args.start, args.end,
            ), 1000)

        print("\nAudit complete. SELECT-only; transaction will be rolled back.")
        print(
            "INTERPRETATION: overlap between ETL runs is direct evidence of concurrent "
            "execution. A write timestamp falling inside a run is only temporal correlation; "
            "without run_id on screening_results/phase_history it cannot prove which run wrote it."
        )
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
