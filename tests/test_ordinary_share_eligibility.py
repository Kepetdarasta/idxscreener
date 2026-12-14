import unittest

from src.universe.eligibility import (
    build_verified_ordinary_allowlist,
    is_verified_ordinary_share,
)


class OrdinaryShareEligibilityTests(unittest.TestCase):
    def test_admits_only_explicitly_verified_active_ordinary_share(self):
        valid = {
            "stock_code": "ABCD",
            "instrument_type": "ORDINARY_SHARE",
            "instrument_type_status": "ORDINARY_SHARE_VERIFIED",
            "ordinary_share_verified": True,
            "listing_status": "ACTIVE_LISTED",
            "listing_status_verified": True,
        }
        self.assertTrue(is_verified_ordinary_share(valid))
        result = build_verified_ordinary_allowlist([valid])
        self.assertEqual(result["eligible_stock_codes"], ["ABCD"])
        self.assertEqual(result["excluded_count"], 0)

    def test_ksei_match_alone_is_not_eligible(self):
        record = {
            "stock_code": "EFGH",
            "instrument_type_status": "SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN",
            "ordinary_share_verified": False,
            "listing_status": "UNVERIFIED",
        }
        self.assertFalse(is_verified_ordinary_share(record))
        result = build_verified_ordinary_allowlist([record])
        self.assertEqual(result["eligible_stock_codes"], [])
        self.assertEqual(result["excluded_count"], 1)

    def test_rejects_suspended_or_unverified_listing(self):
        base = {
            "stock_code": "IJKL",
            "instrument_type": "ORDINARY_SHARE",
            "instrument_type_status": "ORDINARY_SHARE_VERIFIED",
            "ordinary_share_verified": True,
            "listing_status": "SUSPENDED",
            "listing_status_verified": True,
        }
        self.assertFalse(is_verified_ordinary_share(base))

    def test_rejects_duplicate_codes(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build_verified_ordinary_allowlist([
                {"stock_code": "ABCD"}, {"stock_code": "abcd"}
            ])

    def test_rejects_missing_code(self):
        with self.assertRaisesRegex(ValueError, "missing stock_code"):
            build_verified_ordinary_allowlist([{}])


if __name__ == "__main__":
    unittest.main()
