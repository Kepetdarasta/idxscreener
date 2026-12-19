"""Read-only preview of NULL screening_results.volume_ratio backfill candidates.

STAGING ONLY. No INSERT/UPDATE/DELETE/DDL. Mirrors yfinance_fetcher._process_df:
Volume / Volume.rolling(20, min_periods=5).mean(), including the current row.
Only candidates whose latest valid OHLCV bar is exactly screen_date are eligible.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main() -> int:
    url = os.getenv("STAGING_DATABASE_URL")
    expected = os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: set STAGING_DATABASE_URL and STAGING_DATABASE_NAME; DATABASE_URL is not used.", file=sys.stderr)
        return 2

    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db, read_only = cur.fetchone()
            if db != expected or read_only != "on":
                print(f"ABORT: database={db!r}, expected={expected!r}, read_only={read_only!r}", file=sys.stderr)
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={read_only}")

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
            print("Tidak ada screening_results dengan volume_ratio NULL.")
            return 0

        raw = pd.DataFrame(
            rows,
            columns=["stock_code", "screen_date", "volume_ratio",
                     "trade_date", "close_price", "volume"],
        )
        counts: dict[str, int] = {}
        candidates: list[tuple] = []
        for (stock_code, screen_date), group in raw.groupby(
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
                    avg20 = volumes.rolling(20, min_periods=5).mean().iloc[-1]
                    volume = float(latest["volume"])
                    if pd.isna(avg20) or avg20 <= 0:
                        status = "INVALID_ROLLING_AVERAGE"
                    else:
                        ratio = volume / float(avg20)
                        status = "CALCULABLE"
                        candidates.append((
                            stock_code, screen_date, volume,
                            round(float(avg20), 2), round(ratio, 6), len(valid),
                        ))
            counts[status] = counts.get(status, 0) + 1

        print("\nCALCULATION STATUS")
        for status, count in sorted(counts.items()):
            print(f"  {status}: {count}")
        print(f"\nTOTAL NULL SCREENING ROWS: {raw[['stock_code', 'screen_date']].drop_duplicates().shape[0]}")
        print(f"BACKFILL CANDIDATES: {len(candidates)}")
        print("\nPREVIEW (first 30 candidates)")
        for row in candidates[:30]:
            print("  ", row)
        if len(candidates) > 30:
            print(f"  ... {len(candidates) - 30} more candidates not displayed")

        print("\nPreview selesai. SELECT-only; tidak ada perubahan data/schema atau COMMIT data.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
