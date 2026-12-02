import unittest

from src.data_quality.ohlcv import estimate_traded_value, validate_ohlcv
from etl_pipeline import _save_ohlcv_quality_events
from unittest.mock import patch


class TestOHLCVQuality(unittest.TestCase):
    def test_valid_ohlcv(self):
        self.assertEqual(validate_ohlcv(100, 110, 95, 105, 1000), (True, None))

    def test_reject_invalid_high(self):
        valid, reason = validate_ohlcv(100, 99, 95, 105, 1000)
        self.assertFalse(valid)
        self.assertEqual(reason, "high_below_ohlc")

    def test_reject_negative_volume(self):
        valid, reason = validate_ohlcv(100, 110, 95, 105, -1)
        self.assertFalse(valid)
        self.assertEqual(reason, "invalid_volume")

    def test_estimated_value_uses_shares(self):
        self.assertEqual(estimate_traded_value(1000, 100), 100000)


    def test_quality_events_are_persisted(self):
        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class Connection:
            def __init__(self):
                self.commits = 0

            def cursor(self):
                return Cursor()

            def commit(self):
                self.commits += 1

        conn = Connection()
        event = ("daily_ohlcv", "BBCA", None, "yahoo_finance",
                 "warning", "no_bar_for_trade_date", "{}")
        with patch("psycopg2.extras.execute_values") as insert:
            _save_ohlcv_quality_events(conn, [event])

        insert.assert_called_once()
        self.assertEqual(insert.call_args.args[2], [event])
        self.assertEqual(conn.commits, 0)  # transaction owner commits after all related writes

    def test_reject_invalid_estimate_inputs(self):
        with self.assertRaises(ValueError):
            estimate_traded_value(0, 100)


if __name__ == "__main__":
    unittest.main()
