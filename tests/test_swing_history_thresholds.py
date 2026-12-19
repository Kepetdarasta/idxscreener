import unittest

import pandas as pd

from src.swing import ma_cross, macd_cross, swing_setup


def make_bars(sessions: int) -> pd.DataFrame:
    """Flat OHLCV history followed by a final upward move to trigger crosses."""
    close = [100.0] * (sessions - 1) + [110.0]
    return pd.DataFrame(
        {
            "Open": close,
            "High": [value + 1.0 for value in close],
            "Low": [value - 1.0 for value in close],
            "Close": close,
            "Volume": [1_000_000.0] * sessions,
        },
        index=pd.date_range("2026-01-01", periods=sessions, freq="B"),
    )


class SwingHistoryThresholdTests(unittest.TestCase):
    def test_ma_cross_requires_25_sessions(self):
        self.assertTrue(ma_cross.detect({"TEST": make_bars(24)}).empty)
        result = ma_cross.detect({"TEST": make_bars(25)})
        self.assertEqual(result["signal"].tolist(), ["MA_Golden_Cross"])

    def test_macd_cross_requires_45_sessions(self):
        self.assertTrue(macd_cross.detect({"TEST": make_bars(44)}).empty)
        result = macd_cross.detect({"TEST": make_bars(45)})
        self.assertEqual(result["signal"].tolist(), ["MACD_Bullish_Cross"])

    def test_combined_swing_setup_requires_58_sessions(self):
        self.assertTrue(swing_setup.detect({"TEST": make_bars(57)}).empty)
        result = swing_setup.detect({"TEST": make_bars(58)})
        self.assertEqual(result["signal"].tolist(), ["Swing_Confirmed_Bullish"])

    def test_thresholds_are_independent(self):
        # At 45 sessions MACD can trigger, but the combined Swing Setup must wait.
        self.assertFalse(macd_cross.detect({"TEST": make_bars(45)}).empty)
        self.assertTrue(swing_setup.detect({"TEST": make_bars(45)}).empty)


if __name__ == "__main__":
    unittest.main()
