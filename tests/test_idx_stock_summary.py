import unittest
from datetime import datetime, timezone

from src.universe.idx_stock_summary import (
    assemble_stock_summary_pages,
    extract_stock_summary_page,
    normalize_stock_summary_row,
)


def page(start, rows, total=2, filtered=2, length=1):
    return {
        "start": start,
        "length": length,
        "recordsTotal": total,
        "recordsFiltered": filtered,
        "data": rows,
    }


class IdxStockSummaryParserTests(unittest.TestCase):
    def setUp(self):
        self.retrieved_at = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)

    def row(self, code="ABCD", market_date="20261214", **extra):
        result = {
            "StockCode": code,
            "StockName": "PT Contoh Tbk",
            "Date": market_date,
            "LastTradingDate": "20261214",
            "Volume": 125000,
            "Value": 987654321,
            "Frequency": 42,
            "ListedShares": 1000000000,
            "TradebleShares": 700000000,
            "Remarks": "",
            "DelistingDate": "",
        }
        result.update(extra)
        return result

    def test_extracts_valid_page_and_metadata(self):
        rows, meta = extract_stock_summary_page(page(0, [self.row()], total=1, filtered=1))
        self.assertEqual(len(rows), 1)
        self.assertEqual(meta["start"], 0)
        self.assertEqual(meta["recordsFiltered"], 1)

    def test_normalizes_market_observation_and_preserves_raw_fields(self):
        normalized = normalize_stock_summary_row(self.row(), retrieved_at=self.retrieved_at)
        self.assertEqual(normalized["stock_code"], "ABCD")
        self.assertEqual(normalized["market_date"], "2026-12-14")
        self.assertEqual(normalized["last_trading_date"], "2026-12-14")
        self.assertEqual(normalized["volume"], 125000.0)
        self.assertEqual(normalized["listed_shares"], 1000000000.0)
        self.assertEqual(normalized["tradeable_shares"], 700000000.0)
        self.assertIn("TradebleShares", normalized["source_fields"])
        self.assertEqual(normalized["instrument_type"] if "instrument_type" in normalized else None, None)
        self.assertEqual(normalized["retrieved_at"], self.retrieved_at.isoformat())

    def test_optional_numeric_fields_remain_null_not_zero(self):
        row = self.row()
        row["Volume"] = None
        normalized = normalize_stock_summary_row(row, retrieved_at=self.retrieved_at)
        self.assertIsNone(normalized["volume"])

    def test_rejects_naive_retrieval_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            normalize_stock_summary_row(self.row(), retrieved_at=datetime(2026, 12, 15))

    def test_rejects_missing_required_row_field(self):
        row = self.row()
        del row["Date"]
        with self.assertRaisesRegex(ValueError, "missing Date"):
            extract_stock_summary_page(page(0, [row], total=1, filtered=1))

    def test_rejects_html_or_unknown_envelope(self):
        with self.assertRaisesRegex(ValueError, "object"):
            extract_stock_summary_page("<html>challenge</html>")

    def test_rejects_invalid_numeric_value(self):
        row = self.row(Volume="not-a-number")
        with self.assertRaisesRegex(ValueError, "Invalid numeric field Volume"):
            normalize_stock_summary_row(row, retrieved_at=self.retrieved_at)

    def test_rejects_invalid_market_date(self):
        row = self.row(market_date="not-a-date")
        with self.assertRaisesRegex(ValueError, "Unsupported Stock Summary date"):
            normalize_stock_summary_row(row, retrieved_at=self.retrieved_at)

    def test_rejects_non_finite_numeric_value(self):
        row = self.row(Volume="NaN")
        with self.assertRaisesRegex(ValueError, "Non-finite numeric field Volume"):
            normalize_stock_summary_row(row, retrieved_at=self.retrieved_at)

    def test_rejects_market_date_drift_between_pages(self):
        with self.assertRaisesRegex(ValueError, "market date changed"):
            assemble_stock_summary_pages([
                page(0, [self.row("AAA", "20261214")]),
                page(1, [self.row("BBB", "20261215")]),
            ])

    def test_rejects_invalid_ticker(self):
        with self.assertRaisesRegex(ValueError, "Invalid StockCode"):
            normalize_stock_summary_row(self.row("AB CD"), retrieved_at=self.retrieved_at)

    def test_assembles_contiguous_pages(self):
        pages = [
            page(0, [self.row("AAA")]),
            page(1, [self.row("BBB")]),
        ]
        rows = assemble_stock_summary_pages(pages)
        self.assertEqual([row["StockCode"] for row in rows], ["AAA", "BBB"])

    def test_rejects_page_gap(self):
        with self.assertRaisesRegex(ValueError, "not contiguous"):
            assemble_stock_summary_pages([
                page(0, [self.row("AAA")], total=3, filtered=3),
                page(2, [self.row("BBB")], total=3, filtered=3),
            ])

    def test_rejects_duplicate_ticker_across_pages(self):
        with self.assertRaisesRegex(ValueError, "Duplicate Stock Summary ticker"):
            assemble_stock_summary_pages([
                page(0, [self.row("AAA")]),
                page(1, [self.row("aaa")]),
            ])

    def test_rejects_changed_totals(self):
        with self.assertRaisesRegex(ValueError, "totals changed"):
            assemble_stock_summary_pages([
                page(0, [self.row("AAA")]),
                page(1, [self.row("BBB")], total=3, filtered=3),
            ])

    def test_rejects_incomplete_snapshot(self):
        with self.assertRaisesRegex(ValueError, "Incomplete Stock Summary pages"):
            assemble_stock_summary_pages([
                page(0, [self.row("AAA")], total=3, filtered=3),
                page(1, [self.row("BBB")], total=3, filtered=3),
            ])

    def test_rejects_zero_length_page(self):
        with self.assertRaisesRegex(ValueError, "length must be greater"):
            extract_stock_summary_page({
                "start": 0, "length": 0, "recordsTotal": 1,
                "recordsFiltered": 1, "data": [self.row()],
            })


if __name__ == "__main__":
    unittest.main()
