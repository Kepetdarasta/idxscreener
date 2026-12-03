"""Read-only chronological reconstruction of phase_history from screening_results.

STAGING ONLY. Requires STAGING_DATABASE_URL and STAGING_DATABASE_NAME.
Runs SELECTs only in a read-only transaction and always rolls back.

The reconstruction mirrors update_phase_history semantics:
- process screening rows in ascending screen_date order;
- ignore NULL phases;
- same phase continues the active interval;
- a changed phase closes the previous interval on the new phase's date;
- price_at_end is the close_price on the transition date;
- first observed phase starts a new interval.

This is a comparison tool, not a repair/migration script.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

VALID_PHASES = {"accumulation", "markup", "distribution", "markdown", "unknown"}


def as_decimal(value):
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


def reconstruct(rows):
    """Return expected phase intervals keyed by ticker, in chronological order."""
    grouped = defaultdict(list)
    for ticker, screen_date, phase, close_price in rows:
        if phase is not None:
            grouped[str(ticker).upper()].append(
                (screen_date, str(phase).lower(), as_decimal(close_price))
            )

    expected = {}
    for ticker, observations in grouped.items():
        observations.sort(key=lambda item: item[0])
        intervals = []
        active = None
        for screen_date, phase, close_price in observations:
            if phase not in VALID_PHASES:
                continue
            if active is None:
                active = {
                    "stock_code": ticker,
                    "phase": phase,
                    "phase_start": screen_date,
                    "phase_end": None,
                    "price_at_start": close_price,
                    "price_at_end": None,
                }
                continue
            if active["phase"] == phase:
                continue
            active["phase_end"] = screen_date
            active["price_at_end"] = close_price
            intervals.append(active)
            active = {
                "stock_code": ticker,
                "phase": phase,
                "phase_start": screen_date,
                "phase_end": None,
                "price_at_start": close_price,
                "price_at_end": None,
            }
        if active is not None:
            intervals.append(active)
        expected[ticker] = intervals
    return expected


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare phase_history with chronological screening reconstruction (read-only)."
    )
    parser.add_argument("--start", default="2026-10-01",
                        help="Only report expected/existing phase starts on/after this date.")
    parser.add_argument("--end", default="2026-10-20",
                        help="Reconstruct using screening rows through this date.")
    parser.add_argument("--tickers", default="ACES,BBCA,BMRI,BRPT,GOTO,JSMR,SMGR,TLKM,UNTR")
    args = parser.parse_args()

    try:
        start_date = date.fromisoformat(args.start)
        end_date = date.fromisoformat(args.end)
    except ValueError as exc:
        print(f"ERROR: invalid date: {exc}", file=sys.stderr)
        return 2
    if start_date > end_date:
        print("ERROR: --start must be <= --end", file=sys.stderr)
        return 2

    tickers = sorted({part.strip().upper() for part in args.tickers.split(",") if part.strip()})
    if not tickers:
        print("ERROR: ticker list is empty", file=sys.stderr)
        return 2

    url = os.getenv("STAGING_DATABASE_URL")
    expected_db = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected_db:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required; "
              "DATABASE_URL is intentionally ignored.", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT current_database(), current_setting('transaction_read_only'),
                       current_setting('TimeZone')
            """)
            actual_db, read_only, timezone = cur.fetchone()
            if actual_db != expected_db or read_only != "on":
                print(f"ABORT: database={actual_db!r}, expected={expected_db!r}, "
                      f"transaction_read_only={read_only!r}", file=sys.stderr)
                return 2

            print(f"STAGING VERIFIED: database={actual_db}; read_only={read_only}; timezone={timezone}")
            print(f"WINDOW: phase starts {start_date}..{end_date}; "
                  f"screening history reconstructed through {end_date}")
            print(f"TICKERS: {', '.join(tickers)}")

            cur.execute("""
                SELECT stock_code, screen_date, phase, close_price
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date <= %s
                  AND phase IS NOT NULL
                ORDER BY stock_code, screen_date
            """, (tickers, end_date))
            screening_rows = cur.fetchall()

            cur.execute("""
                SELECT stock_code, id, phase, phase_start, phase_end,
                       price_at_start, price_at_end, detected_at, updated_at
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start <= %s
                ORDER BY stock_code, phase_start, id
            """, (tickers, end_date))
            existing_rows = cur.fetchall()

        expected_by_ticker = reconstruct(screening_rows)
        existing_by_ticker = defaultdict(list)
        for (ticker, row_id, phase, phase_start, phase_end,
             price_start, price_end, detected_at, updated_at) in existing_rows:
            existing_by_ticker[str(ticker).upper()].append({
                "id": row_id,
                "stock_code": str(ticker).upper(),
                "phase": str(phase).lower(),
                "phase_start": phase_start,
                "phase_end": phase_end,
                "price_at_start": as_decimal(price_start),
                "price_at_end": as_decimal(price_end),
                "detected_at": detected_at,
                "updated_at": updated_at,
            })

        counts = defaultdict(int)
        for ticker in tickers:
            expected_all = expected_by_ticker.get(ticker, [])
            existing_all = existing_by_ticker.get(ticker, [])
            expected_rows = [r for r in expected_all if start_date <= r["phase_start"] <= end_date]
            existing_window = [r for r in existing_all if start_date <= r["phase_start"] <= end_date]

            expected_map = {(r["phase_start"], r["phase"]): r for r in expected_rows}
            existing_map = {(r["phase_start"], r["phase"]): r for r in existing_window}

            missing = [r for key, r in expected_map.items() if key not in existing_map]
            unexpected = [r for key, r in existing_map.items() if key not in expected_map]
            mismatched = []
            for key in sorted(set(expected_map) & set(existing_map)):
                exp = expected_map[key]
                got = existing_map[key]
                fields = ("phase_end", "price_at_start", "price_at_end")
                diffs = {field: (got[field], exp[field]) for field in fields
                         if got[field] != exp[field]}
                if diffs:
                    mismatched.append((got, exp, diffs))

            counts["missing"] += len(missing)
            counts["unexpected"] += len(unexpected)
            counts["mismatched"] += len(mismatched)

            if missing or unexpected or mismatched:
                print(f"\n[{ticker}] expected={len(expected_rows)} existing={len(existing_window)}")
                for row in missing:
                    print("  MISSING IN phase_history:", row)
                for row in unexpected:
                    print("  NOT EXPLAINED BY screening_results:", row)
                for got, exp, diffs in mismatched:
                    print(f"  FIELD MISMATCH id={got['id']} phase={got['phase']} "
                          f"start={got['phase_start']}: {diffs}")
            else:
                print(f"\n[{ticker}] MATCH: {len(expected_rows)} phase interval(s)")

        print("\nSUMMARY")
        print(f"  screening rows used: {len(screening_rows)}")
        print(f"  phase_history rows loaded: {len(existing_rows)}")
        print(f"  missing intervals: {counts['missing']}")
        print(f"  unexplained intervals: {counts['unexpected']}")
        print(f"  interval field mismatches: {counts['mismatched']}")
        print("\nInterpretation:")
        print("- MISSING: chronological screening implies a phase interval absent from phase_history.")
        print("- NOT EXPLAINED: phase_history has an interval not reconstructed from available screening rows.")
        print("- FIELD MISMATCH: same phase/start exists, but end date or transition price differs.")
        print("- A difference is not automatically corruption: screening_results may be incomplete "
              "or historical signals may have been replaced.")
        print("Audit complete. SELECT-only; transaction will be rolled back.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
