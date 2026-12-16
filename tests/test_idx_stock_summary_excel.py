import csv
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from src.universe.idx_stock_summary_excel import (
    EXPECTED_HEADERS,
    parse_indonesian_date,
    read_idx_stock_summary_xlsx,
)


class IdxStockSummaryExcelTests(unittest.TestCase):
    def make_files(self, directory, rows):
        xlsx = Path(directory) / "stock-summary.xlsx"
        csv_path = Path(directory) / "baseline.csv"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Sheet1"
        sheet.append(EXPECTED_HEADERS)
        for row in rows:
            sheet.append(row)
        workbook.save(xlsx)
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["stock_code"])
            writer.writerows([["AALI"], ["ABBA"], ["DELIST?"]])
        return xlsx, csv_path

    def row(self, code, date="16 Des 2026", volume=100, frequency=5):
        values = {
            "No": 1, "Kode Saham": code, "Nama Perusahaan": f"{code} Tbk",
            "Remarks": "", "Sebelumnya": 100, "Open Price": 100,
            "Tanggal Perdagangan Terakhir": date, "First Trade": 100,
            "Tertinggi": 110, "Terendah": 95, "Penutupan": 105,
            "Selisih": 5, "Volume": volume, "Nilai": 10000,
            "Frekuensi": frequency, "Index Individual": 1, "Offer": 105,
            "Offer Volume": 10, "Bid": 100, "Bid Volume": 20,
            "Listed Shares": 1000000, "Tradeble Shares": 900000,
            "Weight For Index": 1000, "Foreign Sell": 10, "Foreign Buy": 20,
            "Non Regular Volume": 0, "Non Regular Value": 0,
            "Non Regular Frequency": 0,
        }
        return [values[h] for h in EXPECTED_HEADERS]

    def test_parse_indonesian_date(self):
        self.assertEqual(parse_indonesian_date("16 Des 2026"), "2026-12-16")

    def test_reconcile_is_fail_closed_and_does_not_infer_delisting(self):
        with tempfile.TemporaryDirectory() as directory:
            xlsx, baseline = self.make_files(directory, [
                self.row("AALI"), self.row("ABBA", volume=0, frequency=0),
                self.row("NEW1"),
            ])
            result = read_idx_stock_summary_xlsx(xlsx, candidate_csv_path=baseline)
            self.assertEqual(result["row_count"], 3)
            self.assertEqual(result["matched_baseline_codes"], ["AALI", "ABBA"])
            self.assertEqual(result["new_codes_quarantined"], ["NEW1"])
            self.assertEqual(result["baseline_codes_absent_from_daily_export"], ["DELIST?"])
            self.assertIn("NOT evidence of delisting", result["delisting_policy"])
            self.assertFalse(result["database_write_performed"])
            self.assertEqual(result["rows"][1]["volume"], 0.0)

    def test_reject_duplicate_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            xlsx, baseline = self.make_files(directory, [self.row("AALI"), self.row("AALI")])
            with self.assertRaisesRegex(ValueError, "Duplicate Kode Saham"):
                read_idx_stock_summary_xlsx(xlsx, candidate_csv_path=baseline)

    def test_reject_mixed_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            xlsx, baseline = self.make_files(directory, [
                self.row("AALI", "16 Des 2026"), self.row("ABBA", "15 Des 2026"),
            ])
            with self.assertRaisesRegex(ValueError, "Mixed or missing trading dates"):
                read_idx_stock_summary_xlsx(xlsx, candidate_csv_path=baseline)

    def test_reject_header_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            xlsx, baseline = self.make_files(directory, [self.row("AALI")])
            workbook = Workbook()
            workbook.active.append(["wrong", *EXPECTED_HEADERS[1:]])
            workbook.save(xlsx)
            with self.assertRaisesRegex(ValueError, "Unexpected IDX Excel headers"):
                read_idx_stock_summary_xlsx(xlsx, candidate_csv_path=baseline)


if __name__ == "__main__":
    unittest.main()
