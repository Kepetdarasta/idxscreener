import unittest

from src.universe.evidence import validate_security_evidence_record


def evidence():
    return {
        "publisher": "IDX",
        "source_url": "https://www.idx.co.id/example",
        "document_title": "Official issuer disclosure",
        "retrieved_on": "2026-12-14",
        "effective_date": "2026-12-01",
        "reference": "Page 4, share capital section",
        "reviewer": "manual-review",
        "security_identifier": "TEST-ISIN-ABCD",
    }


class SecurityEvidenceTests(unittest.TestCase):
    def test_valid_ordinary_share_and_active_listing(self):
        result = validate_security_evidence_record({
            "stock_code": "ABCD",
            "instrument_class": "ORDINARY_SHARE",
            "listing_status": "ACTIVE_LISTED",
            "trading_status": "SUSPENDED",
            "class_evidence": evidence(),
            "listing_evidence": evidence(),
            "trading_evidence": evidence(),
        })
        self.assertTrue(result["instrument_class_verified"])
        self.assertEqual(result["instrument_type"], "ORDINARY_SHARE")
        self.assertEqual(result["instrument_type_status"], "ORDINARY_SHARE_VERIFIED")
        self.assertTrue(result["ordinary_share_verified"])
        self.assertTrue(result["listing_status_verified"])
        self.assertEqual(result["trading_status"], "SUSPENDED")
        self.assertTrue(result["trading_status_verified"])

    def test_rejects_trading_status_without_provenance(self):
        with self.assertRaisesRegex(ValueError, "trading evidence must be an object"):
            validate_security_evidence_record({
                "stock_code": "ABCD",
                "trading_status": "SUSPENDED",
            })

    def test_unknown_trading_status_does_not_claim_verification(self):
        result = validate_security_evidence_record({
            "stock_code": "ABCD",
            "trading_status": "UNKNOWN",
        })
        self.assertFalse(result["trading_status_verified"])

    def test_class_evidence_requires_full_provenance(self):
        with self.assertRaisesRegex(ValueError, "class evidence missing"):
            validate_security_evidence_record({
                "stock_code": "ABCD",
                "instrument_class": "ORDINARY_SHARE",
                "listing_status": "UNKNOWN",
                "class_evidence": {"publisher": "KSEI"},
            })

    def test_unknown_can_remain_pending(self):
        result = validate_security_evidence_record({"stock_code": "ABCD"})
        self.assertFalse(result["instrument_class_verified"])
        self.assertIsNone(result["instrument_type"])
        self.assertEqual(result["instrument_type_status"], "REVIEW_REQUIRED")
        self.assertFalse(result["ordinary_share_verified"])
        self.assertFalse(result["listing_status_verified"])

    def test_rejects_invalid_dates(self):
        bad = evidence()
        bad["effective_date"] = "not-a-date"
        with self.assertRaisesRegex(ValueError, "dates must"):
            validate_security_evidence_record({
                "stock_code": "ABCD",
                "instrument_class": "ORDINARY_SHARE",
                "class_evidence": bad,
            })

    def test_rejects_invalid_status(self):
        with self.assertRaisesRegex(ValueError, "invalid trading_status"):
            validate_security_evidence_record({
                "stock_code": "ABCD", "trading_status": "HALTED_MAYBE"
            })

    def test_requires_listing_evidence_for_active_listing(self):
        with self.assertRaisesRegex(ValueError, "listing evidence"):
            validate_security_evidence_record({
                "stock_code": "ABCD", "listing_status": "ACTIVE_LISTED"
            })


if __name__ == "__main__":
    unittest.main()
