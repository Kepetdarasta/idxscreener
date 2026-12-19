"""Guarded 100-symbol OHLCV staging batch driven by the local stock master CSV.

The CSV is the authoritative ordered universe for this test. The script refuses
to run unless it can load 100 unique tickers with real stock names. It never
falls back to DATABASE_URL and never runs the screener or phase-history steps.
Existing ticker/date rows are skipped, not overwritten.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl_pipeline import fetch_and_save_ohlcv, sync_stocks

STOCK_MASTER_CSV = PROJECT_ROOT / "data" / "universe" / "stocks_master.csv"


def load_universe(limit: int) -> tuple[list[str], pd.DataFrame]:
    if not STOCK_MASTER_CSV.exists():
        raise FileNotFoundError(
            f"Stock master CSV not found: {STOCK_MASTER_CSV}. "
            "Provide the maintained master file before a 100-stock test."
        )
    df = pd.read_csv(STOCK_MASTER_CSV, dtype=str).fillna("")
    required = {"stock_code", "stock_name", "sector", "subsector"}
    missing_columns = required - set(df.columns)
    if missing_columns:
        raise ValueError(f"Stock master CSV missing columns: {sorted(missing_columns)}")

    df["stock_code"] = df["stock_code"].str.strip().str.upper()
    df["stock_name"] = df["stock_name"].str.strip()
    df = df[df["stock_code"] != ""].copy()
    if df["stock_code"].duplicated().any():
        duplicates = sorted(df.loc[df["stock_code"].duplicated(), "stock_code"].unique())
        raise ValueError(f"Duplicate stock_code entries in master CSV: {duplicates}")

    if len(df) < limit:
        raise ValueError(
            f"Master CSV contains only {len(df)} unique tickers; {limit} are required."
        )

    selected = df.head(limit).copy()
    invalid_names = selected[
        (selected["stock_name"] == "")
        | (selected["stock_name"].str.upper() == selected["stock_code"])
    ]["stock_code"].tolist()
    if invalid_names:
        raise ValueError(
            "Missing real stock_name metadata for selected tickers: "
            + ", ".join(invalid_names)
            + ". Update the master CSV; do not use ticker codes as issuer names."
        )
    return selected["stock_code"].tolist(), selected


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a guarded 100-ticker OHLCV write on staging only."
    )
    parser.add_argument("--date", required=True, help="Trading date YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=100, choices=[100])
    parser.add_argument(
        "--confirm-staging-write",
        action="store_true",
        help="Authorize permanent writes for missing ticker/date rows on staging.",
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
        tickers, master_df = load_universe(args.limit)
    except (ValueError, FileNotFoundError) as exc:
        print(f"PRECHECK FAILED: {exc}", file=sys.stderr)
        return 2

    print(f"Universe source: {STOCK_MASTER_CSV}")
    print(f"Unique tickers loaded: {len(tickers)}")
    print(f"Target date: {trade_date}")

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
                WHERE trade_date = %s AND stock_code = ANY(%s)
                """,
                (trade_date, tickers),
            )
            existing = {row[0] for row in cur.fetchall()}
            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            before_count = cur.fetchone()[0]

        pending = [ticker for ticker in tickers if ticker not in existing]
        print(f"Already present (skipped): {len(existing)}")
        print(f"To fetch: {len(pending)}")
        if not pending:
            print("Nothing to write: all selected rows already exist.")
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
            quality_before = cur.fetchone()[0]

        # Register all pending symbols in the FK parent table before OHLCV writes.
        sync_stocks(conn, pending)

        # Verify FK prerequisites before contacting Yahoo or writing OHLCV.
        with conn.cursor() as cur:
            cur.execute(
                "SELECT stock_code FROM public.stocks WHERE stock_code = ANY(%s)",
                (pending,),
            )
            registered = {row[0] for row in cur.fetchall()}
        missing_master = sorted(set(pending) - registered)
        if missing_master:
            raise RuntimeError(
                "Foreign-key prerequisites missing after stock sync: "
                + ", ".join(missing_master)
            )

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
            quality_after = cur.fetchone()[0]
            quality_written = quality_after - quality_before

            cur.execute(
                """
                SELECT stock_code, frequency, volume_unit, value_source,
                       source_name, ingested_at
                FROM public.daily_ohlcv
                WHERE trade_date = %s AND stock_code = ANY(%s)
                ORDER BY stock_code
                """,
                (trade_date, saved_tickers),
            )
            persisted = cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM public.daily_ohlcv")
            after_count = cur.fetchone()[0]

        by_ticker = {row[0]: row[1:] for row in persisted}
        bad = []
        for ticker in saved_tickers:
            row = by_ticker.get(ticker)
            if (
                row is None or row[0] is not None or row[1] != "shares"
                or row[2] != "yfinance_close_x_volume_estimate"
                or row[3] != "yahoo_finance" or row[4] is None
            ):
                bad.append(ticker)
        if bad:
            raise RuntimeError("V3 contract verification failed: " + ", ".join(bad))

        if after_count != before_count + saved:
            raise RuntimeError(
                f"Row count mismatch: before={before_count}, after={after_count}, saved={saved}"
            )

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
                    "staging_ohlcv_100_write", "yahoo_finance", trade_date,
                    status, saved + rejected, saved, rejected,
                    json.dumps({
                        "universe_size": len(tickers),
                        "requested_tickers": pending,
                        "saved_tickers": saved_tickers,
                        "skipped_existing": sorted(existing),
                        "quality_events_written": quality_written,
                        "volume_unit": "shares",
                        "value_is_estimate": True,
                    }),
                ),
            )
        conn.commit()

        print(
            f"RESULT: saved={saved}, rejected_or_unavailable={rejected}, "
            f"verified={len(persisted)}, skipped_existing={len(existing)}."
        )
        print(f"daily_ohlcv rows: {before_count} -> {after_count}.")
        print(f"Logging verified: status={status}; quality_events_written={quality_written}.")
        if rejected:
            print("PARTIAL: inspect data_quality_log before any larger batch.")
            return 1
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
