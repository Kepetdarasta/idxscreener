"""Explicitly gated CLI for a small local Yahoo historical bootstrap test.

No default ticker universe, no database access, and a hard five-ticker limit.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional, Sequence


MAX_TEST_TICKERS = 5


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download a small, explicitly selected Yahoo history sample."
    )
    parser.add_argument(
        "--ticker", action="append", required=True,
        help="IDX ticker code; repeat once per ticker (maximum five).",
    )
    parser.add_argument("--start-date", required=True, help="Inclusive YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="Exclusive YYYY-MM-DD")
    parser.add_argument(
        "--output-dir", required=True,
        help="Explicit local output directory; Parquet and manifest are written here.",
    )
    parser.add_argument(
        "--confirm-yahoo-download", action="store_true",
        help="Required acknowledgement before any Yahoo network request.",
    )
    parser.add_argument(
        "--no-resume", action="store_true",
        help="Redownload even when a prior checksum-verified SUCCESS exists.",
    )
    return parser


def main(
    argv: Optional[Sequence[str]] = None,
    downloader=None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    tickers = list(dict.fromkeys(
        value.strip().upper() for value in args.ticker if value.strip()
    ))
    if not tickers:
        parser.error("At least one non-empty --ticker is required.")
    if len(tickers) > MAX_TEST_TICKERS:
        parser.error("Safety limit: at most five distinct tickers per test run.")
    if not args.confirm_yahoo_download:
        parser.error(
            "No download started. Add --confirm-yahoo-download to explicitly authorize Yahoo access."
        )

    # Validate date range and output path before importing/calling the network downloader.
    import pandas as pd
    start, end = pd.Timestamp(args.start_date), pd.Timestamp(args.end_date)
    if start.tzinfo is not None or end.tzinfo is not None or start >= end:
        parser.error("Dates must be timezone-naive and start-date must precede end-date.")
    output = Path(args.output_dir).expanduser()
    if not str(args.output_dir).strip():
        parser.error("--output-dir must be an explicit non-empty path.")

    if downloader is None:
        from src.data_fetcher.yfinance_fetcher import download_history
        downloader = download_history

    from src.data_fetcher.historical_bootstrap import run_bootstrap
    result = run_bootstrap(
        tickers=tickers,
        start_date=args.start_date,
        end_date=args.end_date,
        root_dir=output,
        downloader=downloader,
        resume=not args.no_resume,
    )
    print("Historical bootstrap test completed.")
    print(f"Tickers requested: {result['requested_tickers']}")
    print(f"Downloaded this run: {result['downloaded_this_run']}")
    print(f"Skipped verified successes: {result['skipped_verified_success']}")
    print(f"Statuses: {result['statuses']}")
    print(f"Manifest: {result['manifest_path']}")
    print(f"Parquet directory: {result['data_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
