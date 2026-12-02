import unittest

from src.data_quality.ohlcv import estimate_traded_value, validate_ohlcv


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

    def test_reject_invalid_estimate_inputs(self):
        with self.assertRaises(ValueError):
            estimate_traded_value(0, 100)


if __name__ == "__main__":
    unittest.main()
