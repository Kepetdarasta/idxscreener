"""Read-only targeted diagnostic for phase history gaps and volume_ratio.

STAGING ONLY. Uses STAGING_DATABASE_URL / STAGING_DATABASE_NAME.
PostgreSQL transaction is read-only; all statements are SELECT-only.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def show(title: str, rows: list[tuple], limit: int = 60) -> None:
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows[:limit]:
        print("  ", row)
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} rows omitted")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db, ro = cur.fetchone()
            if db != expected or ro != "on":
                print(f"ABORT: database={db!r}, expected={expected!r}, read_only={ro!r}", file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={ro}")

            # Correct half-open interval semantics: [phase_start, phase_end).
            cur.execute("""
                WITH matches AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                           COUNT(ph.id)::int AS covering_count,
                           ARRAY_AGG(ph.phase ORDER BY ph.phase_start, ph.id)
                             FILTER (WHERE ph.id IS NOT NULL) AS covering_phases
                    FROM public.screening_results sr
                    LEFT JOIN public.phase_history ph
                      ON ph.stock_code = sr.stock_code
                     AND ph.phase_start <= sr.screen_date
                     AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                    WHERE sr.phase IS NOT NULL
                    GROUP BY sr.stock_code, sr.screen_date, sr.phase
                )
                SELECT CASE
                         WHEN covering_count = 0 THEN 'NO_COVERING_HISTORY'
                         WHEN covering_count > 1 THEN 'MULTIPLE_COVERING_ROWS'
                         WHEN covering_phases[1] IS DISTINCT FROM screening_phase THEN 'PHASE_NAME_MISMATCH'
                         ELSE 'MATCH'
                       END AS diagnosis,
                       COUNT(*)
                FROM matches
                GROUP BY diagnosis
                ORDER BY diagnosis
            """)
            correct_totals = cur.fetchall()

            # For every row without a covering interval, show nearest previous and next records.
            cur.execute("""
                WITH gaps AS (
                    SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase
                    FROM public.screening_results sr
                    WHERE sr.phase IS NOT NULL
                      AND NOT EXISTS (
                        SELECT 1 FROM public.phase_history ph
                        WHERE ph.stock_code = sr.stock_code
                          AND ph.phase_start <= sr.screen_date
                          AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                      )
                )
                SELECT g.stock_code, g.screen_date, g.screening_phase,
                       prev.phase AS previous_phase, prev.phase_start AS previous_start,
                       prev.phase_end AS previous_end,
                       nxt.phase AS next_phase, nxt.phase_start AS next_start,
                       nxt.phase_end AS next_end
                FROM gaps g
                LEFT JOIN LATERAL (
                    SELECT phase, phase_start, phase_end
                    FROM public.phase_history
                    WHERE stock_code = g.stock_code
                      AND phase_start <= g.screen_date
                    ORDER BY phase_start DESC, id DESC
                    LIMIT 1
                ) prev ON TRUE
                LEFT JOIN LATERAL (
                    SELECT phase, phase_start, phase_end
                    FROM public.phase_history
                    WHERE stock_code = g.stock_code
                      AND phase_start > g.screen_date
                    ORDER BY phase_start, id
                    LIMIT 1
                ) nxt ON TRUE
                ORDER BY g.screen_date DESC, g.stock_code
            """)
            gaps = cur.fetchall()

            # True name mismatches under half-open intervals, with exact covering history.
            cur.execute("""
                SELECT sr.stock_code, sr.screen_date, sr.phase AS screening_phase,
                       ph.phase AS history_phase, ph.phase_start, ph.phase_end, ph.id
                FROM public.screening_results sr
                JOIN public.phase_history ph
                  ON ph.stock_code = sr.stock_code
                 AND ph.phase_start <= sr.screen_date
                 AND (ph.phase_end IS NULL OR ph.phase_end > sr.screen_date)
                WHERE sr.phase IS NOT NULL
                  AND ph.phase IS DISTINCT FROM sr.phase
                ORDER BY sr.screen_date DESC, sr.stock_code
            """)
            phase_mismatches = cur.fetchall()

            # Recompute volume ratio directly from persisted OHLCV using the same
            # 20-row rolling mean and min_periods=5 rule as _process_df.
            cur.execute("""
                WITH ranked AS (
                    SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
                           o.trade_date, o.volume,
                           ROW_NUMBER() OVER (
                             PARTITION BY sr.stock_code, sr.screen_date
                             ORDER BY o.trade_date DESC
                           ) AS rn
                    FROM public.screening_results sr
                    JOIN public.daily_ohlcv o
                      ON o.stock_code = sr.stock_code
                     AND o.trade_date <= sr.screen_date
                     AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
                    WHERE sr.volume_ratio IS NULL
                ),
                recent AS (
                    SELECT stock_code, screen_date, volume,
                           AVG(volume::numeric) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS avg_volume_20,
                           COUNT(*) OVER (
                             PARTITION BY stock_code, screen_date
                             ORDER BY trade_date
                             ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
                           ) AS rows_in_window,
                           trade_date, rn
                    FROM ranked
                )
                SELECT stock_code, screen_date, trade_date, volume,
                       ROUND(avg_volume_20, 2),
                       CASE WHEN avg_volume_20 > 0
                            THEN ROUND(volume::numeric / avg_volume_20, 4)
                            ELSE NULL END AS recomputed_vol_ratio,
                       rows_in_window
                FROM recent
                WHERE rn = 1
                ORDER BY screen_date DESC, stock_code
                LIMIT 40
            """)
            volume_samples = cur.fetchall()

            cur.execute("""
                WITH latest AS (
                    SELECT DISTINCT ON (stock_code, screen_date)
                           stock_code, screen_date, volume_ratio
                    FROM screening_results
                    ORDER BY stock_code, screen_date
                )
                SELECT COUNT(*) AS rows_with_null_volume_ratio,
                       COUNT(*) FILTER (WHERE EXISTS (
                         SELECT 1 FROM daily_ohlcv o
                         WHERE o.stock_code = latest.stock_code
                           AND o.trade_date = latest.screen_date
                       )) AS has_same_day_ohlcv
                FROM latest
                WHERE volume_ratio IS NULL
            """)
            null_summary = cur.fetchone()

        show("CORRECTED PHASE CLASSIFICATION (half-open intervals)", correct_totals)
        show("NO-COVERING-HISTORY: NEAREST PREVIOUS/NEXT PHASE", gaps, 100)
        show("TRUE PHASE NAME MISMATCHES", phase_mismatches, 100)
        print(f"\nNULL VOLUME_RATIO SUMMARY (null rows, with same-day OHLCV): {null_summary}")
        show("RECOMPUTED VOLUME_RATIO SAMPLES FROM DAILY_OHLCV", volume_samples, 40)
        print("\nSelesai: SELECT-only, tidak ada perubahan data atau schema.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
