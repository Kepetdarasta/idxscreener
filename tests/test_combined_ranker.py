import unittest

import pandas as pd

from src.signals.combined_ranker import _market_context, rank_combined, run_combined
import json
from pathlib import Path

RANKING_FIXTURE = Path(__file__).parent / 'fixtures' / 'combined_ranking_golden.json'


class CombinedRankingTests(unittest.TestCase):
    def test_shared_ranking_golden_fixture(self):
        fixture = json.loads(RANKING_FIXTURE.read_text(encoding="utf-8"))
        result = rank_combined(pd.DataFrame(fixture["admd"]), pd.DataFrame(fixture["swing"]), pd.DataFrame(fixture["trend"]))
        actual = []
        for _, row in result.iterrows():
            actual.append({
                "ticker": row["ticker"], "rank": int(row["rank"]), "category": row["category"],
                "score": float(row["score"]), "admd_signal": None if pd.isna(row["admd_signal"]) else row["admd_signal"],
                "admd_strength": None if pd.isna(row["admd_strength"]) else float(row["admd_strength"]),
                "swing_signal": None if pd.isna(row["swing_signal"]) else row["swing_signal"],
                "swing_strength": None if pd.isna(row["swing_strength"]) else float(row["swing_strength"]),
                "close": None if pd.isna(row["close"]) else float(row["close"]),
                "stop_price": None if pd.isna(row["stop_price"]) else float(row["stop_price"]),
                "target_price": None if pd.isna(row["target_price"]) else float(row["target_price"]),
                "trend_status": row["trend_status"], "risk_flags": row["risk_flags"],
            })
        self.assertEqual(actual, fixture["expected"])

    def test_empty_inputs_return_empty_schema(self):
        result = rank_combined(pd.DataFrame(), pd.DataFrame())
        self.assertTrue(result.empty)
        self.assertIn("category", result.columns)

    def test_accumulation_plus_early_swing_is_early_confirmation(self):
        admd = pd.DataFrame([
            {"ticker": "ACES", "signal": "Akumulasi", "strength": 9.3, "close": 368},
        ])
        swing = pd.DataFrame([
            {"ticker": "ACES", "signal": "Swing_Early_Bullish", "strength": 7.0,
             "close": 368, "stop_price": 350.86, "target_price": 402.29},
        ])
        trend = pd.DataFrame([{"ticker": "ACES", "close": 368, "ma50": 360}])
        context = pd.DataFrame([{
            "ticker": "ACES", "market_structure": "bullish", "smc_zone": "discount",
            "momentum20": 10, "momentum60": 10, "volume_ratio20": 2, "ma50_rising": True,
        }])

        result = rank_combined(admd, swing, trend, context)
        row = result.iloc[0]
        self.assertEqual(row["ticker"], "ACES")
        self.assertEqual(row["category"], "konfirmasi_awal")
        self.assertEqual(row["trend_status"], "above_ma50")
        self.assertEqual(row["score"], 92.6)
        self.assertEqual(row["stop_price"], 350.86)
        self.assertEqual(row["target_price"], 402.29)

    def test_markup_takes_precedence_over_accumulation(self):
        admd = pd.DataFrame([
            {"ticker": "ABCD", "signal": "Akumulasi", "strength": 9.5, "close": 100},
            {"ticker": "ABCD", "signal": "Mark Up", "strength": 7.5, "close": 100},
        ])
        swing = pd.DataFrame([
            {"ticker": "ABCD", "signal": "Swing_Confirmed_Bullish", "strength": 8.0, "close": 100},
        ])
        trend = pd.DataFrame([{"ticker": "ABCD", "close": 100, "ma50": 90}])
        context = pd.DataFrame([{
            "ticker": "ABCD", "market_structure": "bullish", "smc_zone": "discount",
            "momentum20": 10, "momentum60": 10, "volume_ratio20": 2, "ma50_rising": True,
        }])
        row = rank_combined(admd, swing, trend, context).iloc[0]
        self.assertEqual(row["admd_signal"], "Mark Up")
        self.assertEqual(row["category"], "konfirmasi_kuat")
        self.assertEqual(row["score"], 91.0)

    def test_bearish_swing_warning_blocks_bullish_candidate(self):
        admd = pd.DataFrame([
            {"ticker": "XYZ", "signal": "Akumulasi", "strength": 9.0, "close": 200},
        ])
        swing = pd.DataFrame([
            {"ticker": "XYZ", "signal": "Swing_Early_Bullish", "strength": 6.0, "close": 200},
            {"ticker": "XYZ", "signal": "Swing_Exit_Warning", "strength": 8.0, "close": 200},
        ])
        row = rank_combined(admd, swing).iloc[0]
        self.assertEqual(row["category"], "waspada")
        self.assertIn("SWING_BEARISH", row["risk_flags"])
        self.assertIn("peringatan Swing", row["reason"])

    def test_below_ma50_is_flagged_and_not_candidate(self):
        admd = pd.DataFrame([{"ticker": "TST", "signal": "Akumulasi", "strength": 8.0, "close": 90}])
        swing = pd.DataFrame([{"ticker": "TST", "signal": "Swing_Early_Bullish", "strength": 7.0, "close": 90}])
        trend = pd.DataFrame([{"ticker": "TST", "close": 90, "ma50": 100}])
        row = rank_combined(admd, swing, trend).iloc[0]
        self.assertEqual(row["category"], "waspada")
        self.assertIn("BELOW_MA50", row["risk_flags"])
        self.assertEqual(row["trend_status"], "below_ma50")

    def test_bearish_only_signal_does_not_gain_bullish_trend_points(self):
        swing = pd.DataFrame([{"ticker": "BEAR", "signal": "Swing_Exit_Warning", "strength": 8.0, "close": 50}])
        trend = pd.DataFrame([{"ticker": "BEAR", "close": 50, "ma50": 45}])
        row = rank_combined(pd.DataFrame(), swing, trend).iloc[0]
        self.assertEqual(row["score"], 10.0)
        self.assertEqual(row["category"], "waspada")

    def test_rank_is_deterministic_and_ticker_union_is_used(self):
        admd = pd.DataFrame([{"ticker": "BBB", "signal": "Akumulasi", "strength": 6.0, "close": 20}])
        swing = pd.DataFrame([{"ticker": "AAA", "signal": "Swing_Early_Bullish", "strength": 9.0, "close": 10}])
        result = rank_combined(admd, swing)
        self.assertEqual(set(result["ticker"]), {"AAA", "BBB"})
        self.assertEqual(result.iloc[0]["ticker"], "AAA")
        self.assertEqual(list(result["rank"]), [1, 2])


    def test_bearish_only_signal_retains_latest_close(self):
        swing = pd.DataFrame([
            {"ticker": "BEAR", "signal": "Swing_Exit_Warning", "strength": 8.0, "close": 123.45},
        ])
        result = rank_combined(pd.DataFrame(), swing)
        row = result.iloc[0]
        self.assertEqual(row["category"], "waspada")
        self.assertEqual(row["close"], 123.45)
        self.assertEqual(row["swing_signal"], None)
        self.assertIn("peringatan Swing Swing_Exit_Warning", row["reason"])


    def test_canonical_trend_close_overrides_rounded_admd_signal_close(self):
        admd = pd.DataFrame([
            {"ticker": "DIST", "signal": "Distribusi", "strength": 5.0, "close": 123.0},
        ])
        trend = pd.DataFrame([
            {"ticker": "DIST", "close": 123.45, "ma50": 120.0},
        ])
        row = rank_combined(admd, pd.DataFrame(), trend=trend).iloc[0]
        self.assertEqual(row["close"], 123.45)

    def test_combined_runner_requires_explicit_ohlcv_source_data(self):
        with self.assertRaisesRegex(ValueError, "caller-supplied OHLCV"):
            run_combined()

    def test_invalid_input_schema_fails_clearly(self):
        with self.assertRaises(ValueError):
            rank_combined(pd.DataFrame([{"code": "ABC"}]), pd.DataFrame())

    def test_market_context_detects_structure_smc_momentum_and_volume(self):
        import math
        rows = []
        for i in range(80):
            base = 100 + i * 0.5 + math.sin(i * 0.7) * 5
            rows.append({
                "Open": base - 0.2, "High": base + 1, "Low": base - 1,
                "Close": base, "Volume": 2500 if i == 79 else 1000,
            })
        frame = pd.DataFrame(rows, index=pd.date_range("2026-01-01", periods=80, freq="B"))
        result = _market_context(frame)
        self.assertEqual(result["market_structure"], "bullish")
        self.assertGreater(result["momentum20"], 0)
        self.assertGreater(result["momentum60"], 0)
        self.assertGreater(result["volume_ratio20"], 2)
        self.assertIn(result["smc_zone"], {"discount", "equilibrium", "premium"})

    def test_ranker_includes_eligible_tickers_without_signals(self):
        trend = pd.DataFrame([{"ticker": "NEUTRAL", "close": 100, "ma50": 90}])
        context = pd.DataFrame([{
            "ticker": "NEUTRAL", "market_structure": "range", "smc_zone": "equilibrium",
            "momentum20": 0, "momentum60": 0, "volume_ratio20": 1, "ma50_rising": False,
        }])
        result = rank_combined(pd.DataFrame(), pd.DataFrame(), trend, context, ["NEUTRAL"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["ticker"], "NEUTRAL")
        self.assertEqual(result.iloc[0]["category"], "waspada")
        self.assertEqual(result.iloc[0]["score"], 34.0)


if __name__ == "__main__":
    unittest.main()
