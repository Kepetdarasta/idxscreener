"""Read-only full validation of screening_results.volume_ratio.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
No DML/DDL is executed. The transaction is forced read-only and rolled back.
The recomputation follows _process_df(): drop rows missing Close/Volume,
20-row rolling mean with min_periods=5, then latest Volume / rolling mean.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def show(title: str, rows: list[tuple], limit: int = 40) -> None:
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_db:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required", file=sys.stderr)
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

            # Rebuild the latest rolling ratio for each screening row. The source
            # window is limited to 190 calendar days, as in load_ohlcv_from_db().
            cur.execute("""
                WITH screening AS (
                    SELECT stock_code, screen_date, volume_ratio
                    FROM public.screening_results
                ),
                source AS (
                    SELECT s.stock_code, s.screen_date, s.volume_ratio,
                           o.trade_date, o.close_price, o.volume
                    FROM screening s
                    LEFT JOIN public.daily_ohlcv o
                      ON o.stock_code = s.stock_code
                     AND o.trade_date <= s.screen_date
                     AND o.trade_date >= s.screen_date - INTERVAL '190 days'
                     AND o.close_price IS NOT NULL
                     AND o.volume IS NOT NULL
                ),
                ranked AS (
                    SELECT *,
                           COUNT(trade_date) OVER (
                             PARTITION BY stock_code, screen_date
                           ) AS valid_ohlcv_rows,
                           ROW_NUMBER() OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date DESC NULLS LAST
                           ) AS latest_rank,
                           COUNT(volume) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS rolling_rows,
                           AVG(volume::numeric) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS avg_volume_20
                    FROM source
                ),
                latest AS (
                    SELECT stock_code, screen_date, volume_ratio,
                           trade_date AS latest_ohlcv_date,
                           volume AS latest_volume,
                           valid_ohlcv_rows, rolling_rows, avg_volume_20,
                           CASE
                             WHEN trade_date IS NULL OR trade_date < screen_date THEN NULL
                             WHEN rolling_rows < 5 THEN NULL
                             WHEN avg_volume_20 IS NULL OR avg_volume_20 <= 0 THEN NULL
                             ELSE volume::numeric / avg_volume_20
                           END AS recomputed_ratio,
                           CASE
                             WHEN trade_date IS NULL THEN 'NO_VALID_OHLCV'
                             WHEN trade_date < screen_date THEN 'STALE_PRIOR_DAY_OHLCV'
                             WHEN rolling_rows < 5 THEN 'INSUFFICIENT_VALID_ROWS'
                             WHEN avg_volume_20 IS NULL OR avg_volume_20 <= 0 THEN 'ZERO_OR_NULL_AVERAGE_VOLUME'
                             ELSE 'CALCULABLE'
                           END AS calculation_status
                    FROM ranked
                    WHERE latest_rank = 1
                )
                SELECT calculation_status, COUNT(*),
                       COUNT(*) FILTER (WHERE volume_ratio IS NULL),
                       COUNT(*) FILTER (WHERE volume_ratio IS NOT NULL)
                FROM latest
                GROUP BY calculation_status
                ORDER BY calculation_status
            """)
            status_counts = cur.fetchall()

            cur.execute("""
                WITH screening AS (
                    SELECT stock_code, screen_date, volume_ratio
                    FROM public.screening_results
                ),
                source AS (
                    SELECT s.stock_code, s.screen_date, s.volume_ratio,
                           o.trade_date, o.close_price, o.volume
                    FROM screening s
                    LEFT JOIN public.daily_ohlcv o
                      ON o.stock_code = s.stock_code
                     AND o.trade_date <= s.screen_date
                     AND o.trade_date >= s.screen_date - INTERVAL '190 days'
                     AND o.close_price IS NOT NULL
                     AND o.volume IS NOT NULL
                ),
                ranked AS (
                    SELECT *,
                           ROW_NUMBER() OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date DESC NULLS LAST
                           ) AS latest_rank,
                           COUNT(volume) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS rolling_rows,
                           AVG(volume::numeric) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS avg_volume_20
                    FROM source
                ),
                latest AS (
                    SELECT stock_code, screen_date, volume_ratio,
                           trade_date, volume, rolling_rows, avg_volume_20,
                           CASE WHEN trade_date = screen_date AND rolling_rows >= 5 AND avg_volume_20 > 0
                                THEN volume::numeric / avg_volume_20 END AS recomputed_ratio
                    FROM ranked
                    WHERE latest_rank = 1
                )
                SELECT stock_code, screen_date, trade_date, volume,
                       ROUND(avg_volume_20, 2),
                       ROUND(recomputed_ratio, 6), rolling_rows,
                       volume_ratio
                FROM latest
                WHERE volume_ratio IS NULL AND recomputed_ratio IS NOT NULL
                  AND trade_date = screen_date
                ORDER BY screen_date DESC, stock_code
            """)
            calculable_null_rows = cur.fetchall()

            cur.execute("""
                WITH screening AS (
                    SELECT stock_code, screen_date, volume_ratio
                    FROM public.screening_results
                ),
                source AS (
                    SELECT s.stock_code, s.screen_date, s.volume_ratio,
                           o.trade_date, o.close_price, o.volume
                    FROM screening s
                    LEFT JOIN public.daily_ohlcv o
                      ON o.stock_code = s.stock_code
                     AND o.trade_date <= s.screen_date
                     AND o.trade_date >= s.screen_date - INTERVAL '190 days'
                     AND o.close_price IS NOT NULL
                     AND o.volume IS NOT NULL
                ),
                ranked AS (
                    SELECT *,
                           ROW_NUMBER() OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date DESC NULLS LAST
                           ) AS latest_rank,
                           COUNT(volume) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS rolling_rows,
                           AVG(volume::numeric) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS avg_volume_20
                    FROM source
                ),
                latest AS (
                    SELECT stock_code, screen_date, volume_ratio,
                           trade_date, rolling_rows, avg_volume_20,
                           CASE WHEN trade_date = screen_date AND rolling_rows >= 5 AND avg_volume_20 > 0
                                THEN volume::numeric / avg_volume_20 END AS recomputed_ratio
                    FROM ranked
                    WHERE latest_rank = 1
                )
                SELECT screen_date,
                       COUNT(*) AS screening_rows,
                       COUNT(*) FILTER (WHERE recomputed_ratio IS NOT NULL) AS calculable,
                       COUNT(*) FILTER (WHERE recomputed_ratio IS NULL) AS not_calculable
                FROM latest
                GROUP BY screen_date
                ORDER BY screen_date DESC
            """)
            by_date = cur.fetchall()

            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
                       COUNT(o.trade_date) FILTER (
                         WHERE o.close_price IS NOT NULL AND o.volume IS NOT NULL
                       ) AS valid_ohlcv_rows,
                       MAX(o.trade_date) AS latest_ohlcv_date
                FROM public.screening_results sr
                LEFT JOIN public.daily_ohlcv o
                  ON o.stock_code = sr.stock_code
                 AND o.trade_date <= sr.screen_date
                 AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
                 AND o.close_price IS NOT NULL
                 AND o.volume IS NOT NULL
                WHERE sr.volume_ratio IS NULL
                GROUP BY sr.stock_code, sr.screen_date, sr.volume_ratio
                HAVING COUNT(o.trade_date) FILTER (
                    WHERE o.close_price IS NOT NULL AND o.volume IS NOT NULL
                ) < 5
                ORDER BY sr.screen_date DESC, sr.stock_code
                LIMIT 40
            """)
            insufficient_samples = cur.fetchall()

        show("CALCULATION STATUS TOTALS", status_counts)
        print(f"\nNULL screening rows with computable ratio: {len(calculable_null_rows)}")
        show("ALL NULL ROWS WITH RECOMPUTABLE RATIO (first 40)", calculable_null_rows, 40)
        show("VOLUME RATIO CALCULABILITY BY SCREEN DATE", by_date, 100)
        show("SAMPLES WITH INSUFFICIENT VALID OHLCV", insufficient_samples, 40)
        print("\nAudit complete. SELECT-only; no INSERT, UPDATE, DELETE, DDL, or data COMMIT.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
