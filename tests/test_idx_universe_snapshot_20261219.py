import csv
import unittest
from pathlib import Path

from src.universe.review_register import build_review_register_dry_run, load_review_register


ROOT = Path(__file__).resolve().parents[1]
UNIVERSE = ROOT / "data" / "universe"


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class IdxUniverseSnapshot20261219Tests(unittest.TestCase):
    # CI trigger after aligning the 2026-12-19 evidence-register CSV schema.
    def setUp(self):
        self.codes_path = UNIVERSE / "idx_universe_codes_20261219.csv"
        self.metadata_path = UNIVERSE / "idx_company_metadata_20261219_reconciled.csv"
        self.register_path = UNIVERSE / "idx_security_evidence_review_register_20261219.csv"

    def test_candidate_snapshot_is_945_unique_codes_and_adds_anda(self):
        rows = read_csv(self.codes_path)
        codes = [row["stock_code"] for row in rows]
        self.assertEqual(len(codes), 945)
        self.assertEqual(len(set(codes)), 945)
        self.assertIn("ANDA", codes)
        self.assertNotIn("GOTOM", codes)

    def test_metadata_and_register_cover_the_exact_candidate_set(self):
        candidates = {row["stock_code"] for row in read_csv(self.codes_path)}
        metadata = read_csv(self.metadata_path)
        register = read_csv(self.register_path)
        self.assertEqual({row["stock_code"] for row in metadata}, candidates)
        self.assertEqual({row["stock_code"] for row in register}, candidates)
        self.assertTrue(all(row["stock_name"].strip() for row in metadata))
        self.assertEqual(len(metadata), 945)
        self.assertEqual(len(register), 945)

    def test_all_candidates_have_evidence_and_dry_run_approves_verified_ordinary_shares(self):
        rows = read_csv(self.register_path)
        self.assertTrue(all(row["instrument_type_status"] == "ORDINARY_SHARE_VERIFIED" for row in rows))
        self.assertTrue(all(row["ordinary_share_verified"] == "true" for row in rows))
        self.assertTrue(all(row["class_evidence_security_identifier"] == row["stock_code"] for row in rows))
        self.assertTrue(all(row["class_evidence_source_url"].startswith("https://") for row in rows))
        self.assertTrue(all(row["class_evidence_reference"] for row in rows))
        self.assertTrue(all(row["listing_status"] == "ACTIVE_LISTED" for row in rows))
        self.assertTrue(all(row["listing_status_verified"] == "true" for row in rows))
        self.assertTrue(all(row["listing_evidence_publisher"] == "Indonesia Stock Exchange (IDX)" for row in rows))
        self.assertTrue(all(row["listing_evidence_source_url"] == "https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham" for row in rows))
        self.assertTrue(all(row["listing_evidence_reference"] for row in rows))

        report = build_review_register_dry_run(self.register_path, self.metadata_path)
        self.assertEqual(report["candidate_count"], 945)
        self.assertEqual(report["metadata"]["matched_candidate_count"], 945)
        self.assertEqual(report["metadata"]["missing_stock_name_count"], 0)
        self.assertEqual(report["metadata"]["missing_listing_board_count"], 2)
        self.assertEqual(report["plan"]["approved_row_count"], 945)
        self.assertEqual(report["plan"]["excluded_count"], 0)
        self.assertEqual(sum(row["special_monitoring_status"] for row in report["plan"]["rows"]), 49)
        self.assertEqual(sum(row["board"] == "MAIN" for row in report["plan"]["rows"]), 256)
        self.assertEqual(sum(row["board"] == "DEVELOPMENT" for row in report["plan"]["rows"]), 595)
        self.assertEqual(sum(row["board"] == "ACCELERATION" for row in report["plan"]["rows"]), 43)
        self.assertFalse(report["database_write_performed"])
        self.assertFalse(report["plan"]["database_write_performed"])

    def test_board_updates_are_source_bounded(self):
        metadata = {row["stock_code"]: row for row in read_csv(self.metadata_path)}
        self.assertEqual(metadata["PYFA"]["listing_board"], "Pengembangan")
        self.assertEqual(metadata["MBMA"]["listing_board"], "Utama")
        self.assertEqual(metadata["BWPT"]["listing_board"], "")
        self.assertEqual(metadata["INKP"]["listing_board"], "")
        self.assertEqual(metadata["ANDA"]["listing_board"], "Pengembangan")


if __name__ == "__main__":
    unittest.main()
