"""Read-only per-ticker timeline of screening writes, ETL runs, and phase_history events.

STAGING ONLY. SELECT-only transaction, database-name guard, explicit rollback.
The timeline is correlation evidence, not definitive row-level causation:
screening_results.created_at records insertion time and is not refreshed by updates.
phase_history stores detected_at/updated_at but has no etl_log run_id.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-10-01")
    parser.add_argument("--end", default="2026-10-20")
    parser.add_argument("--tickers", default="ACES,BBCA,BMRI,BRPT,GOTO,JSMR,SMGR,TLKM,UNTR")
    parser.add_argument("--limit-per-ticker", type=int, default=250)
    args = parser.parse_args()

    try:
        start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    except ValueError as exc:
        print(f"ERROR: invalid date: {exc}", file=sys.stderr)
        return 2
    if start > end or args.limit_per_ticker < 1:
        print("ERROR: invalid date window or limit", file=sys.stderr)
        return 2
    tickers = sorted({x.strip().upper() for x in args.tickers.split(",") if x.strip()})
    if not tickers:
        print("ERROR: empty ticker list", file=sys.stderr)
        return 2

    url, expected = os.getenv("STAGING_DATABASE_URL"), os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME are required; DATABASE_URL is ignored.",
              file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT current_database(), current_setting('transaction_read_only'),
                       current_setting('TimeZone')
            """)
            db, read_only, timezone = cur.fetchone()
            if db != expected or read_only != "on":
                print(f"ABORT: database={db!r}, expected={expected!r}, read_only={read_only!r}",
                      file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: database={db}; transaction_read_only={read_only}; timezone={timezone}")
            print(f"WINDOW: {start}..{end}; tickers: {', '.join(tickers)}")
            
            cur.execute("""
                SELECT stock_code, screen_date, phase, close_price, created_at
                FROM public.screening_results
                WHERE stock_code = ANY(%s)
                  AND screen_date BETWEEN %s AND %s
                ORDER BY stock_code, created_at, screen_date, id
            """, (tickers, start, end))
            screening = cur.fetchall()

            cur.execute("""
                SELECT id, run_date, process_name, status, started_at, finished_at,
                       stocks_total, stocks_success, stocks_failed, error_message
                FROM public.etl_log
                WHERE run_date BETWEEN %s AND %s
                ORDER BY started_at, id
            """, (start, end))
            runs = cur.fetchall()

            cur.execute("""
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at, price_at_start, price_at_end
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start BETWEEN %s AND %s
                ORDER BY stock_code, phase_start, id
            """, (tickers, start, end))
            phases = cur.fetchall()

        events = defaultdict(list)
        for ticker, screen_date, phase, close_price, created_at in screening:
            events[ticker].append((created_at, "SCREENING_ROW", 
                f"screen_date={screen_date} phase={phase} close={close_price}"))
        for (run_id, run_date, process, status, started, finished,
             total, success, failed, error) in runs:
            if process != "full_pipeline" and not any(k in process.lower() for k in ("screen", "phase", "swing")):
                continue
            events["*"].append((started, "ETL_START",
                f"run_id={run_id} process={process} run_date={run_date} status={status}"))
            if finished:
                events["*"].append((finished, "ETL_FINISH",
                    f"run_id={run_id} process={process} status={status} counts={total}/{success}/{failed}"))
        for (ticker, row_id, phase, phase_start, phase_end, detected, updated, pstart, pend) in phases:
            events[ticker].append((detected, "PHASE_DETECTED",
                f"id={row_id} phase={phase} start={phase_start} end={phase_end} price_start={pstart} price_end={pend}"))
            if updated and updated > detected:
                events[ticker].append((updated, "PHASE_LAST_UPDATED",
                    f"id={row_id} phase={phase} start={phase_start} end={phase_end} price_start={pstart} price_end={pend}"))

        print(f"\\nSCREENING ROWS: {len(screening)}; ETL RUNS: {len(runs)}; PHASE ROWS: {len(phases)}")
        for ticker in tickers:
            ticker_events = list(events[ticker])
            # Include ETL boundaries in each ticker timeline for direct visual comparison.
            ticker_events.extend(events["*"])
            ticker_events.sort(key=lambda x: (x[0] is None, x[0], x[1]))
            print(f"\\n===== {ticker}: {len(ticker_events)} timeline events =====")
            for timestamp, kind, detail in ticker_events[:args.limit_per_ticker]:
                print(f"{timestamp} | {kind:<18} | {detail}")
            if len(ticker_events) > args.limit_per_ticker:
                print(f"... {len(ticker_events) - args.limit_per_ticker} events omitted")

        print("\\nSUMMARY / LIMITATIONS")
        print("- A SCREENING_ROW event is a creation timestamp; an ON CONFLICT update may not change created_at.")
        print("- PHASE_LAST_UPDATED is only the latest update timestamp stored on that phase row.")
        print("- ETL_START/FINISH proximity shows temporal correlation; there is no run_id foreign key on phase_history.")
        print("- This audit does not modify data. SELECT-only transaction will be rolled back.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
