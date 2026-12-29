import unittest
from datetime import datetime, timezone

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance


class MarketDataContractTests(unittest.TestCase):
    def test_neon_provenance_keeps_unverified_fields_unknown(self):
        p = SourceProvenance.neon_staging_daily(
            datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(p.source, "neon_staging_daily_ohlcv")
        self.assertEqual(p.price_adjustment, "unknown")
        self.assertEqual(p.volume_unit, "unknown")

    def test_yahoo_price_adjustment_unknown_and_volume_in_shares(self):
        p = SourceProvenance.yahoo_daily()
        self.assertEqual(p.price_adjustment, "unknown")
        self.assertEqual(p.volume_unit, "shares")
        self.assertTrue(p.volume_unit_evidence)

    def test_naive_fetch_timestamp_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            SourceProvenance(source="test", fetched_at=datetime(2026, 12, 17))

    def test_known_volume_unit_requires_evidence(self):
        with self.assertRaisesRegex(ValueError, "requires explicit evidence"):
            SourceProvenance(
                source="test",
                fetched_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
                volume_unit="lots",
            )

    def test_batch_rejects_case_colliding_ticker_keys(self):
        with self.assertRaisesRegex(ValueError, "collide"):
            CanonicalOhlcvBatch(
                bars={"bbca": object(), "BBCA": object()},
                provenance=SourceProvenance.yahoo_daily(),
            )


if __name__ == "__main__":
    unittest.main()
