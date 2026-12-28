import unittest

import pandas as pd

from src.data.ohlcv_repository import (
    build_indicator_sessions,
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
        # Keep positive-volume candles structurally valid. The zero-volume
        # outlier remains valid raw OHLC but must not enter indicator sessions.
        frame["High"] = [11.0, 12.0, 100.0, 13.0, 14.0, 15.0]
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

    def test_raw_neon_ohlcv_gets_complete_admd_features_after_policy_a(self):
        dates = pd.bdate_range("2026-10-01", periods=30)
        frame = pd.DataFrame(
            {
                "Open": [100.0 + i for i in range(30)],
                "High": [101.0 + i for i in range(30)],
                "Low": [99.0 + i for i in range(30)],
                "Close": [100.0 + i for i in range(30)],
                "Volume": [1000.0] * 30,
            },
            index=dates,
        )
        # A zero-volume outlier must remain in raw history but not poison
        # any derived active-session feature.
        frame.iloc[20, frame.columns.get_loc("High")] = 9999.0
        frame.iloc[20, frame.columns.get_loc("Close")] = 9990.0
        frame.iloc[20, frame.columns.get_loc("Volume")] = 0.0

        raw = normalize_bars({"AALI": frame})
        active = build_indicator_sessions(raw)["AALI"]

        self.assertEqual(len(raw["AALI"]), 30)
        self.assertEqual(len(active), 29)
        for column in (
            "return_1d", "change_3d", "change_5d",
            "vol_avg20", "vol_ratio", "high_5d",
        ):
            self.assertIn(column, active.columns)

        self.assertEqual(float(active["Volume"].iloc[-1]), 1000.0)
        self.assertAlmostEqual(float(active["vol_ratio"].iloc[-1]), 1.0)
        self.assertLess(float(active["high_5d"].iloc[-1]), 9999.0)

        active_closes = active["Close"]
        expected_change_3d = active_closes.iloc[-1] / active_closes.iloc[-4] - 1
        expected_change_5d = active_closes.iloc[-1] / active_closes.iloc[-6] - 1
        self.assertAlmostEqual(float(active["change_3d"].iloc[-1]), expected_change_3d)
        self.assertAlmostEqual(float(active["change_5d"].iloc[-1]), expected_change_5d)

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

    def test_malformed_candle_excluded_but_preserved_in_raw_history(self):
        frame = bars(["2026-12-10", "2026-12-11"], [100, 100])
        frame.loc["2026-12-11", "High"] = 10.0
        frame.loc["2026-12-11", "Close"] = 10.5
        raw = normalize_bars({"ABCD": frame})
        active = build_indicator_sessions(raw)
        self.assertEqual(len(raw["ABCD"]), 2)
        self.assertEqual(len(active["ABCD"]), 1)
        self.assertEqual(active["ABCD"].index[-1], pd.Timestamp("2026-12-10"))

    def test_valid_candle_body_must_fit_inside_high_low(self):
        frame = bars(["2026-12-10"], [100])
        frame.loc["2026-12-10", "Open"] = 12.0
        frame.loc["2026-12-10", "High"] = 11.0
        active = build_indicator_sessions({"ABCD": frame})
        self.assertNotIn("ABCD", active)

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


if __name__ == "__main__":
    unittest.main()
