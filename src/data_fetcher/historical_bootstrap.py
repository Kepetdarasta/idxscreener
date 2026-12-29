"""Offline-first, resumable Yahoo historical bootstrap storage.

This module never contacts Yahoo or a database by itself. Callers must inject
the downloader, making tests deterministic and keeping bulk downloads opt-in.
"""
from __future__ import annotations

import csv
import hashlib
import os
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
MANIFEST_FIELDS = [
    "stock_code", "source", "requested_start_date", "requested_end_date",
    "actual_first_date", "actual_last_date", "raw_row_count",
    "positive_volume_sessions", "zero_volume_rows", "duplicate_rows",
    "invalid_candle_rows", "download_status", "error_message",
    "payload_checksum",
]
SOURCE = "yahoo_finance_auto_adjust_false"
SUCCESS, PARTIAL, FAILED, REVIEW_REQUIRED = (
    "SUCCESS", "PARTIAL", "FAILED", "REVIEW_REQUIRED"
)


def _checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _quality(frame: pd.DataFrame) -> dict:
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("OHLCV index must be a DatetimeIndex")
    missing = [column for column in OHLCV_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError("Missing OHLCV columns: " + ", ".join(missing))
    data = frame[OHLCV_COLUMNS].copy()
    for column in OHLCV_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    duplicate_rows = int(data.index.duplicated(keep=False).sum())
    o, h, l, c, v = (data[name] for name in OHLCV_COLUMNS)
    invalid = (
        o.isna() | h.isna() | l.isna() | c.isna() | v.isna()
        | (v < 0) | (l > h) | (l > o) | (l > c) | (h < o) | (h < c)
    )
    valid_positive = (~invalid) & (v > 0)
    return {
        "raw_row_count": int(len(data)),
        "positive_volume_sessions": int(valid_positive.sum()),
        "zero_volume_rows": int((v == 0).sum()),
        "duplicate_rows": duplicate_rows,
        "invalid_candle_rows": int(invalid.sum()),
    }


def _read_manifest(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", newline="", encoding="utf-8") as stream:
        return {
            row["stock_code"]: row
            for row in csv.DictReader(stream)
            if row.get("stock_code")
        }


def _write_manifest(path: Path, rows: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for ticker in sorted(rows):
            writer.writerow({key: rows[ticker].get(key, "") for key in MANIFEST_FIELDS})
    os.replace(temporary, path)


def run_bootstrap(
    tickers: Iterable[str],
    start_date,
    end_date,
    root_dir,
    downloader: Callable,
    resume: bool = True,
) -> dict:
    """Persist downloads for explicitly supplied tickers; end_date is exclusive.

    downloader must have the same signature as yfinance_fetcher.download_history.
    No universe discovery, network call, ETL invocation, or database write occurs
    in this module.
    """
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    if start.tzinfo is not None or end.tzinfo is not None or start >= end:
        raise ValueError("Provide a valid timezone-naive [start, end) date range")
    codes = list(dict.fromkeys(
        str(code).strip().upper() for code in tickers if str(code).strip()
    ))
    root = Path(root_dir)
    data_dir = root / "data" / "yahoo_auto_adjust_false"
    manifest_path = root / "manifests" / "bootstrap_manifest.csv"
    data_dir.mkdir(parents=True, exist_ok=True)
    rows = _read_manifest(manifest_path)

    pending = []
    for ticker in codes:
        previous = rows.get(ticker, {})
        target = data_dir / (ticker + ".parquet")
        if (
            resume and previous.get("download_status") == SUCCESS
            and target.exists()
            and previous.get("requested_start_date") == start.strftime("%Y-%m-%d")
            and previous.get("requested_end_date") == end.strftime("%Y-%m-%d")
            and previous.get("payload_checksum") == _checksum(target)
        ):
            continue
        pending.append(ticker)

    downloaded = downloader(
        pending, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
    ) if pending else {}

    for ticker in pending:
        record = {
            "stock_code": ticker, "source": SOURCE,
            "requested_start_date": start.strftime("%Y-%m-%d"),
            "requested_end_date": end.strftime("%Y-%m-%d"),
            "actual_first_date": "", "actual_last_date": "",
            "raw_row_count": 0, "positive_volume_sessions": 0,
            "zero_volume_rows": 0, "duplicate_rows": 0,
            "invalid_candle_rows": 0, "download_status": FAILED,
            "error_message": "", "payload_checksum": "",
        }
        frame = downloaded.get(ticker) if isinstance(downloaded, dict) else None
        if frame is None or frame.empty:
            record["error_message"] = "No rows returned by downloader"
            rows[ticker] = record
            _write_manifest(manifest_path, rows)
            continue
        try:
            frame = frame.copy().sort_index()
            metrics = _quality(frame)
            target = data_dir / (ticker + ".parquet")
            temporary = target.with_suffix(".parquet.tmp")
            frame[OHLCV_COLUMNS].to_parquet(temporary, index=True)
            os.replace(temporary, target)
            record.update(metrics)
            record["actual_first_date"] = pd.Timestamp(frame.index.min()).strftime("%Y-%m-%d")
            record["actual_last_date"] = pd.Timestamp(frame.index.max()).strftime("%Y-%m-%d")
            record["payload_checksum"] = _checksum(target)
            record["download_status"] = (
                REVIEW_REQUIRED if metrics["invalid_candle_rows"] or metrics["duplicate_rows"]
                else SUCCESS
            )
        except Exception as exc:
            record["error_message"] = str(exc)
            record["download_status"] = FAILED
        rows[ticker] = record
        _write_manifest(manifest_path, rows)

    statuses = {status: 0 for status in (SUCCESS, PARTIAL, FAILED, REVIEW_REQUIRED)}
    for ticker in codes:
        status = rows.get(ticker, {}).get("download_status", FAILED)
        statuses[status] = statuses.get(status, 0) + 1
    return {
        "requested_tickers": len(codes),
        "downloaded_this_run": len(pending),
        "skipped_verified_success": len(codes) - len(pending),
        "statuses": statuses,
        "manifest_path": str(manifest_path),
        "data_dir": str(data_dir),
    }
