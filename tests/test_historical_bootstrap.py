import csv
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.data_fetcher.historical_bootstrap import run_bootstrap


def bars():
    return pd.DataFrame(
        {
            "Open": [10.0, 11.0, 12.0],
            "High": [11.0, 12.0, 13.0],
            "Low": [9.0, 10.0, 11.0],
            "Close": [10.5, 11.5, 12.5],
            "Volume": [100, 0, 200],
        },
        index=pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]),
    )


class HistoricalBootstrapTests(unittest.TestCase):
    def test_writes_parquet_manifest_and_retains_zero_volume(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def downloader(tickers, start, end):
                calls.append((tickers, start, end))
                return {"BBCA": bars()}

            result = run_bootstrap(
                ["bbca"], "2026-01-01", "2026-02-01", tmp, downloader
            )
            target = Path(tmp) / "data" / "yahoo_auto_adjust_false" / "BBCA.parquet"
            manifest = Path(tmp) / "manifests" / "bootstrap_manifest.csv"
            self.assertTrue(target.exists())
            self.assertTrue(manifest.exists())
            saved = pd.read_parquet(target)
            self.assertEqual(len(saved), 3)
            self.assertEqual(int(saved["Volume"].iloc[1]), 0)
            with manifest.open(encoding="utf-8", newline="") as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["download_status"], "SUCCESS")
            self.assertEqual(row["source"], "yahoo_finance_auto_adjust_false")
            self.assertEqual(row["positive_volume_sessions"], "2")
            self.assertEqual(row["zero_volume_rows"], "1")
            self.assertEqual(calls, [(["BBCA"], "2026-01-01", "2026-02-01")])
            self.assertEqual(result["statuses"]["SUCCESS"], 1)

    def test_resume_skips_checksum_verified_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def downloader(tickers, start, end):
                calls.append(tickers)
                return {"BBCA": bars()}

            run_bootstrap(["BBCA"], "2026-01-01", "2026-02-01", tmp, downloader)
            result = run_bootstrap(["BBCA"], "2026-01-01", "2026-02-01", tmp, downloader)
            self.assertEqual(calls, [["BBCA"]])
            self.assertEqual(result["downloaded_this_run"], 0)
            self.assertEqual(result["skipped_verified_success"], 1)

    def test_changed_date_range_forces_redownload(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def downloader(tickers, start, end):
                calls.append((tickers, start, end))
                return {"BBCA": bars()}

            run_bootstrap(["BBCA"], "2026-01-01", "2026-02-01", tmp, downloader)
            run_bootstrap(["BBCA"], "2025-01-01", "2026-02-01", tmp, downloader)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[1], (["BBCA"], "2025-01-01", "2026-02-01"))

    def test_checksum_mismatch_forces_redownload(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def downloader(tickers, start, end):
                calls.append(tickers)
                return {"BBCA": bars()}

            run_bootstrap(["BBCA"], "2026-01-01", "2026-02-01", tmp, downloader)
            target = Path(tmp) / "data" / "yahoo_auto_adjust_false" / "BBCA.parquet"
            target.write_bytes(b"tampered")
            run_bootstrap(["BBCA"], "2026-01-01", "2026-02-01", tmp, downloader)
            self.assertEqual(calls, [["BBCA"], ["BBCA"]])

    def test_invalid_candle_is_review_required_and_raw_rows_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            frame = bars()
            frame.iloc[0, frame.columns.get_loc("Low")] = 99.0
            run_bootstrap(
                ["BBCA"], "2026-01-01", "2026-02-01", tmp,
                lambda tickers, start, end: {"BBCA": frame},
            )
            with (Path(tmp) / "manifests" / "bootstrap_manifest.csv").open(
                encoding="utf-8", newline=""
            ) as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["download_status"], "REVIEW_REQUIRED")
            self.assertEqual(row["invalid_candle_rows"], "1")
            self.assertEqual(len(pd.read_parquet(
                Path(tmp) / "data" / "yahoo_auto_adjust_false" / "BBCA.parquet"
            )), 3)

    def test_empty_response_is_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_bootstrap(
                ["BBCA"], "2026-01-01", "2026-02-01", tmp,
                lambda tickers, start, end: {},
            )
            self.assertEqual(result["statuses"]["FAILED"], 1)

    def test_invalid_date_range_rejected_before_downloader(self):
        with tempfile.TemporaryDirectory() as tmp:
            def should_not_run(*args):
                self.fail("downloader must not be called")
            with self.assertRaises(ValueError):
                run_bootstrap(
                    ["BBCA"], "2026-02-01", "2026-01-01", tmp, should_not_run
                )


if __name__ == "__main__":
    unittest.main()
