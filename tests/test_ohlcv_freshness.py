import unittest

import pandas as pd

from src.data.ohlcv_freshness import (
    FRESH,
    NO_HISTORY,
    MISSING_EXPECTED_DATE,
    ZERO_VOLUME,
    INVALID_BAR,
    FUTURE_DATA,
    assess_ohlcv_freshness,
)


def frame(dates, volumes=None):
    volumes = volumes or [100] * len(dates)
    return pd.DataFrame(
        {
            "Open": [10.0] * len(dates),
            "High": [11.0] * len(dates),
            "Low": [9.0] * len(dates),
            "Close": [10.5] * len(dates),
            "Volume": volumes,
        },
        index=pd.to_datetime(dates),
    )


class OhlcvFreshnessTests(unittest.TestCase):
    def test_positive_volume_exact_expected_date_is_fresh(self):
        report = assess_ohlcv_freshness(
            {"BBCA": frame(["2026-12-22"], [100])},
            "2026-12-22",
            ["BBCA"],
        )
        self.assertEqual(report["tickers"]["BBCA"]["status"], FRESH)
        self.assertTrue(report["is_complete"])

    def test_missing_expected_date_is_not_called_fresh(self):
        report = assess_ohlcv_freshness(
            {"BBCA": frame(["2026-12-21"])},
            "2026-12-22",
            ["BBCA"],
        )
        self.assertEqual(report["tickers"]["BBCA"]["status"], MISSING_EXPECTED_DATE)
        self.assertFalse(report["is_complete"])

    def test_zero_volume_expected_date_is_not_fresh(self):
        report = assess_ohlcv_freshness(
            {"BBCA": frame(["2026-12-22"], [0])},
            "2026-12-22",
            ["BBCA"],
        )
        self.assertEqual(report["tickers"]["BBCA"]["status"], ZERO_VOLUME)

    def test_invalid_expected_date_candle_is_not_fresh(self):
        data = frame(["2026-12-22"])
        data.loc["2026-12-22", "High"] = 9.0
        report = assess_ohlcv_freshness({"BBCA": data}, "2026-12-22", ["BBCA"])
        self.assertEqual(report["tickers"]["BBCA"]["status"], INVALID_BAR)

    def test_no_history_is_reported(self):
        report = assess_ohlcv_freshness({}, "2026-12-22", ["BBCA"])
        self.assertEqual(report["tickers"]["BBCA"]["status"], NO_HISTORY)

    def test_future_latest_date_is_flagged(self):
        report = assess_ohlcv_freshness(
            {"BBCA": frame(["2026-12-23"])},
            "2026-12-22",
            ["BBCA"],
        )
        self.assertEqual(report["tickers"]["BBCA"]["status"], FUTURE_DATA)

    def test_expected_tickers_are_normalized_and_deduplicated(self):
        report = assess_ohlcv_freshness(
            {"BBCA": frame(["2026-12-22"])},
            "2026-12-22",
            ["bbca", "BBCA"],
        )
        self.assertEqual(report["expected_ticker_count"], 1)

    def test_empty_expected_universe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least one ticker"):
            assess_ohlcv_freshness({}, "2026-12-22", [])

    def test_duplicate_daily_dates_are_rejected_even_if_timestamps_differ(self):
        data = frame(["2026-12-22 09:00", "2026-12-22 15:00"])
        with self.assertRaisesRegex(ValueError, "duplicate normalized daily"):
            assess_ohlcv_freshness({"BBCA": data}, "2026-12-22", ["BBCA"])


if __name__ == "__main__":
    unittest.main()
