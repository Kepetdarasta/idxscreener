import tempfile
import unittest

import pandas as pd

from src.data_fetcher.historical_bootstrap_cli import main


def sample():
    return pd.DataFrame(
        {
            "Open": [10.0, 11.0],
            "High": [11.0, 12.0],
            "Low": [9.0, 10.0],
            "Close": [10.5, 11.5],
            "Volume": [100, 200],
        },
        index=pd.to_datetime(["2026-01-02", "2026-01-05"]),
    )


class HistoricalBootstrapCliTests(unittest.TestCase):
    def test_requires_explicit_download_confirmation_before_downloader(self):
        called = []
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                main(
                    ["--ticker", "BBCA", "--start-date", "2026-01-01",
                     "--end-date", "2026-02-01", "--output-dir", tmp],
                    downloader=lambda *args: called.append(args),
                )
        self.assertEqual(called, [])

    def test_enforces_five_ticker_limit_before_downloader(self):
        called = []
        args = [
            "--ticker", "BBCA", "--ticker", "BBRI", "--ticker", "BMRI",
            "--ticker", "TLKM", "--ticker", "ASII", "--ticker", "UNVR",
            "--start-date", "2026-01-01", "--end-date", "2026-02-01",
            "--output-dir", "unused", "--confirm-yahoo-download",
        ]
        with self.assertRaises(SystemExit):
            main(args, downloader=lambda *values: called.append(values))
        self.assertEqual(called, [])

    def test_explicit_small_run_calls_injected_downloader(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            result = main(
                ["--ticker", "bbca", "--ticker", "BBCA",
                 "--start-date", "2026-01-01", "--end-date", "2026-02-01",
                 "--output-dir", tmp, "--confirm-yahoo-download"],
                downloader=lambda tickers, start, end: (
                    calls.append((tickers, start, end)) or {"BBCA": sample()}
                ),
            )
        self.assertEqual(result, 0)
        self.assertEqual(calls, [(["BBCA"], "2026-01-01", "2026-02-01")])


if __name__ == "__main__":
    unittest.main()
