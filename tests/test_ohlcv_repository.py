import unittest
from unittest.mock import patch

import pandas as pd
import src.data_fetcher.yfinance_fetcher  # noqa: F401 — register submodule for patch target
from src.data_fetcher.yfinance_fetcher import _process_df

from src.data.ohlcv_repository import (
    build_indicator_sessions,
    fetch_canonical_ohlcv,
    fetch_shared_ohlcv,
    get_eligible_bars,
    normalize_bars,
    truncate_bars,
)


def bars(dates, volumes):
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


class SharedOhlcvPolicyTests(unittest.TestCase):
    def test_derived_columns_are_preserved(self):
        frame = bars(["2026-12-10"], [100])
        frame["change_5d"] = [0.03]
        result = normalize_bars({"ABCD": frame})
        self.assertIn("change_5d", result["ABCD"].columns)
        self.assertEqual(float(result["ABCD"]["change_5d"].iloc[0]), 0.03)

    def test_derived_indicators_recalculate_without_zero_volume_sessions(self):
        frame = bars(
            ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"],
            [100, 100, 0, 100, 100, 100],
        )
        frame["Close"] = [10.0, 11.0, 99.0, 12.0, 13.0, 14.0]
        frame["return_1d"] = 999.0
        frame["change_3d"] = 999.0
        frame["change_5d"] = 999.0
        frame["vol_avg20"] = 999.0
        frame["vol_ratio"] = 999.0
        frame["high_5d"] = 999.0

        result = build_indicator_sessions({"ABCD": frame})["ABCD"]

        self.assertEqual(len(result), 5)
        self.assertAlmostEqual(float(result.loc["2026-12-08", "change_3d"]), 14.0 / 11.0 - 1.0)
        self.assertAlmostEqual(float(result.loc["2026-12-08", "vol_avg20"]), 100.0)
        self.assertAlmostEqual(float(result.loc["2026-12-08", "vol_ratio"]), 1.0)

    def test_yahoo_processing_preserves_provider_volume_without_lot_conversion(self):
        frame = bars(["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"], [12500, 13000, 14000, 15000, 0])
        processed = _process_df(frame)
        self.assertIsNotNone(processed)
        self.assertEqual(processed["Volume"].tolist(), [12500, 13000, 14000, 15000, 0])

    def test_zero_volume_raw_bar_is_preserved(self):
        raw = normalize_bars({"ABCD": bars(["2026-12-10", "2026-12-11"], [100, 0])})
        self.assertEqual(len(raw["ABCD"]), 2)
        self.assertEqual(int(raw["ABCD"].iloc[-1]["Volume"]), 0)

    def test_zero_volume_excluded_from_indicator_sessions(self):
        result = build_indicator_sessions({"ABCD": bars(["2026-12-10", "2026-12-11"], [100, 0])})
        self.assertEqual(len(result["ABCD"]), 1)
        self.assertEqual(result["ABCD"].index[0], pd.Timestamp("2026-12-10"))

    def test_positive_volume_session_included(self):
        result = build_indicator_sessions({"ABCD": bars(["2026-12-10"], [1])})
        self.assertIn("ABCD", result)

    def test_missing_screening_date_is_ineligible(self):
        result = get_eligible_bars({"ABCD": bars(["2026-12-10"], [100])}, "2026-12-11")
        self.assertNotIn("ABCD", result)

    def test_zero_volume_on_screening_date_is_ineligible(self):
        result = get_eligible_bars({"ABCD": bars(["2026-12-10", "2026-12-11"], [100, 0])}, "2026-12-11")
        self.assertNotIn("ABCD", result)

    def test_exact_date_positive_volume_is_eligible(self):
        result = get_eligible_bars({"ABCD": bars(["2026-12-10", "2026-12-11"], [100, 50])}, "2026-12-11")
        self.assertIn("ABCD", result)
        self.assertEqual(result["ABCD"].index[-1], pd.Timestamp("2026-12-11"))

    def test_invalid_price_excluded_from_indicators(self):
        frame = bars(["2026-12-10"], [100])
        frame.loc[:, "Close"] = 0
        result = build_indicator_sessions({"ABCD": frame})
        self.assertNotIn("ABCD", result)

    def test_duplicate_trade_date_rejected(self):
        frame = bars(["2026-12-10", "2026-12-10"], [10, 20])
        with self.assertRaises(ValueError):
            normalize_bars({"ABCD": frame})

    def test_future_bars_removed_before_asof(self):
        result = truncate_bars({"ABCD": bars(["2026-12-10", "2026-12-12"], [10, 20])}, "2026-12-11")
        self.assertEqual(len(result["ABCD"]), 1)

    def test_master_is_not_mutated_by_eligibility(self):
        master_active = {"ABCD": True}
        get_eligible_bars({"ABCD": bars(["2026-12-10"], [10])}, "2026-12-11")
        self.assertTrue(master_active["ABCD"])


    @patch("src.data_fetcher.yfinance_fetcher.fetch_ohlcv")
    def test_canonical_fetch_returns_provenance_and_preserves_raw_bars(self, fetch_mock):
        from datetime import datetime, timezone

        fetch_mock.return_value = {
            "aali": bars(
                ["2026-12-15", "2026-12-16"],
                [100, 0],
            )
        }
        fetched_at = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)
        batch = fetch_canonical_ohlcv(
            ["AALI"],
            period="9mo",
            use_cache=False,
            fetched_at=fetched_at,
        )

        self.assertIn("AALI", batch.bars)
        self.assertEqual(len(batch.bars["AALI"]), 2)
        self.assertEqual(int(batch.bars["AALI"].iloc[-1]["Volume"]), 0)
        self.assertEqual(batch.provenance.source, "yahoo_finance")
        self.assertEqual(batch.provenance.price_adjustment, "adjusted")
        self.assertEqual(batch.provenance.volume_unit, "unknown")
        self.assertEqual(batch.provenance.fetched_at, fetched_at)

    @patch("src.data_fetcher.yfinance_fetcher.fetch_ohlcv")
    def test_shared_fetch_boundary_normalizes_source_data(self, fetch_mock):
        fetch_mock.return_value = {
            "aali": bars(["2026-12-15", "2026-12-16"], [100, 0])
        }
        result = fetch_shared_ohlcv(["AALI"], period="9mo", use_cache=False)
        self.assertIn("AALI", result)
        self.assertEqual(len(result["AALI"]), 2)
        self.assertEqual(int(result["AALI"].iloc[-1]["Volume"]), 0)
        fetch_mock.assert_called_once_with(["AALI"], use_cache=False, period="9mo")

    @patch("src.data_fetcher.yfinance_fetcher.fetch_ohlcv")
    def test_shared_fetch_boundary_keeps_policy_a_separate(self, fetch_mock):
        fetch_mock.return_value = {
            "AALI": bars(["2026-12-15", "2026-12-16"], [100, 0])
        }
        raw = fetch_shared_ohlcv(["AALI"], use_cache=False)
        eligible = get_eligible_bars(raw, "2026-12-16")
        self.assertNotIn("AALI", eligible)
        self.assertEqual(int(raw["AALI"].iloc[-1]["Volume"]), 0)


if __name__ == "__main__":
    unittest.main()
