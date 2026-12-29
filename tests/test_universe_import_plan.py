import unittest

from src.universe.import_plan import build_stocks_import_plan


class StocksImportPlanTests(unittest.TestCase):
    def evidence(self):
        return {
            "publisher": "IDX",
            "source_url": "https://www.idx.co.id/example",
            "document_title": "Official issuer disclosure",
            "retrieved_on": "2026-12-14",
            "effective_date": "2026-12-01",
            "reference": "Share class / listing status",
            "reviewer": "manual-review",
            "security_identifier": "TEST-ISIN-ABCD",
        }

    def record(self, **overrides):
        row = {
            "stock_code": "ABCD",
            "stock_name": "PT ABCD Tbk",
            "listing_board": "Utama",
            "instrument_class": "ORDINARY_SHARE",
            "class_evidence": self.evidence(),
            "listing_status": "ACTIVE_LISTED",
            "listing_evidence": self.evidence(),
            "trading_status": "TRADING",
            "trading_evidence": self.evidence(),
        }
        row.update(overrides)
        return row

    def test_only_verified_ordinary_active_listed_rows_are_proposed(self):
        valid = self.record()
        unknown = self.record(
            stock_code="EFGH",
            instrument_class="UNKNOWN",
            class_evidence=None,
        )
        plan = build_stocks_import_plan([valid, unknown])
        self.assertEqual(plan["approved_row_count"], 1)
        self.assertEqual(plan["rows"][0]["stock_code"], "ABCD")
        self.assertEqual(plan["rows"][0]["board"], "MAIN")
        self.assertTrue(plan["rows"][0]["instrument_type_verified"])
        self.assertFalse(plan["rows"][0]["special_monitoring_status"])
        self.assertFalse(plan["database_write_performed"])
        self.assertEqual(plan["operation"], "PROPOSED_UPSERT_ONLY")

    def test_suspended_but_listed_ordinary_share_stays_in_plan(self):
        row = self.record(stock_code="IJKL", trading_status="SUSPENDED")
        plan = build_stocks_import_plan([row])
        self.assertEqual(plan["rows"][0]["stock_code"], "IJKL")
        self.assertEqual(plan["suspended_master_members"], ["IJKL"])

    def test_missing_name_rejected_for_verified_record(self):
        row = self.record(stock_name="")
        with self.assertRaisesRegex(ValueError, "missing stock_name"):
            build_stocks_import_plan([row])

    def test_spoofed_verified_flags_without_evidence_are_rejected(self):
        row = {
            "stock_code": "FAKE",
            "stock_name": "PT Fake Tbk",
            "listing_board": "Utama",
            "instrument_class": "UNKNOWN",
            "listing_status": "UNKNOWN",
            "trading_status": "UNKNOWN",
            # These caller-supplied flags must never bypass evidence validation.
            "instrument_type": "ORDINARY_SHARE",
            "instrument_type_status": "ORDINARY_SHARE_VERIFIED",
            "ordinary_share_verified": True,
            "listing_status_verified": True,
        }
        plan = build_stocks_import_plan([row])
        self.assertEqual(plan["approved_row_count"], 0)
        self.assertEqual(plan["rows"], [])

    def test_unknown_class_is_excluded_not_promoted(self):
        row = self.record(
            instrument_class="UNKNOWN",
            class_evidence=None,
        )
        plan = build_stocks_import_plan([row])
        self.assertEqual(plan["rows"], [])
        self.assertEqual(plan["excluded_count"], 1)

    def test_special_monitoring_is_not_misclassified_as_listing_board(self):
        row = self.record(stock_code="WXYZ", listing_board="Pemantauan Khusus")
        plan = build_stocks_import_plan([row])
        self.assertIsNone(plan["rows"][0]["board"])
        self.assertTrue(plan["rows"][0]["special_monitoring_status"])

    def test_unknown_listing_board_is_rejected(self):
        row = self.record(stock_code="WXYZ", listing_board="Unknown Board")
        with self.assertRaisesRegex(ValueError, "unsupported IDX listing board"):
            build_stocks_import_plan([row])

if __name__ == "__main__":
    unittest.main()
