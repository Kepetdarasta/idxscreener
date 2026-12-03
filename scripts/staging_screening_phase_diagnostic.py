"""Read-only deep diagnostic for screening_results vs phase_history.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
All SQL runs in a PostgreSQL read-only transaction. No writes are performed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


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
        print("ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db_name, read_only = cur.fetchone()
            if db_name != expected_db or read_only != "on":
                print(f"ABORT: db={db_name!r}, expected={expected_db!r}, read_only={read_only!r}", file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: {db_name}; transaction_read_only={read_only}")

            # Treat phase_end as inclusive first: update_phase_history closes the old
            # phase on the transition date and starts the new phase on that same date.
            cur.execute("""
                WITH per_screen AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase,
                           h.match_count, h.phases,
                           CASE
                             WHEN h.match_count = 0 THEN 'NO_COVERING_HISTORY'
                             WHEN h.match_count > 1 THEN 'MULTIPLE_COVERING_ROWS'
                             WHEN h.phases[1] IS DISTINCT FROM sr.phase THEN 'PHASE_NAME_MISMATCH'
                             ELSE 'MATCH'
                           END AS diagnosis
                    FROM public.screening_results sr
                    CROSS JOIN LATERAL (
                        SELECT COUNT(*)::int AS match_count,
                               ARRAY_AGG(ph.phase ORDER BY ph.phase_start, ph.id) AS phases
                        FROM public.phase_history ph
                        WHERE ph.stock_code = sr.stock_code
                          AND ph.phase_start <= sr.screen_date
                          AND (ph.phase_end IS NULL OR ph.phase_end >= sr.screen_date)
                    ) h
                    WHERE sr.phase IS NOT NULL
                )
                SELECT screen_date, diagnosis, COUNT(*)
                FROM per_screen
                GROUP BY screen_date, diagnosis
                ORDER BY screen_date DESC, diagnosis
            """)
            by_date = cur.fetchall()

            cur.execute("""
                WITH per_screen AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase,
                           h.match_count, h.phases,
                           CASE
                             WHEN h.match_count = 0 THEN 'NO_COVERING_HISTORY'
                             WHEN h.match_count > 1 THEN 'MULTIPLE_COVERING_ROWS'
                             WHEN h.phases[1] IS DISTINCT FROM sr.phase THEN 'PHASE_NAME_MISMATCH'
                             ELSE 'MATCH'
                           END AS diagnosis
                    FROM public.screening_results sr
                    CROSS JOIN LATERAL (
                        SELECT COUNT(*)::int AS match_count,
                               ARRAY_AGG(ph.phase ORDER BY ph.phase_start, ph.id) AS phases
                        FROM public.phase_history ph
                        WHERE ph.stock_code = sr.stock_code
                          AND ph.phase_start <= sr.screen_date
                          AND (ph.phase_end IS NULL OR ph.phase_end >= sr.screen_date)
                    ) h
                    WHERE sr.phase IS NOT NULL
                )
                SELECT diagnosis, COUNT(*)
                FROM per_screen
                GROUP BY diagnosis
                ORDER BY diagnosis
            """)
            totals = cur.fetchall()

            # Compare inclusive vs exclusive end-date interpretations. This is
            # diagnostic only; it does not alter the production business rule.
            cur.execute("""
                SELECT
                  COUNT(*) FILTER (WHERE EXISTS (
                    SELECT 1 FROM public.phase_history ph
                    WHERE ph.stock_code = sr.stock_code
                      AND ph.phase_start <= sr.screen_date
                      AND (ph.phase_end IS NULL OR ph.phase_end >= sr.screen_date)
                  )) AS inclusive_has_history,
                  COUNT(*) FILTER (WHERE EXISTS (
                    SELECT 1 FROM public.phase_history ph
                    WHERE ph.stock_code = sr.stock_code
                      AND ph.phase_start <= sr.screen_date
                      AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                  )) AS exclusive_has_history,
                  COUNT(*) AS screening_rows
                FROM public.screening_results sr
                WHERE sr.phase IS NOT NULL
            """)
            boundary_counts = cur.fetchone()

            # Show concrete records and the full phase timeline for each affected ticker.
            cur.execute("""
                WITH per_screen AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase,
                           h.match_count, h.phases,
                           CASE
                             WHEN h.match_count = 0 THEN 'NO_COVERING_HISTORY'
                             WHEN h.match_count > 1 THEN 'MULTIPLE_COVERING_ROWS'
                             WHEN h.phases[1] IS DISTINCT FROM sr.phase THEN 'PHASE_NAME_MISMATCH'
                             ELSE 'MATCH'
                           END AS diagnosis
                    FROM public.screening_results sr
                    CROSS JOIN LATERAL (
                        SELECT COUNT(*)::int AS match_count,
                               ARRAY_AGG(ph.phase ORDER BY ph.phase_start, ph.id) AS phases
                        FROM public.phase_history ph
                        WHERE ph.stock_code = sr.stock_code
                          AND ph.phase_start <= sr.screen_date
                          AND (ph.phase_end IS NULL OR ph.phase_end >= sr.screen_date)
                    ) h
                    WHERE sr.phase IS NOT NULL
                )
                SELECT p.stock_code, p.screen_date, p.phase AS screening_phase,
                       p.diagnosis, ph.phase AS history_phase,
                       ph.phase_start, ph.phase_end, ph.id
                FROM per_screen p
                LEFT JOIN public.phase_history ph
                  ON ph.stock_code = p.stock_code
                WHERE p.diagnosis <> 'MATCH'
                  AND (ph.phase_start <= p.screen_date OR ph.phase_start IS NULL)
                ORDER BY p.screen_date DESC, p.stock_code, ph.phase_start
            """)
            details = cur.fetchall()

            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
                       COUNT(o.trade_date) AS ohlcv_rows,
                       MAX(o.trade_date) AS latest_ohlcv_date
                FROM public.screening_results sr
                LEFT JOIN public.daily_ohlcv o
                  ON o.stock_code = sr.stock_code
                 AND o.trade_date <= sr.screen_date
                 AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
                WHERE sr.volume_ratio IS NULL
                GROUP BY sr.stock_code, sr.screen_date, sr.volume_ratio
                ORDER BY sr.screen_date DESC, sr.stock_code
                LIMIT 30
            """)
            null_volume_samples = cur.fetchall()

        show("DIAGNOSIS TOTALS (phase_end inclusive)", totals)
        print(f"\nBOUNDARY CHECK (inclusive_has_history, exclusive_has_history, screening_rows): {boundary_counts}")
        show("DIAGNOSIS BY SCREEN DATE", by_date, limit=100)
        show("MISMATCH TIMELINE DETAILS (screening + all prior history rows)", details, limit=100)
        show("SAMPLE NULL VOLUME_RATIO WITH OHLCV AVAILABILITY", null_volume_samples, limit=30)
        print("\nAudit selesai. SELECT-only; tidak ada INSERT, UPDATE, DELETE, DDL, atau COMMIT data.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
