import unittest
from datetime import datetime, timezone

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance


class MarketDataContractTests(unittest.TestCase):
    def test_yahoo_policy_marks_adjusted_prices_and_unknown_volume_unit(self):
        provenance = SourceProvenance.yahoo_daily(
            datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(provenance.source, "yahoo_finance")
        self.assertEqual(provenance.price_adjustment, "adjusted")
        self.assertEqual(provenance.volume_unit, "unknown")
        self.assertIsNone(provenance.volume_unit_evidence)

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

    def test_verified_volume_unit_requires_and_accepts_evidence(self):
        provenance = SourceProvenance(
            source="exchange_file",
            fetched_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
            volume_unit="lots",
            volume_unit_evidence="Official source documentation, revision 1",
        )
        self.assertEqual(provenance.volume_unit, "lots")

    def test_invalid_adjustment_policy_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "price_adjustment"):
            SourceProvenance(
                source="test",
                fetched_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
                price_adjustment="mixed",
            )

    def test_batch_rejects_case_colliding_ticker_keys(self):
        with self.assertRaisesRegex(ValueError, "collide"):
            CanonicalOhlcvBatch(
                bars={"bbca": object(), "BBCA": object()},
                provenance=SourceProvenance.yahoo_daily(
                    datetime(2026, 12, 17, tzinfo=timezone.utc)
                ),
            )


if __name__ == "__main__":
    unittest.main()
