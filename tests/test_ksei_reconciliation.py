import unittest
from datetime import datetime, timezone

from src.universe.ksei_reconciliation import reconcile_ksei_shares


class KseiReconciliationTests(unittest.TestCase):
    def test_match_confirms_share_directory_only_not_ordinary_class(self):
        result = reconcile_ksei_shares(
            [{"stock_code": "ABCD", "stock_name": "PT Contoh Tbk"},
             {"stock_code": "EFGH", "stock_name": "PT Lain Tbk"}],
            [{"code": "ABCD", "description": "CONTOH Tbk"}],
            source_url="https://web.ksei.co.id/services/registered-securities/shares",
            retrieved_at=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(result["candidate_count"], 2)
        self.assertEqual(result["matched_share_security_count"], 1)
        self.assertEqual(result["not_found_in_ksei_shares_count"], 1)
        self.assertEqual(result["ordinary_share_verified_count"], 0)
        matched, unmatched = result["records"]
        self.assertEqual(matched["instrument_type_status"],
                         "SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN")
        self.assertFalse(matched["ordinary_share_verified"])
        self.assertEqual(unmatched["instrument_type_status"], "REVIEW_REQUIRED")
        self.assertIsNone(unmatched["evidence"])

    def test_rejects_duplicate_codes(self):
        with self.assertRaisesRegex(ValueError, "duplicate candidate"):
            reconcile_ksei_shares(
                [{"stock_code": "ABCD"}, {"stock_code": "abcd"}],
                [{"code": "ABCD"}],
                source_url="https://web.ksei.co.id/services/registered-securities/shares",
                retrieved_at=datetime(2026, 12, 14, tzinfo=timezone.utc),
            )

    def test_rejects_unofficial_source(self):
        with self.assertRaisesRegex(ValueError, "official HTTPS KSEI"):
            reconcile_ksei_shares(
                [{"stock_code": "ABCD"}], [{"code": "ABCD"}],
                source_url="https://example.com/shares",
                retrieved_at=datetime(2026, 12, 14, tzinfo=timezone.utc),
            )

    def test_rejects_naive_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            reconcile_ksei_shares(
                [{"stock_code": "ABCD"}], [{"code": "ABCD"}],
                source_url="https://web.ksei.co.id/services/registered-securities/shares",
                retrieved_at=datetime(2026, 12, 14),
            )


if __name__ == "__main__":
    unittest.main()
