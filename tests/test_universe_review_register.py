import csv
import tempfile
import unittest
from pathlib import Path

from src.universe.review_register import (
    build_review_register_dry_run,
    load_review_register,
)


class ReviewRegisterTests(unittest.TestCase):
    def write_csv(self, path, headers, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)

    def test_pending_register_is_read_only_and_approves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            self.write_csv(path, [
                "stock_code", "instrument_type", "ordinary_share_verified",
                "listing_status", "listing_status_verified", "trading_status",
            ], [{
                "stock_code": "ABCD", "instrument_type": "", "ordinary_share_verified": "false",
                "listing_status": "", "listing_status_verified": "false", "trading_status": "UNKNOWN",
            }])
            report = build_review_register_dry_run(path)
            self.assertEqual(report["candidate_count"], 1)
            self.assertEqual(report["plan"]["approved_row_count"], 0)
            self.assertFalse(report["database_write_performed"])
            self.assertFalse(report["plan"]["database_write_performed"])

    def test_flat_evidence_fields_are_mapped_to_nested_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            fields = [
                "stock_code", "instrument_type", "ordinary_share_verified",
                "class_evidence_publisher", "class_evidence_security_identifier", "class_evidence_source_url",
                "class_evidence_document_title", "class_evidence_retrieved_on",
                "class_evidence_effective_date", "class_evidence_reference",
                "class_evidence_reviewer", "listing_status", "listing_status_verified",
                "trading_status",
            ]
            row = {
                "stock_code": "ABCD", "instrument_type": "ORDINARY_SHARE",
                "ordinary_share_verified": "true", "class_evidence_publisher": "IDX",
                "class_evidence_security_identifier": "ISIN-ID-EXAMPLE",
                "class_evidence_source_url": "https://idx.co.id/source",
                "class_evidence_document_title": "Security class", "class_evidence_retrieved_on": "2026-12-14",
                "class_evidence_effective_date": "2026-12-01", "class_evidence_reference": "ABCD",
                "class_evidence_reviewer": "reviewer", "listing_status": "UNKNOWN",
                "listing_status_verified": "false", "trading_status": "UNKNOWN",
            }
            self.write_csv(path, fields, [row])
            record = load_review_register(path)[0]
            self.assertEqual(record["class_evidence"]["publisher"], "IDX")
            self.assertEqual(record["class_evidence"]["security_identifier"], "ISIN-ID-EXAMPLE")
            self.assertEqual(record["instrument_class"], "ORDINARY_SHARE")

    def test_metadata_is_joined_by_code_and_not_row_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            register = Path(tmp) / "register.csv"
            metadata = Path(tmp) / "metadata.csv"
            self.write_csv(register, ["stock_code", "trading_status"], [
                {"stock_code": "BBBB", "trading_status": "UNKNOWN"},
                {"stock_code": "AAAA", "trading_status": "UNKNOWN"},
            ])
            self.write_csv(metadata, ["stock_code", "stock_name", "listing_board"], [
                {"stock_code": "AAAA", "stock_name": "PT A Tbk", "listing_board": "Utama"},
                {"stock_code": "BBBB", "stock_name": "PT B Tbk", "listing_board": "Pengembangan"},
            ])
            records = load_review_register(register, metadata)
            self.assertEqual(records[0]["stock_name"], "PT B Tbk")
            self.assertEqual(records[1]["listing_board"], "Utama")
            report = build_review_register_dry_run(register, metadata)
            self.assertEqual(report["metadata"]["matched_candidate_count"], 2)
            self.assertEqual(report["metadata"]["missing_stock_name_count"], 0)
            self.assertEqual(report["metadata"]["missing_listing_board_count"], 0)

    def test_duplicate_codes_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            self.write_csv(path, ["stock_code"], [
                {"stock_code": "ABCD"}, {"stock_code": "abcd"},
            ])
            with self.assertRaisesRegex(ValueError, "duplicate stock_code"):
                load_review_register(path)

    def test_boolean_columns_are_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv"
            self.write_csv(path, ["stock_code", "ordinary_share_verified"], [
                {"stock_code": "ABCD", "ordinary_share_verified": "yes"},
            ])
            with self.assertRaisesRegex(ValueError, "exactly true or false"):
                load_review_register(path)


    def test_repository_945_candidate_snapshot_fails_closed(self):
        root = Path(__file__).resolve().parents[1]
        register = root / "data/universe/idx_security_evidence_review_register_20261219.csv"
        metadata = root / "data/universe/idx_company_metadata_20261219_reconciled.csv"
        report = build_review_register_dry_run(register, metadata)

        self.assertEqual(report["candidate_count"], 945)
        self.assertEqual(report["plan"]["candidate_count"], 945)
        self.assertEqual(report["plan"]["approved_row_count"], 0)
        self.assertEqual(report["plan"]["excluded_count"], 945)
        self.assertEqual(report["metadata"]["matched_candidate_count"], 945)
        self.assertEqual(report["metadata"]["missing_stock_name_count"], 0)
        self.assertEqual(report["metadata"]["missing_listing_board_count"], 2)
        self.assertFalse(report["database_write_performed"])
        self.assertFalse(report["plan"]["database_write_performed"])


if __name__ == "__main__":
    unittest.main()
