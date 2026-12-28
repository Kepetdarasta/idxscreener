import unittest
from datetime import datetime, timezone

from src.universe.idx_stock_summary_workbook import parse_stock_summary_workbook


def row(code="AALI", number=1, last_trading_date="18 Dec 2026", volume=391100):
    return {
        "No": number,
        "Stock Code": code,
        "Company Name": "Astra Agro Lestari Tbk.",
        "Remarks": "--MO113EM00B00D232------------",
        "Previous": 9475,
        "Open Price": 9500,
        "Last Trading Date": last_trading_date,
        "First Trade": 9525,
        "High": 9525,
        "Low": 9400,
        "Close": 9425,
        "Change": -50,
        "Volume": volume,
        "Value": 3699670000,
        "Frequency": 471,
        "Index Individual": 765.7,
        "Offer": 9425,
        "Offer Volume": 7400,
        "Bid": 9400,
        "Bid Volume": 13900,
        "Listed Shares": 1924688333,
        "Tradeble Shares": 1924688333,
        "Weight For Index": 390134325,
        "Foreign Sell": 258800,
        "Foreign Buy": 148500,
        "Non Regular Volume": 158400,
        "Non Regular Value": 1492920000,
        "Non Regular Frequency": 1,
    }


def indonesian_row(code="AALI", number=1, volume=391100):
    labels = {
        "Stock Code": "Kode Saham",
        "Company Name": "Nama Perusahaan",
        "Last Trading Date": "Tanggal Perdagangan Terakhir",
        "Previous": "Sebelumnya",
        "High": "Tertinggi",
        "Low": "Terendah",
        "Close": "Penutupan",
        "Change": "Selisih",
        "Value": "Nilai",
        "Frequency": "Frekuensi",
    }
    source = row(code=code, number=number, last_trading_date="16 Des 2026", volume=volume)
    return {labels.get(key, key): value for key, value in source.items()}


class IdxStockSummaryWorkbookParserTests(unittest.TestCase):
    def setUp(self):
        self.retrieved_at = datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc)

    def parse(self, rows):
        return parse_stock_summary_workbook(
            rows,
            snapshot_date="2026-12-18",
            source_filename="Stock Summary-20261218.xlsx",
            retrieved_at=self.retrieved_at,
        )

    def test_parses_exact_workbook_headers_and_preserves_source_fields(self):
        parsed = self.parse([row()])[0]
        self.assertEqual(parsed["stock_code"], "AALI")
        self.assertEqual(parsed["company_name"], "Astra Agro Lestari Tbk.")
        self.assertEqual(parsed["snapshot_date"], "2026-12-18")
        self.assertEqual(parsed["last_trading_date"], "2026-12-18")
        self.assertEqual(parsed["volume"], 391100)
        self.assertEqual(parsed["listed_shares"], 1924688333)
        self.assertEqual(parsed["tradeable_shares"], 1924688333)
        self.assertEqual(parsed["source_fields"]["Tradeble Shares"], 1924688333)
        self.assertEqual(parsed["source_filename"], "Stock Summary-20261218.xlsx")

    def test_parses_indonesian_workbook_headers_and_month_name(self):
        parsed = parse_stock_summary_workbook(
            [indonesian_row()],
            snapshot_date="2026-12-16",
            source_filename="Ringkasan Saham-20261216.xlsx",
            retrieved_at=self.retrieved_at,
        )[0]
        self.assertEqual(parsed["stock_code"], "AALI")
        self.assertEqual(parsed["company_name"], "Astra Agro Lestari Tbk.")
        self.assertEqual(parsed["snapshot_date"], "2026-12-16")
        self.assertEqual(parsed["last_trading_date"], "2026-12-16")
        self.assertEqual(parsed["high"], 9525)
        self.assertEqual(parsed["close"], 9425)
        self.assertEqual(parsed["value"], 3699670000)
        self.assertEqual(parsed["frequency"], 471)
        self.assertEqual(parsed["source_fields"]["Kode Saham"], "AALI")
        self.assertNotIn("Stock Code", parsed["source_fields"])

    def test_rejects_conflicting_english_and_indonesian_aliases(self):
        sample = row()
        sample["Kode Saham"] = "ABBA"
        with self.assertRaisesRegex(ValueError, "Conflicting workbook headers"):
            self.parse([sample])

    def test_snapshot_date_is_not_inferred_from_last_trading_date(self):
        parsed = self.parse([row(last_trading_date="17 Dec 2026")])[0]
        self.assertEqual(parsed["snapshot_date"], "2026-12-18")
        self.assertEqual(parsed["last_trading_date"], "2026-12-17")

    def test_preserves_zero_volume_as_zero_not_null(self):
        parsed = self.parse([row(code="ABBA", volume=0)])[0]
        self.assertEqual(parsed["volume"], 0)
        self.assertEqual(parsed["frequency"], 471)

    def test_preserves_null_optional_numeric_fields(self):
        sample = row()
        sample["Foreign Buy"] = None
        parsed = self.parse([sample])[0]
        self.assertIsNone(parsed["foreign_buy"])

    def test_preserves_public_stock_summary_foreign_buy_sell_fields_without_reinterpretation(self):
        parsed = self.parse([row()])[0]
        self.assertEqual(parsed["foreign_buy"], 148500)
        self.assertEqual(parsed["foreign_sell"], 258800)
        self.assertEqual(parsed["source_fields"]["Foreign Buy"], 148500)
        self.assertEqual(parsed["source_fields"]["Foreign Sell"], 258800)

    def test_rejects_duplicate_tickers(self):
        with self.assertRaisesRegex(ValueError, "Duplicate Stock Code"):
            self.parse([row("AALI", 1), row("aali", 2)])

    def test_rejects_duplicate_row_numbers(self):
        with self.assertRaisesRegex(ValueError, "Duplicate row number"):
            self.parse([row("AALI", 1), row("ABBA", 1)])

    def test_rejects_missing_required_header(self):
        sample = row()
        del sample["Last Trading Date"]
        with self.assertRaisesRegex(ValueError, "missing required headers"):
            self.parse([sample])

    def test_rejects_invalid_ticker(self):
        with self.assertRaisesRegex(ValueError, "Invalid Stock Code"):
            self.parse([row("AA LI")])

    def test_rejects_invalid_date(self):
        with self.assertRaisesRegex(ValueError, "Unsupported Last Trading Date"):
            self.parse([row(last_trading_date="yesterday")])

    def test_rejects_invalid_numeric_values(self):
        sample = row()
        sample["Volume"] = "not numeric"
        with self.assertRaisesRegex(ValueError, "Invalid numeric field Volume"):
            self.parse([sample])

    def test_requires_timezone_aware_retrieval_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            parse_stock_summary_workbook(
                [row()],
                snapshot_date="2026-12-18",
                source_filename="Stock Summary-20261218.xlsx",
                retrieved_at=datetime(2026, 12, 19, 7, 0),
            )

    def test_rejects_empty_workbook(self):
        with self.assertRaisesRegex(ValueError, "no data rows"):
            self.parse([])


if __name__ == "__main__":
    unittest.main()
