"""Guarded multi-symbol Yahoo OHLCV staging write.

Only the explicit allowlist below is processed. Existing symbol/date rows are
skipped, never refreshed or overwritten. The script uses STAGING_DATABASE_URL
only and verifies the target database before any write.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl_pipeline import fetch_and_save_ohlcv, sync_stocks

ALLOWLIST = [
    "BBCA", "BBRI", "BMRI", "TLKM", "ASII",
    "BBNI", "BRIS", "GOTO", "ICBP", "INDF",
    "UNTR", "ADRO", "ANTM", "MDKA", "PGAS",
    "KLBF", "CPIN", "AMRT", "JSMR", "SMGR",
]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Controlled OHLCV write for twenty approved tickers on staging."
    )
    parser.add_argument("--date", required=True, help="Trading date YYYY-MM-DD")
    parser.add_argument(
        "--confirm-staging-write",
        action="store_true",
        help="Authorize writes for missing allowlisted ticker/date rows on staging.",
    )
    args = parser.parse_args()

    if not args.confirm_staging_write:
        parser.error("pass --confirm-staging-write to authorize staging writes")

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
                SELECT stock_code
                FROM public.daily_ohlcv
                WHERE trade_date = %s
                  AND stock_code = ANY(%s)
                """,
                (trade_date, ALLOWLIST),
            )
            existing = {row[0] for row in cur.fetchall()}
            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            before_count = cur.fetchone()[0]

        pending = [ticker for ticker in ALLOWLIST if ticker not in existing]
        print(f"Target date: {trade_date}")
        print(f"Allowlist: {', '.join(ALLOWLIST)}")
        print(f"Already present (skipped, not overwritten): {', '.join(sorted(existing)) or '-'}")
        print(f"To fetch: {', '.join(pending) or '-'}")

        if not pending:
            print("Nothing to write: all allowlisted rows already exist.")
            return 0

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM public.data_quality_log
                WHERE observation_date = %s
                  AND source_name = 'yahoo_finance'
                  AND stock_code = ANY(%s)
                """,
                (trade_date, pending),
            )
            quality_events_before = cur.fetchone()[0]

        # The normal full pipeline creates/updates stocks master rows before
        # OHLCV ingestion. This focused staging runner must preserve that FK
        # prerequisite without running the rest of the pipeline.
        sync_stocks(conn, pending)

        saved, rejected, saved_tickers = fetch_and_save_ohlcv(
            conn, pending, trade_date
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM public.data_quality_log
                WHERE observation_date = %s
                  AND source_name = 'yahoo_finance'
                  AND stock_code = ANY(%s)
                """,
                (trade_date, pending),
            )
            quality_events_after = cur.fetchone()[0]
            quality_events_written = quality_events_after - quality_events_before

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT stock_code, frequency, volume_unit, value_source,
                       source_name, ingested_at
                FROM public.daily_ohlcv
                WHERE trade_date = %s
                  AND stock_code = ANY(%s)
                ORDER BY stock_code
                """,
                (trade_date, saved_tickers),
            )
            persisted = cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            after_count = cur.fetchone()[0]

        failures = []
        persisted_by_ticker = {row[0]: row[1:] for row in persisted}
        for ticker in saved_tickers:
            row = persisted_by_ticker.get(ticker)
            if (
                row is None
                or row[0] is not None
                or row[1] != "shares"
                or row[2] != "yfinance_close_x_volume_estimate"
                or row[3] != "yahoo_finance"
                or row[4] is None
            ):
                failures.append(ticker)

        if failures:
            print(
                "FAIL: V3 contract verification failed for "
                + ", ".join(failures)
                + ". Inspect staging before retrying."
            )
            return 1

        print(
            f"RESULT: saved={saved}, rejected_or_unavailable={rejected}, "
            f"verified={len(persisted)}, skipped_existing={len(existing)}."
        )
        print(f"daily_ohlcv rows: {before_count} -> {after_count}.")
        print(f"Newly saved tickers: {', '.join(saved_tickers) or '-'}")
        if after_count != before_count + saved:
            print(
                "WARNING: row-count delta differs from saved count; "
                "investigate before running any broader ETL."
            )
            return 1

        # Record this controlled run explicitly; the helper above only writes
        # data_quality_log events and intentionally does not create source-run logs.
        status = "success" if saved and not rejected else ("partial" if saved else "failed")
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.data_source_log
                    (process_name, source_name, requested_for, status,
                     records_received, records_saved, records_rejected, details)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (
                    "staging_ohlcv_multi_write",
                    "yahoo_finance",
                    trade_date,
                    status,
                    saved + rejected,
                    saved,
                    rejected,
                    json.dumps({
                        "requested_tickers": pending,
                        "saved_tickers": saved_tickers,
                        "skipped_existing": sorted(existing),
                        "quality_events_written": quality_events_written,
                        "volume_unit": "shares",
                        "value_is_estimate": True,
                    }),
                ),
            )
        conn.commit()
        print(
            f"Logging verified: data_source_log status={status}; "
            f"quality_events_written={quality_events_written}."
        )
        if rejected:
            print(
                "WARNING: some tickers were rejected or had no Yahoo bar. "
                "Review data_quality_log for the requested date."
            )
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
