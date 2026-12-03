"""Read-only staging diagnostic for recent OHLCV market activity.

Uses STAGING_DATABASE_URL only, verifies STAGING_DATABASE_NAME, and opens a
PostgreSQL READ ONLY transaction. It never writes, updates, or deletes rows.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_quality.ohlcv import classify_market_activity

DEFAULT_TICKERS = ["PTPP", "BBCA", "BBRI", "BMRI", "TLKM", "ASII"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only market activity check against staging daily_ohlcv."
    )
    parser.add_argument(
        "--as-of",
        default="2026-12-02",
        help="Latest trade date to include (YYYY-MM-DD; default: 2026-12-02).",
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=DEFAULT_TICKERS,
        help="Ticker symbols to inspect (default: PTPP plus five liquid controls).",
    )
    parser.add_argument(
        "--sessions",
        type=int,
        default=5,
        choices=range(3, 11),
        metavar="{3..10}",
        help="Maximum recent observations per ticker (default: 5).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        as_of = date.fromisoformat(args.as_of)
    except ValueError:
        print("ERROR: --as-of must use YYYY-MM-DD.", file=sys.stderr)
        return 2

    staging_url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not staging_url or not expected_db:
        print(
            "ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME. "
            "DATABASE_URL is deliberately not used.",
            file=sys.stderr,
        )
        return 2

    tickers = sorted({ticker.strip().upper() for ticker in args.tickers if ticker.strip()})
    if not tickers:
        print("ERROR: provide at least one ticker.", file=sys.stderr)
        return 2

    conn = None
    try:
        conn = psycopg2.connect(staging_url)
        # Enforce read-only mode at the PostgreSQL transaction level.
        conn.set_session(readonly=True, autocommit=False)

        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            actual_db, read_only = cur.fetchone()

        if actual_db != expected_db:
            print(
                f"ERROR: connected database {actual_db!r} does not match "
                f"STAGING_DATABASE_NAME {expected_db!r}; refusing to query.",
                file=sys.stderr,
            )
            return 2
        if read_only != "on":
            print("ERROR: PostgreSQL did not confirm read-only transaction.", file=sys.stderr)
            return 2

        print("=" * 76)
        print("IDXSCREENER — STAGING MARKET ACTIVITY DIAGNOSTIC (READ ONLY)")
        print("=" * 76)
        print(f"Database: {actual_db}")
        print(f"Transaction read-only: {read_only}")
        print(f"As of: {as_of}")
        print(f"Tickers: {', '.join(tickers)}")
        print(f"Recent observations requested: {args.sessions}")
        print("-" * 76)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT stock_code, trade_date, open_price, high_price,
                       low_price, close_price, volume
                FROM public.daily_ohlcv
                WHERE stock_code = ANY(%s)
                  AND trade_date <= %s
                ORDER BY stock_code, trade_date DESC
                """,
                (tickers, as_of),
            )
            fetched = cur.fetchall()

        history = {ticker: [] for ticker in tickers}
        for ticker, trade_day, op, hi, lo, close, volume in fetched:
            bucket = history.setdefault(ticker.upper(), [])
            if len(bucket) < args.sessions:
                bucket.append((trade_day, op, hi, lo, close, volume))

        any_rows = False
        for ticker in tickers:
            rows = history.get(ticker, [])
            if not rows:
                print(f"{ticker}: NO_DATA")
                continue

            any_rows = True
            chronological = list(reversed(rows))
            observations = [
                (op, hi, lo, close, volume)
                for _day, op, hi, lo, close, volume in chronological
            ]
            observation_dates = [day for day, *_values in chronological]
            status = classify_market_activity(
                observations,
                min_stale_sessions=3,
                observation_dates=observation_dates,
            )
            print(f"\n{ticker}: {status} ({len(rows)} stored observations)")
            print("  DATE       OPEN     HIGH     LOW      CLOSE    VOLUME")
            for trade_day, op, hi, lo, close, volume in chronological:
                print(
                    f"  {trade_day}  {str(op):>7}  {str(hi):>7}  "
                    f"{str(lo):>7}  {str(close):>7}  {str(volume):>10}"
                )

            if status == "POSSIBLE_SUSPENSION":
                print(
                    "  NOTE: heuristic warning only; verify official IDX suspension status."
                )
            elif status == "ZERO_VOLUME":
                print("  NOTE: zero-volume observation; not proof of suspension.")

        print("\n" + "-" * 76)
        print("RESULT: read-only diagnostic completed.")
        print("No database rows were inserted, updated, or deleted.")
        if not any_rows:
            print("No matching OHLCV rows were found for the requested tickers/date.")
        return 0

    except Exception as exc:
        print(f"DIAGNOSTIC ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if conn is not None:
            try:
                conn.rollback()
            finally:
                conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
