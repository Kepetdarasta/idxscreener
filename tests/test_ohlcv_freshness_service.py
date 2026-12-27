import unittest
from datetime import datetime, timezone

import pandas as pd

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance
from src.data.ohlcv_freshness_service import build_staging_freshness_report


def make_batch(source="neon_staging_daily_ohlcv"):
    bars = {
        "BBCA": pd.DataFrame(
            {
                "Open": [10.0], "High": [11.0], "Low": [9.0],
                "Close": [10.5], "Volume": [100.0],
            },
            index=pd.to_datetime(["2026-12-22"]),
        )
    }
    provenance = SourceProvenance(
        source=source,
        fetched_at=datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc),
        source_version="test",
    )
    return CanonicalOhlcvBatch(bars=bars, provenance=provenance)


class OhlcvFreshnessServiceTests(unittest.TestCase):
    def test_explicitly_selects_staging_and_passes_date_and_approved_tickers(self):
        calls = []

        def fake_fetcher(tickers, **kwargs):
            calls.append((tickers, kwargs))
            return make_batch()

        report = build_staging_freshness_report(
            "2026-12-22", ["bbca", "BBRI", "BBCA"], fetcher=fake_fetcher
        )

        self.assertEqual(calls, [(
            ["BBCA", "BBRI"],
            {
                "source": "neon_staging",
                "start_date": None,
                "end_date": "2026-12-22",
            },
        )])
        self.assertEqual(report["source"], "neon_staging_daily_ohlcv")
        self.assertEqual(report["expected_ticker_count"], 2)
        self.assertEqual(report["fresh_ticker_count"], 1)
        self.assertTrue(report["read_only"])
        self.assertEqual(report["calendar_source"], "Peng-00171/BEI.POP/09-2025")

    def test_rejects_yahoo_or_other_source_provenance_without_retry(self):
        calls = []

        def fake_fetcher(tickers, **kwargs):
            calls.append(kwargs["source"])
            return make_batch(source="yahoo_finance")

        with self.assertRaisesRegex(ValueError, "STAGING provenance only"):
            build_staging_freshness_report(
                "2026-12-22", ["BBCA"], fetcher=fake_fetcher
            )
        self.assertEqual(calls, ["neon_staging"])

    def test_rejects_noncanonical_fetcher_result(self):
        with self.assertRaisesRegex(TypeError, "CanonicalOhlcvBatch"):
            build_staging_freshness_report(
                "2026-12-22", ["BBCA"], fetcher=lambda *a, **k: {}
            )

    def test_requires_explicit_approved_ticker_list(self):
        with self.assertRaisesRegex(ValueError, "approved_tickers"):
            build_staging_freshness_report("2026-12-22", [], fetcher=lambda *a, **k: None)

    def test_requires_authoritative_date_input(self):
        with self.assertRaisesRegex(ValueError, "valid date"):
            build_staging_freshness_report("not-a-date", ["BBCA"], fetcher=lambda *a, **k: None)

    def test_rejects_weekend_before_fetch(self):
        calls = []
        with self.assertRaisesRegex(ValueError, "WEEKEND"):
            build_staging_freshness_report(
                "2026-12-27", ["BBCA"],
                fetcher=lambda *a, **k: calls.append("called"),
            )
        self.assertEqual(calls, [])

    def test_rejects_exchange_holiday_before_fetch(self):
        calls = []
        with self.assertRaisesRegex(ValueError, "EXCHANGE_HOLIDAY"):
            build_staging_freshness_report(
                "2027-01-05", ["BBCA"],
                fetcher=lambda *a, **k: calls.append("called"),
            )
        self.assertEqual(calls, [])

    def test_rejects_unsupported_calendar_year_before_fetch(self):
        calls = []
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_CALENDAR"):
            build_staging_freshness_report(
                "2028-01-03", ["BBCA"],
                fetcher=lambda *a, **k: calls.append("called"),
            )
        self.assertEqual(calls, [])

    def test_accepts_valid_2027_exchange_date(self):
        calls = []

        def fake_fetcher(tickers, **kwargs):
            calls.append(kwargs)
            return make_batch()

        report = build_staging_freshness_report(
            "2027-01-04", ["BBCA"], fetcher=fake_fetcher
        )
        self.assertEqual(calls[0]["end_date"], "2027-01-04")
        self.assertEqual(report["calendar_source"], "Peng-00169/BEI.POP/09-2026")

    def test_no_fetch_or_write_callback_is_exposed(self):
        # The only injected side-effect boundary is a fetcher; this module
        # exposes no writer, migration, ETL, or database mutation callback.
        self.assertNotIn("writer", build_staging_freshness_report.__code__.co_varnames)
        self.assertNotIn("write", build_staging_freshness_report.__code__.co_varnames)


if __name__ == "__main__":
    unittest.main()
