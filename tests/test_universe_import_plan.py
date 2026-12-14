import unittest

from src.universe.import_plan import build_stocks_import_plan


class StocksImportPlanTests(unittest.TestCase):
    def record(self, **overrides):
        row = {
            "stock_code": "ABCD",
            "stock_name": "PT ABCD Tbk",
            "listing_board": "Utama",
            "instrument_type": "ORDINARY_SHARE",
            "instrument_type_status": "ORDINARY_SHARE_VERIFIED",
            "ordinary_share_verified": True,
            "listing_status": "ACTIVE_LISTED",
            "listing_status_verified": True,
            "trading_status": "TRADING",
        }
        row.update(overrides)
        return row

    def test_only_verified_ordinary_active_listed_rows_are_proposed(self):
        valid = self.record()
        unknown = self.record(
            stock_code="EFGH",
            instrument_type_status="SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN",
            ordinary_share_verified=False,
        )
        plan = build_stocks_import_plan([valid, unknown])
        self.assertEqual(plan["approved_row_count"], 1)
        self.assertEqual(plan["rows"][0]["stock_code"], "ABCD")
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

    def test_unknown_class_is_excluded_not_promoted(self):
        row = self.record(
            instrument_type=None,
            instrument_type_status="REVIEW_REQUIRED",
            ordinary_share_verified=False,
        )
        plan = build_stocks_import_plan([row])
        self.assertEqual(plan["rows"], [])
        self.assertEqual(plan["excluded_count"], 1)


if __name__ == "__main__":
    unittest.main()
