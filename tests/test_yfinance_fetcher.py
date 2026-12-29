import unittest
from unittest.mock import patch

import pandas as pd

from src.data_fetcher import yfinance_fetcher as fetcher


def sample_frame(volumes=None):
    volumes = volumes or [100, 0, 200]
    dates = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    return pd.DataFrame(
        {
            "Open": [10.0, 11.0, 12.0],
            "High": [11.0, 12.0, 13.0],
            "Low": [9.0, 10.0, 11.0],
            "Close": [10.5, 11.5, 12.5],
            "Volume": volumes,
        },
        index=dates,
    )


class YahooFetcherTests(unittest.TestCase):
    def test_raw_history_preserves_zero_volume_and_has_no_features(self):
        raw = fetcher._normalize_raw_frame(sample_frame())
        self.assertEqual(len(raw), 3)
        self.assertEqual(int(raw["Volume"].iloc[1]), 0)
        self.assertEqual(list(raw.columns), fetcher.OHLCV_COLUMNS)

    def test_raw_history_preserves_invalid_rows_for_audit(self):
        frame = sample_frame()
        frame.iloc[1, frame.columns.get_loc("Close")] = None
        raw = fetcher._normalize_raw_frame(frame)
        self.assertEqual(len(raw), 3)
        self.assertTrue(pd.isna(raw["Close"].iloc[1]))

    def test_history_download_uses_explicit_exclusive_date_range_and_no_cache(self):
        frame = sample_frame()
        with patch.object(fetcher.yf, "download", return_value=frame) as download:
            result = fetcher.download_history(
                ["bbca"], start_date="2026-01-01", end_date="2026-02-01"
            )
        self.assertEqual(list(result), ["BBCA"])
        kwargs = download.call_args.kwargs
        self.assertEqual(kwargs["start"], "2026-01-01")
        self.assertEqual(kwargs["end"], "2026-02-01")
        self.assertFalse(kwargs["auto_adjust"])
        self.assertNotIn("period", kwargs)

    def test_history_rejects_invalid_date_range(self):
        with self.assertRaisesRegex(ValueError, "earlier"):
            fetcher.download_history(["BBCA"], "2026-02-01", "2026-01-01")

    def test_history_rejects_timezone_aware_dates(self):
        with self.assertRaisesRegex(ValueError, "timezone-naive"):
            fetcher.download_history(
                ["BBCA"], "2026-01-01T00:00:00+07:00", "2026-02-01"
            )

    def test_history_empty_tickers_does_not_call_yahoo(self):
        with patch.object(fetcher.yf, "download") as download:
            self.assertEqual(fetcher.download_history([], "2026-01-01", "2026-02-01"), {})
        download.assert_not_called()

    def test_cache_rejected_when_period_not_covered(self):
        frame = sample_frame()
        self.assertFalse(
            fetcher._cache_is_usable(frame, "2y", today="2026-12-21")
        )

    def test_cache_rejected_when_stale(self):
        frame = sample_frame()
        self.assertFalse(
            fetcher._cache_is_usable(frame, "1d", today="2026-12-21")
        )

    def test_cache_accepted_when_period_and_freshness_covered(self):
        dates = pd.bdate_range(end="2026-12-18", periods=260)
        frame = pd.DataFrame(
            {column: [10.0] * len(dates) for column in fetcher.OHLCV_COLUMNS},
            index=dates,
        )
        frame["source_version"] = "yahoo_auto_adjust_false"
        self.assertTrue(
            fetcher._cache_is_usable(frame, "1y", today="2026-12-21")
        )

    def test_fetch_ohlcv_refreshes_stale_cache_instead_of_returning_it(self):
        stale = sample_frame()
        fresh = sample_frame()
        fresh.index = pd.bdate_range(end=pd.Timestamp.now().normalize(), periods=3)
        with patch.object(fetcher, "_load_cache", return_value={"BBCA": stale}), patch.object(
            fetcher, "_download_batch", return_value={"BBCA": fresh}
        ) as download:
            result = fetcher.fetch_ohlcv(["BBCA"], period="1d", use_cache=True)
        download.assert_called_once_with(["BBCA"], "1d", fetcher.cfg.YFINANCE_INTERVAL)
        self.assertEqual(result["BBCA"].index.max(), fresh.index.max())

    def test_fetch_ohlcv_does_not_fall_back_to_stale_cache_after_refresh_failure(self):
        stale = sample_frame()
        with patch.object(fetcher, "_load_cache", return_value={"BBCA": stale}), patch.object(
            fetcher, "_download_batch", return_value={}
        ):
            result = fetcher.fetch_ohlcv(["BBCA"], period="1d", use_cache=True)
        self.assertEqual(result, {})

    def test_cache_rejects_legacy_adjusted_cache_without_source_version(self):
        dates = pd.bdate_range(end="2026-12-18", periods=260)
        frame = pd.DataFrame(
            {column: [10.0] * len(dates) for column in fetcher.OHLCV_COLUMNS},
            index=dates,
        )
        self.assertFalse(fetcher._cache_is_usable(frame, "1y", today="2026-12-21"))

    def test_legacy_batch_download_uses_auto_adjust_false_and_tags_cache(self):
        dates = pd.bdate_range(end="2026-12-18", periods=6)
        frame = pd.DataFrame(
            {
                "Open": [10.0] * 6,
                "High": [11.0] * 6,
                "Low": [9.0] * 6,
                "Close": [10.5] * 6,
                "Volume": [100] * 6,
            },
            index=dates,
        )
        with patch.object(fetcher.yf, "download", return_value=frame) as download:
            result = fetcher._download_batch(["BBCA"], "6mo", "1d")
        self.assertFalse(download.call_args.kwargs["auto_adjust"])
        self.assertEqual(result["BBCA"]["source_version"].iloc[0], "yahoo_auto_adjust_false")

    def test_yahoo_provenance_keeps_adjustment_unknown_and_volume_shares(self):
        from src.data.market_data_contract import SourceProvenance

        provenance = SourceProvenance.yahoo_daily()
        self.assertEqual(provenance.price_adjustment, "unknown")
        self.assertEqual(provenance.volume_unit, "shares")
        self.assertTrue(provenance.volume_unit_evidence)


if __name__ == "__main__":
    unittest.main()
