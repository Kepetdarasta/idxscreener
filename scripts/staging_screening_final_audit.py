"""Final read-only audit for screening_results after volume_ratio backfill.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
Forces a read-only transaction and always rolls it back. No DML or DDL.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def report(title: str, rows: list[tuple], limit: int = 30) -> None:
    print(f"\n{title}: {len(rows)}")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_db:
        print("ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME; DATABASE_URL is not used.", file=sys.stderr)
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
                       COUNT(*) FILTER (WHERE volume_ratio IS NULL) AS null_rows,
                       COUNT(*) FILTER (WHERE volume_ratio IS NOT NULL) AS populated_rows,
                       COUNT(*) FILTER (WHERE volume_ratio <= 0) AS non_positive_rows,
                       COUNT(*) FILTER (WHERE volume_ratio < 0) AS negative_rows
                FROM public.screening_results
            """)
            totals = cur.fetchone()
            print("\nVOLUME_RATIO TOTALS (total, null, populated, non_positive, negative):", totals)

            cur.execute("""
                SELECT stock_code, screen_date, COUNT(*) AS duplicate_count
                FROM public.screening_results
                GROUP BY stock_code, screen_date
                HAVING COUNT(*) > 1
                ORDER BY duplicate_count DESC, stock_code, screen_date
            """)
            duplicates = cur.fetchall()
            report("DUPLICATE (stock_code, screen_date) KEYS", duplicates)

            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
                       MAX(o.trade_date) AS latest_valid_ohlcv_date,
                       COUNT(o.trade_date) AS valid_ohlcv_rows
                FROM public.screening_results sr
                LEFT JOIN public.daily_ohlcv o
                  ON o.stock_code = sr.stock_code
                 AND o.trade_date <= sr.screen_date
                 AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
                 AND o.close_price IS NOT NULL
                 AND o.volume IS NOT NULL
                WHERE sr.volume_ratio IS NULL
                GROUP BY sr.stock_code, sr.screen_date, sr.volume_ratio
                ORDER BY sr.screen_date DESC, sr.stock_code
            """)
            null_detail = cur.fetchall()
            report("REMAINING NULL ROWS (expected 5 stale rows)", null_detail, 100)

            cur.execute("""
                WITH source AS (
                    SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
                           o.trade_date, o.volume,
                           ROW_NUMBER() OVER (
                             PARTITION BY sr.stock_code, sr.screen_date
                             ORDER BY o.trade_date DESC NULLS LAST
                           ) AS latest_rank,
                           COUNT(o.volume) OVER (
                             PARTITION BY sr.stock_code, sr.screen_date
                             ORDER BY o.trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS rolling_rows,
                           AVG(o.volume::numeric) OVER (
                             PARTITION BY sr.stock_code, sr.screen_date
                             ORDER BY o.trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS avg_volume_20
                    FROM public.screening_results sr
                    LEFT JOIN public.daily_ohlcv o
                      ON o.stock_code = sr.stock_code
                     AND o.trade_date <= sr.screen_date
                     AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
                     AND o.close_price IS NOT NULL
                     AND o.volume IS NOT NULL
                ),
                latest AS (
                    SELECT *,
                           CASE
                             WHEN trade_date = screen_date
                              AND rolling_rows >= 5
                              AND avg_volume_20 > 0
                             THEN ROUND(volume::numeric / avg_volume_20, 2)
                             ELSE NULL
                           END AS expected_ratio
                    FROM source
                    WHERE latest_rank = 1
                )
                SELECT stock_code, screen_date, volume_ratio, expected_ratio,
                       trade_date AS latest_ohlcv_date, rolling_rows
                FROM latest
                WHERE volume_ratio IS NOT NULL
                  AND expected_ratio IS NOT NULL
                  AND volume_ratio IS DISTINCT FROM expected_ratio
                ORDER BY screen_date DESC, stock_code
            """)
            ratio_mismatches = cur.fetchall()
            report("POPULATED RATIOS THAT DIFFER FROM RECOMPUTATION (rounded to NUMERIC(8,2))", ratio_mismatches)

            cur.execute("""
                SELECT COUNT(*) AS populated_with_same_day_ohlcv
                FROM public.screening_results sr
                JOIN public.daily_ohlcv o
                  ON o.stock_code = sr.stock_code
                 AND o.trade_date = sr.screen_date
                WHERE sr.volume_ratio IS NOT NULL
            """)
            same_day_count = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*) AS populated_without_same_day_ohlcv
                FROM public.screening_results sr
                WHERE sr.volume_ratio IS NOT NULL
                  AND NOT EXISTS (
                    SELECT 1 FROM public.daily_ohlcv o
                    WHERE o.stock_code = sr.stock_code
                      AND o.trade_date = sr.screen_date
                  )
            """)
            without_same_day = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*) AS orphan_screening_rows
                FROM public.screening_results sr
                LEFT JOIN public.stocks s ON s.stock_code = sr.stock_code
                WHERE s.stock_code IS NULL
            """)
            orphan_rows = cur.fetchone()[0]

        print("\nSAME-DAY OHLCV COUNTS:")
        print("  populated volume_ratio with same-day OHLCV:", same_day_count)
        print("  populated volume_ratio without same-day OHLCV:", without_same_day)
        print("  orphan screening stock references:", orphan_rows)

        checks = {
            "total screening rows unchanged/expected": totals[0] == 778,
            "exactly five NULL values remain": totals[1] == 5,
            "exactly 773 values populated": totals[2] == 773,
            "no non-positive ratios": totals[3] == 0,
            "no duplicate screening keys": len(duplicates) == 0,
            "five remaining NULLs are prior-day/stale": len(null_detail) == 5 and all(
                row[3] is not None and row[3] < row[1] for row in null_detail
            ),
            "no populated ratios without same-day OHLCV": without_same_day == 0,
            "no populated ratio recomputation mismatches": len(ratio_mismatches) == 0,
            "no orphan stock references": orphan_rows == 0,
        }
        print("\nFINAL CHECKS:")
        for label, passed in checks.items():
            print(f"  {'PASS' if passed else 'FAIL'}: {label}")
        print("\nAudit complete. SELECT-only; transaction will be rolled back.")
        return 0 if all(checks.values()) else 1
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
