"""Read-only deep audit of phase_history interval integrity on staging.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
Forces transaction_read_only=on; executes SELECT statements only.
Uses half-open intervals [phase_start, phase_end), matching ETL transition semantics.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def show(title: str, rows: list[tuple], limit: int = 50) -> None:
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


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
                print(f"ABORT: database={db!r}, expected={expected_db!r}, read_only={read_only!r}", file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={read_only}")

            cur.execute("""
                SELECT COUNT(*) AS total_rows,
                       COUNT(*) FILTER (WHERE phase_end IS NULL) AS active_rows,
                       COUNT(DISTINCT stock_code) AS ticker_count,
                       COUNT(*) FILTER (WHERE phase_end < phase_start) AS invalid_intervals
                FROM public.phase_history
            """)
            print("\nPHASE HISTORY TOTALS (total, active, tickers, invalid_intervals):", cur.fetchone())

            cur.execute("""
                SELECT stock_code, COUNT(*) AS active_count,
                       ARRAY_AGG(id ORDER BY phase_start, id) AS row_ids,
                       ARRAY_AGG(phase ORDER BY phase_start, id) AS phases,
                       ARRAY_AGG(phase_start ORDER BY phase_start, id) AS starts
                FROM public.phase_history
                WHERE phase_end IS NULL
                GROUP BY stock_code
                HAVING COUNT(*) > 1
                ORDER BY active_count DESC, stock_code
            """)
            active_duplicates = cur.fetchall()
            show("MULTIPLE ACTIVE PHASE ROWS PER TICKER", active_duplicates)

            cur.execute("""
                SELECT a.stock_code, a.id, a.phase, a.phase_start, a.phase_end,
                       b.id, b.phase, b.phase_start, b.phase_end
                FROM public.phase_history a
                JOIN public.phase_history b
                  ON b.stock_code = a.stock_code
                 AND b.id > a.id
                 AND a.phase_start < COALESCE(b.phase_end, 'infinity'::date)
                 AND b.phase_start < COALESCE(a.phase_end, 'infinity'::date)
                ORDER BY a.stock_code, a.phase_start, b.phase_start
            """)
            overlaps = cur.fetchall()
            show("OVERLAPPING PHASE INTERVALS (half-open)", overlaps, 100)

            cur.execute("""
                SELECT stock_code, phase_start, COUNT(*) AS rows_at_same_start,
                       ARRAY_AGG(id ORDER BY id) AS row_ids,
                       ARRAY_AGG(phase ORDER BY id) AS phases
                FROM public.phase_history
                GROUP BY stock_code, phase_start
                HAVING COUNT(*) > 1
                ORDER BY rows_at_same_start DESC, stock_code, phase_start
            """)
            same_start = cur.fetchall()
            show("MULTIPLE PHASE ROWS WITH SAME START DATE", same_start)

            cur.execute("""
                SELECT stock_code, id, phase, phase_start, phase_end
                FROM public.phase_history
                WHERE phase_end IS NOT NULL AND phase_end < phase_start
                ORDER BY stock_code, phase_start
            """)
            invalid = cur.fetchall()
            show("INVALID DATE INTERVALS", invalid)

            cur.execute("""
                SELECT stock_code, phase_start, phase_end, phase
                FROM public.phase_history
                WHERE phase_end IS NULL
                ORDER BY stock_code, phase_start DESC
            """)
            active_rows = cur.fetchall()
            show("ACTIVE PHASE ROWS (sample)", active_rows, 100)

            cur.execute("""
                SELECT COUNT(*) AS tickers_with_history,
                       COUNT(*) FILTER (WHERE active_rows = 0) AS tickers_without_active_phase,
                       COUNT(*) FILTER (WHERE active_rows = 1) AS tickers_with_one_active_phase,
                       COUNT(*) FILTER (WHERE active_rows > 1) AS tickers_with_multiple_active_phases
                FROM (
                    SELECT stock_code,
                           COUNT(*) FILTER (WHERE phase_end IS NULL) AS active_rows
                    FROM public.phase_history
                    GROUP BY stock_code
                ) per_ticker
            """)
            print("\nTICKER ACTIVE-PHASE DISTRIBUTION:", cur.fetchone())

        print("\nAudit complete. SELECT-only; transaction will be rolled back.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
