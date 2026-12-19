"""Read-only consistency audit for screening_results and phase_history.

STAGING ONLY: requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
The PostgreSQL transaction is forced read-only. No DML or DDL is executed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def print_rows(title: str, rows: list[tuple], limit: int = 40) -> None:
    print(f"\n{title}: {len(rows)}")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} baris lain tidak ditampilkan")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_db:
        print("ERROR: STAGING_DATABASE_URL dan STAGING_DATABASE_NAME wajib diatur.", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_setting('transaction_read_only')"
            )
            actual_db, read_only = cur.fetchone()
            if actual_db != expected_db or read_only != "on":
                print(
                    f"ERROR: database={actual_db!r}, expected={expected_db!r}, "
                    f"read_only={read_only!r}; audit dibatalkan.",
                    file=sys.stderr,
                )
                return 2
            print(f"STAGING VERIFIED: {actual_db}; transaction_read_only={read_only}")

            # Confirm expected columns exist before running data checks.
            cur.execute("""
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name IN ('screening_results', 'phase_history')
                  AND column_name IN (
                    'stock_code', 'screen_date', 'phase', 'phase_start', 'phase_end',
                    'close_price', 'volume_ratio', 'signal_type'
                  )
                ORDER BY table_name, ordinal_position
            """)
            columns = cur.fetchall()
            print_rows("KOLOM TERKAIT YANG TERSEDIA", columns)

            cur.execute("""
                SELECT COUNT(*) AS total_screening,
                       COUNT(*) FILTER (WHERE phase IS NULL) AS null_phase,
                       COUNT(*) FILTER (WHERE phase NOT IN
                         ('accumulation', 'markup', 'distribution', 'markdown', 'unknown'))
                         AS invalid_phase
                FROM public.screening_results
            """)
            screening_summary = cur.fetchone()

            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.phase,
                       COUNT(ph.id) AS matching_phase_rows,
                       ARRAY_AGG(ph.phase) FILTER (WHERE ph.id IS NOT NULL) AS history_phases
                FROM public.screening_results sr
                LEFT JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                WHERE sr.phase IS NOT NULL
                GROUP BY sr.stock_code, sr.screen_date, sr.phase
                HAVING COUNT(ph.id) <> 1
                    OR BOOL_OR(ph.phase IS DISTINCT FROM sr.phase)
                ORDER BY sr.screen_date DESC, sr.stock_code
            """)
            phase_mismatches = cur.fetchall()

            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.phase,
                       ph.id, ph.phase, ph.phase_start, ph.phase_end
                FROM public.screening_results sr
                JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                WHERE sr.phase IS NOT NULL
                  AND ph.phase IS DISTINCT FROM sr.phase
                ORDER BY sr.screen_date DESC, sr.stock_code
            """)
            mismatched_phase_names = cur.fetchall()

            cur.execute("""
                SELECT COUNT(*) AS total_screening,
                       COUNT(*) FILTER (WHERE volume_ratio IS NOT NULL) AS with_volume_ratio,
                       COUNT(*) FILTER (WHERE volume_ratio IS NULL) AS null_volume_ratio
                FROM public.screening_results
            """)
            volume_summary = cur.fetchone()

            cur.execute("""
                SELECT COUNT(*) AS screening_rows_without_stock
                FROM public.screening_results sr
                LEFT JOIN public.stocks s ON s.stock_code = sr.stock_code
                WHERE s.stock_code IS NULL
            """)
            orphan_screening = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*) AS phase_rows_without_stock
                FROM public.phase_history ph
                LEFT JOIN public.stocks s ON s.stock_code = ph.stock_code
                WHERE s.stock_code IS NULL
            """)
            orphan_phase = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*) AS duplicate_screening_keys
                FROM (
                    SELECT stock_code, screen_date
                    FROM public.screening_results
                    GROUP BY stock_code, screen_date
                    HAVING COUNT(*) > 1
                ) d
            """)
            duplicate_screening_keys = cur.fetchone()[0]

        print(f"\nSCREENING SUMMARY: total={screening_summary[0]}, null_phase={screening_summary[1]}, invalid_phase={screening_summary[2]}")
        print(f"VOLUME RATIO SUMMARY: total={volume_summary[0]}, populated={volume_summary[1]}, null={volume_summary[2]}")
        print(f"ORPHAN SCREENING STOCK REFERENCES: {orphan_screening}")
        print(f"ORPHAN PHASE HISTORY STOCK REFERENCES: {orphan_phase}")
        print(f"DUPLICATE SCREENING (stock_code, screen_date) KEYS: {duplicate_screening_keys}")
        print_rows("SCREENING ↔ PHASE HISTORY MISMATCHES", phase_mismatches)
        print_rows("DETAIL PHASE NAME MISMATCHES", mismatched_phase_names)
        print("\nAudit selesai. Hanya SELECT; tidak ada perubahan database.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
