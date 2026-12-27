import json
import unittest
from pathlib import Path

import pandas as pd

from src.data.ohlcv_repository import build_indicator_sessions
from src.signals import distribution, markdown
from src.swing import swing_setup

FIXTURE = Path(__file__).parent / "fixtures" / "combined_admd_golden.json"
SWING_BULLISH_FIXTURE = Path(__file__).parent / "fixtures" / "combined_swing_bullish_golden.json"


class CombinedAdmdGoldenFixtureTests(unittest.TestCase):
    def _load_fixture(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        frame = pd.DataFrame(
            [{
                "Open": row["open"], "High": row["high"], "Low": row["low"],
                "Close": row["close"], "Volume": row["volume"],
            } for row in fixture["bars"]],
            index=pd.to_datetime([row["date"] for row in fixture["bars"]]),
        )
        eligible = build_indicator_sessions({fixture["ticker"]: frame}, fixture["screening_date"])
        return fixture, eligible

    def test_shared_fixture_matches_expected_admd_signals_and_strength(self):
        fixture, eligible = self._load_fixture()
        self.assertIn(fixture["ticker"], eligible)
        self.assertEqual(eligible[fixture["ticker"]].index[-1].strftime("%Y-%m-%d"), fixture["screening_date"])
        self.assertNotIn(pd.Timestamp(fixture["bars"][20]["date"]), eligible[fixture["ticker"]].index)
        self.assertNotIn(pd.Timestamp(fixture["bars"][30]["date"]), eligible[fixture["ticker"]].index)

        signals = {}
        for detector in (distribution.detect, markdown.detect):
            result = detector(eligible)
            for _, row in result.iterrows():
                signals[row["signal"]] = float(row["strength"])

        self.assertEqual(signals, fixture["expected_admd"])

    def test_shared_bullish_fixture_matches_swing_stop_and_target(self):
        fixture = json.loads(SWING_BULLISH_FIXTURE.read_text(encoding="utf-8"))
        frame = pd.DataFrame(
            [{
                "Open": row["open"], "High": row["high"], "Low": row["low"],
                "Close": row["close"], "Volume": row["volume"],
            } for row in fixture["bars"]],
            index=pd.to_datetime([row["date"] for row in fixture["bars"]]),
        )
        eligible = build_indicator_sessions({fixture["ticker"]: frame}, fixture["screening_date"])
        result = swing_setup.detect(eligible)
        self.assertEqual(len(result), 1)
        row = result.iloc[0]
        expected = fixture["expected_swing"]
        self.assertEqual(row["signal"], expected["signal"])
        self.assertEqual(float(row["strength"]), expected["strength"])
        self.assertEqual(float(row["stop_price"]), expected["stop_price"])
        self.assertEqual(float(row["target_price"]), expected["target_price"])

    def test_shared_fixture_matches_swing_exit_warning(self):
        fixture, eligible = self._load_fixture()
        result = swing_setup.detect(eligible)
        self.assertEqual(len(result), 1)
        row = result.iloc[0]
        expected = fixture["expected_swing"]
        self.assertEqual(row["signal"], expected["signal"])
        self.assertEqual(float(row["strength"]), expected["strength"])
        self.assertTrue(pd.isna(row["stop_price"]))
        self.assertTrue(pd.isna(row["target_price"]))


if __name__ == "__main__":
    unittest.main()
