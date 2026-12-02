"""Rollback-only staging smoke test for one Yahoo Finance OHLCV symbol.

This script calls the production ETL ingestion function but suppresses its
commit(), verifies the row inside the open transaction, and always rolls back.
It must never be used with production credentials.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

import psycopg2

# Ensure the repository root is importable when this file is run from scripts/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl_pipeline import fetch_and_save_ohlcv


class RollbackOnlyConnection:
    """Connection adapter that prevents application code from committing."""

    def __init__(self, connection):
        self._connection = connection

    def cursor(self, *args, **kwargs):
        return self._connection.cursor(*args, **kwargs)

    def commit(self):
        # Intentionally suppress commits; the outer test owns the transaction.
        return None

    def rollback(self):
        return self._connection.rollback()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Test one BBCA Yahoo OHLCV write on staging, then roll it back."
    )
    parser.add_argument("--date", required=True, help="Trading date YYYY-MM-DD")
    parser.add_argument(
        "--confirm-rollback-only",
        action="store_true",
        help="Required acknowledgement that every database write is rolled back.",
    )
    args = parser.parse_args()

    if not args.confirm_rollback_only:
        parser.error("pass --confirm-rollback-only to acknowledge rollback-only behavior")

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

    raw_conn = psycopg2.connect(staging_url)
    try:
        with raw_conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            actual_db = cur.fetchone()[0]
        if actual_db != expected_db:
            print(
                f"ERROR: connected database {actual_db!r} does not match "
                f"STAGING_DATABASE_NAME {expected_db!r}; refusing to continue.",
                file=sys.stderr,
            )
            return 2

        test_conn = RollbackOnlyConnection(raw_conn)
        saved, rejected, tickers = fetch_and_save_ohlcv(
            test_conn, ["BBCA"], trade_date
        )
        if saved != 1 or rejected != 0 or tickers != ["BBCA"]:
            print(
                f"FAIL: saved={saved}, rejected={rejected}, tickers={tickers}; "
                "transaction will be rolled back."
            )
            return 1

        with raw_conn.cursor() as cur:
            cur.execute(
                """
                SELECT frequency, volume_unit, value_source, source_name, ingested_at
                FROM public.daily_ohlcv
                WHERE stock_code = %s AND trade_date = %s
                """,
                ("BBCA", trade_date),
            )
            row = cur.fetchone()

        expected = (None, "shares", "yfinance_close_x_volume_estimate", "yahoo_finance")
        if row is None or tuple(row[:4]) != expected or row[4] is None:
            print(f"FAIL: persisted row did not match expected V3 contract: {row!r}")
            return 1

        print(
            "PASS: BBCA OHLCV write and read-back matched V3 contract "
            f"for {trade_date}; frequency=NULL, provenance populated."
        )
        print("The transaction has not been committed and will be rolled back.")
        return 0
    finally:
        raw_conn.rollback()
        raw_conn.close()
        print("Rollback completed; no OHLCV or quality-log changes were committed.")


if __name__ == "__main__":
    raise SystemExit(main())
