import unittest
from datetime import date

from src.data.ohlcv_coverage import summarize_ohlcv_coverage


class OhlcvCoverageTests(unittest.TestCase):
    def test_policy_a_separates_stored_bars_from_active_sessions(self):
        rows = [
            {"stock_code": "AAA", "trade_date": "2026-12-01", "volume": 100},
            {"stock_code": "AAA", "trade_date": "2026-12-02", "volume": 0},
            {"stock_code": "AAA", "trade_date": "2026-12-03", "volume": 50},
            {"stock_code": "BBB", "trade_date": "2026-12-03", "volume": 0},
        ]
        result = summarize_ohlcv_coverage(
            rows, screening_date=date(2026, 12, 3), full_history_min_active_sessions=2
        )
        self.assertEqual(result["candle_rows"], 4)
        self.assertEqual(result["zero_volume_rows"], 2)
        self.assertEqual(result["positive_volume_rows"], 2)
        self.assertEqual(result["active_sessions_per_stock"]["average"], 1)
        self.assertEqual(result["stocks_meeting_full_history_threshold"], 1)
        self.assertEqual(result["screen_eligible_stock_codes"], ["AAA"])

    def test_missing_exact_date_excludes_stock(self):
        result = summarize_ohlcv_coverage([
            {"stock_code": "AAA", "trade_date": "2026-12-01", "volume": 10},
            {"stock_code": "BBB", "trade_date": "2026-12-02", "volume": 10},
        ], screening_date="2026-12-02")
        self.assertEqual(result["screen_eligible_stock_codes"], ["BBB"])

    def test_duplicate_stock_date_fails_closed(self):
        rows = [
            {"stock_code": "AAA", "trade_date": "2026-12-01", "volume": 1},
            {"stock_code": "aaa", "trade_date": "2026-12-01", "volume": 2},
        ]
        with self.assertRaisesRegex(ValueError, "duplicate OHLCV key"):
            summarize_ohlcv_coverage(rows)

    def test_null_and_negative_volumes_are_not_active(self):
        result = summarize_ohlcv_coverage([
            {"stock_code": "AAA", "trade_date": "2026-12-01", "volume": None},
            {"stock_code": "BBB", "trade_date": "2026-12-01", "volume": -1},
        ])
        self.assertEqual(result["null_volume_rows"], 1)
        self.assertEqual(result["negative_volume_rows"], 1)
        self.assertEqual(result["screen_eligible_stock_codes"], [])

    def test_empty_input_is_well_defined(self):
        result = summarize_ohlcv_coverage([])
        self.assertEqual(result["stock_count"], 0)
        self.assertIsNone(result["latest_trade_date"])
        self.assertEqual(result["screen_eligible_stock_codes"], [])


if __name__ == "__main__":
    unittest.main()
