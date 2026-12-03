"""Read-only integrity audit for phase_history on the explicitly named staging DB.

This script executes SELECT statements only. It never changes schema or data.
It deliberately ignores DATABASE_URL and requires STAGING_DATABASE_URL plus
STAGING_DATABASE_NAME to prevent accidental production access.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _print_rows(title: str, rows: list[tuple], limit: int = 50) -> None:
    print(f"\n{title}: {len(rows)}")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} baris lainnya tidak ditampilkan")


def main() -> int:
    staging_url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not staging_url or not expected_db:
        print(
            "ERROR: set STAGING_DATABASE_URL dan STAGING_DATABASE_NAME. "
            "DATABASE_URL sengaja tidak digunakan.",
            file=sys.stderr,
        )
        return 2

    conn = psycopg2.connect(staging_url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_setting('transaction_read_only')"
            )
            actual_db, read_only = cur.fetchone()
            if actual_db != expected_db:
                print(
                    f"ERROR: database aktual {actual_db!r} tidak cocok dengan "
                    f"STAGING_DATABASE_NAME {expected_db!r}; audit dibatalkan.",
                    file=sys.stderr,
                )
                return 2
            if read_only != "on":
                print(
                    "ERROR: koneksi tidak berada dalam mode read-only; audit dibatalkan.",
                    file=sys.stderr,
                )
                return 2

            print(
                f"STAGING DATABASE VERIFIED: {actual_db}; "
                f"transaction_read_only={read_only}"
            )

            cur.execute("""
                SELECT stock_code, COUNT(*) AS active_rows,
                       ARRAY_AGG(id ORDER BY phase_start, id) AS phase_ids
                FROM public.phase_history
                WHERE phase_end IS NULL
                GROUP BY stock_code
                HAVING COUNT(*) > 1
                ORDER BY active_rows DESC, stock_code
            """)
            duplicate_active = cur.fetchall()

            cur.execute("""
                SELECT a.stock_code,
                       a.id AS earlier_id, a.phase AS earlier_phase,
                       a.phase_start AS earlier_start, a.phase_end AS earlier_end,
                       b.id AS later_id, b.phase AS later_phase,
                       b.phase_start AS later_start, b.phase_end AS later_end
                FROM public.phase_history a
                JOIN public.phase_history b
                  ON b.stock_code = a.stock_code
                 AND (a.phase_start, a.id) < (b.phase_start, b.id)
                 AND (a.phase_end IS NULL OR a.phase_end > b.phase_start)
                ORDER BY a.stock_code, a.phase_start, b.phase_start
            """)
            overlaps = cur.fetchall()

            cur.execute("""
                SELECT id, stock_code, phase, phase_start, phase_end
                FROM public.phase_history
                WHERE phase_end < phase_start
                ORDER BY stock_code, phase_start, id
            """)
            invalid_dates = cur.fetchall()

            cur.execute("""
                SELECT COUNT(*), COUNT(*) FILTER (WHERE phase_end IS NULL)
                FROM public.phase_history
            """)
            total_rows, active_rows = cur.fetchone()

        _print_rows("DUPLIKASI FASE AKTIF PER SAHAM", duplicate_active)
        _print_rows("INTERVAL FASE TUMPANG TINDIH", overlaps)
        _print_rows("TANGGAL FASE TIDAK VALID (phase_end < phase_start)", invalid_dates)
        print(f"\nRINGKASAN: total_rows={total_rows}, active_rows={active_rows}")
        print("Audit selesai. Tidak ada INSERT, UPDATE, DELETE, DDL, atau COMMIT data.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
