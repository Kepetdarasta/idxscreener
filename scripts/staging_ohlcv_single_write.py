"""One-row, explicitly confirmed permanent OHLCV write to staging.

Safety:
- Uses STAGING_DATABASE_URL only; never falls back to DATABASE_URL.
- Verifies current_database() against STAGING_DATABASE_NAME.
- Refuses to run if the BBCA/date row already exists (no overwrite).
- Requires --confirm-permanent-write.
- Writes exactly one ticker/date through the production OHLCV ingestion function.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

import psycopg2

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl_pipeline import fetch_and_save_ohlcv


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Permanently write one BBCA OHLCV row to staging."
    )
    parser.add_argument("--date", required=True, help="Trading date YYYY-MM-DD")
    parser.add_argument(
        "--confirm-permanent-write",
        action="store_true",
        help="Explicitly authorize one permanent BBCA OHLCV write to staging.",
    )
    args = parser.parse_args()

    if not args.confirm_permanent_write:
        parser.error("pass --confirm-permanent-write to authorize the staging write")

    staging_url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not staging_url or not expected_db:
        print(
            "ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME; "
            "DATABASE_URL is deliberately not used.",
            file=sys.stderr,
        )
        return 2

    try:
        trade_date = date.fromisoformat(args.date)
    except ValueError:
        parser.error("--date must use YYYY-MM-DD")

    conn = psycopg2.connect(staging_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            actual_db = cur.fetchone()[0]
        if actual_db != expected_db:
            print(
                f"ERROR: connected database {actual_db!r} does not match "
                f"STAGING_DATABASE_NAME {expected_db!r}; refusing to continue.",
                file=sys.stderr,
            )
            return 2

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM public.daily_ohlcv
                WHERE stock_code = %s AND trade_date = %s
                """,
                ("BBCA", trade_date),
            )
            if cur.fetchone() is not None:
                print(
                    f"REFUSED: BBCA {trade_date} already exists in staging. "
                    "No row was changed. Inspect it before deciding whether "
                    "a separately approved refresh is needed."
                )
                return 3

            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            before_count = cur.fetchone()[0]

        saved, rejected, tickers = fetch_and_save_ohlcv(
            conn, ["BBCA"], trade_date
        )
        if saved != 1 or rejected != 0 or tickers != ["BBCA"]:
            print(
                f"FAIL: saved={saved}, rejected={rejected}, tickers={tickers}. "
                "Inspect database state before retrying."
            )
            return 1

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT frequency, volume_unit, value_source, source_name, ingested_at
                FROM public.daily_ohlcv
                WHERE stock_code = %s AND trade_date = %s
                """,
                ("BBCA", trade_date),
            )
            row = cur.fetchone()
            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            after_count = cur.fetchone()[0]

        expected = (None, "shares", "yfinance_close_x_volume_estimate", "yahoo_finance")
        if row is None or tuple(row[:4]) != expected or row[4] is None:
            print(f"FAIL: row persisted but V3 contract did not match: {row!r}")
            return 1
        if after_count != before_count + 1:
            print(
                f"FAIL: expected row count {before_count + 1}, got {after_count}. "
                "Investigate before any further ETL."
            )
            return 1

        print(
            f"PASS: permanently saved BBCA {trade_date} to staging. "
            f"daily_ohlcv rows {before_count} -> {after_count}; "
            "frequency=NULL; provenance populated."
        )
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
