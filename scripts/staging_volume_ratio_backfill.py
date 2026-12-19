"""Guarded, staging-only backfill for screening_results.volume_ratio.

Mirrors src/data_fetcher/yfinance_fetcher.py::_process_df:
drop rows with null Close/Volume, then Volume / rolling(20, min_periods=5).mean().
Only same-screen-date latest OHLCV rows are eligible.

This script does NOT run ETL. It commits only with both explicit confirmation
flags and only when the current candidate count equals the approved count.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def calculate_candidates(cur) -> tuple[list[tuple], dict[str, int], int]:
    cur.execute("""
        SELECT sr.stock_code, sr.screen_date, sr.volume_ratio,
               o.trade_date, o.close_price, o.volume
        FROM public.screening_results sr
        LEFT JOIN public.daily_ohlcv o
          ON o.stock_code = sr.stock_code
         AND o.trade_date <= sr.screen_date
         AND o.trade_date >= sr.screen_date - INTERVAL '190 days'
         AND o.close_price IS NOT NULL
         AND o.volume IS NOT NULL
        WHERE sr.volume_ratio IS NULL
        ORDER BY sr.stock_code, sr.screen_date, o.trade_date
    """)
    rows = cur.fetchall()
    if not rows:
        return [], {}, 0

    raw = pd.DataFrame(
        rows,
        columns=["stock_code", "screen_date", "old_ratio",
                 "trade_date", "close_price", "volume"],
    )
    groups = raw[["stock_code", "screen_date"]].drop_duplicates()
    candidates: list[tuple] = []
    counts: dict[str, int] = {}

    for (ticker, screen_date), group in raw.groupby(
        ["stock_code", "screen_date"], sort=True
    ):
        valid = group.dropna(subset=["trade_date", "close_price", "volume"]).copy()
        valid = valid.sort_values("trade_date")
        if valid.empty:
            status = "NO_VALID_OHLCV"
        else:
            latest = valid.iloc[-1]
            if latest["trade_date"] != screen_date:
                status = "STALE_PRIOR_DAY_OHLCV"
            else:
                volumes = pd.to_numeric(valid["volume"], errors="coerce")
                avg20 = volumes.rolling(window=20, min_periods=5).mean().iloc[-1]
                current_volume = float(latest["volume"])
                if pd.isna(avg20) or float(avg20) <= 0:
                    status = "INVALID_ROLLING_AVERAGE"
                else:
                    ratio = current_volume / float(avg20)
                    # Pass the full-precision ratio; PostgreSQL NUMERIC(8,2) applies the same
                    # destination-column rounding used by the regular ETL write.
                    candidates.append((ticker, screen_date, ratio))
                    status = "CALCULABLE"
        counts[status] = counts.get(status, 0) + 1

    return candidates, counts, len(groups)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill NULL volume_ratio values on staging only."
    )
    parser.add_argument(
        "--confirm-permanent-write", action="store_true",
        help="Explicitly authorize permanent staging database updates.",
    )
    parser.add_argument(
        "--expected-candidates", type=int, required=True,
        help="Approved candidate count; must equal the live count (currently 773).",
    )
    args = parser.parse_args()

    if not args.confirm_permanent_write:
        parser.error("pass --confirm-permanent-write to authorize permanent staging updates")
    if args.expected_candidates != 773:
        parser.error("approved --expected-candidates must be exactly 773")

    staging_url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not staging_url or not expected_db:
        print(
            "ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME. "
            "DATABASE_URL is deliberately not used.",
            file=sys.stderr,
        )
        return 2

    conn = psycopg2.connect(staging_url)
    try:
        conn.set_session(readonly=False, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT current_database(),
                       current_setting('transaction_read_only')
            """)
            actual_db, read_only = cur.fetchone()
            if actual_db != expected_db or read_only != "off":
                raise RuntimeError(
                    f"STAGING GUARD FAILED: database={actual_db!r}, "
                    f"expected={expected_db!r}, transaction_read_only={read_only!r}"
                )
            print(f"STAGING VERIFIED: {actual_db}; transaction_read_only=off")

            candidates, statuses, null_total = calculate_candidates(cur)
            print(f"NULL screening rows: {null_total}")
            print(f"Candidate statuses: {statuses}")
            print(f"Calculated candidates: {len(candidates)}")

            if null_total != 778:
                raise RuntimeError(
                    f"ABORT: expected 778 NULL rows before backfill, found {null_total}"
                )
            if len(candidates) != args.expected_candidates:
                raise RuntimeError(
                    f"ABORT: approved {args.expected_candidates} candidates, "
                    f"but live count is {len(candidates)}"
                )
            if statuses.get("STALE_PRIOR_DAY_OHLCV", 0) != 5:
                raise RuntimeError(
                    "ABORT: expected exactly 5 stale prior-day rows; "
                    f"found {statuses.get('STALE_PRIOR_DAY_OHLCV', 0)}"
                )
            if set(statuses) - {"CALCULABLE", "STALE_PRIOR_DAY_OHLCV"}:
                raise RuntimeError(f"ABORT: unexpected candidate statuses: {statuses}")

            print("Pre-write checks passed. Updating only still-NULL rows...")
            execute_values(
                cur,
                """
                UPDATE public.screening_results AS sr
                   SET volume_ratio = v.volume_ratio
                  FROM (VALUES %s) AS v(stock_code, screen_date, volume_ratio)
                 WHERE sr.stock_code = v.stock_code
                   AND sr.screen_date = v.screen_date
                   AND sr.volume_ratio IS NULL
                """,
                candidates,
                page_size=len(candidates),  # single statement so cursor.rowcount covers every candidate
            )
            updated = cur.rowcount
            if updated != args.expected_candidates:
                raise RuntimeError(
                    f"ABORT: UPDATE affected {updated} rows; "
                    f"expected {args.expected_candidates}"
                )

            cur.execute("""
                SELECT COUNT(*)
                FROM public.screening_results
                WHERE volume_ratio IS NULL
            """)
            remaining_null = cur.fetchone()[0]
            cur.execute("""
                SELECT COUNT(*)
                FROM public.screening_results sr
                JOIN public.daily_ohlcv o
                  ON o.stock_code = sr.stock_code
                 AND o.trade_date = sr.screen_date
                WHERE sr.volume_ratio IS NOT NULL
                  AND sr.screen_date IS NOT NULL
            """)
            nonnull_with_same_day_ohlcv = cur.fetchone()[0]

            if remaining_null != 5:
                raise RuntimeError(
                    f"ABORT: expected 5 NULL rows remaining, found {remaining_null}"
                )

            print(f"Rows updated: {updated}")
            print(f"NULL rows remaining: {remaining_null}")
            print(f"Non-NULL screening rows with same-day OHLCV: {nonnull_with_same_day_ohlcv}")
            print("All post-write checks passed. Committing staging backfill...")
            conn.commit()
            print("COMMIT SUCCESS: 773 staging rows updated; 5 stale rows remain NULL.")
            return 0
    except Exception as exc:
        conn.rollback()
        print(f"ROLLBACK: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
