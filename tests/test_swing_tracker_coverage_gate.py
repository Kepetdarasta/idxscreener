import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

import etl_swing
from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance


def make_batch(session_count: int, trade_date: date) -> CanonicalOhlcvBatch:
    dates = pd.bdate_range(end=pd.Timestamp(trade_date), periods=session_count)
    frame = pd.DataFrame(
        {
            "Open": [10.0] * session_count,
            "High": [11.0] * session_count,
            "Low": [9.0] * session_count,
            "Close": [10.5] * session_count,
            "Volume": [1000.0] * session_count,
        },
        index=dates,
    )
    return CanonicalOhlcvBatch(
        bars={"AALI": frame},
        provenance=SourceProvenance.neon_staging_daily(),
    )


class SwingTrackerCoverageGateTests(unittest.TestCase):
    def test_short_neon_history_never_replaces_existing_tracker_table(self):
        trade_date = date(2026, 12, 16)
        batch = make_batch(120, trade_date)
        with (
            patch("src.data.ohlcv_repository.fetch_ohlcv_batch", return_value=batch),
            patch("config.SWING_TRACK_MIN_SESSIONS", 400),
            patch.object(etl_swing, "save_swing_trades") as save,
        ):
            result = etl_swing.update_trend_tracker(object(), ["AALI"], trade_date)

        self.assertEqual(result, 0)
        save.assert_not_called()

    def test_missing_exact_date_ticker_never_replaces_tracker_table(self):
        trade_date = date(2026, 12, 16)
        batch = make_batch(420, trade_date)
        conn = object()
        with (
            patch("src.data.ohlcv_repository.fetch_ohlcv_batch", return_value=batch),
            patch("config.SWING_TRACK_MIN_SESSIONS", 400),
            patch("src.swing.trend_tracker.track_all") as track,
            patch.object(etl_swing, "save_swing_trades") as save,
        ):
            result = etl_swing.update_trend_tracker(conn, ["AALI", "BBCA"], trade_date)

        self.assertEqual(result, 0)
        track.assert_not_called()
        save.assert_not_called()

    def test_sufficient_neon_history_allows_tracker_recompute(self):
        trade_date = date(2026, 12, 16)
        batch = make_batch(420, trade_date)
        expected_rows = [{"ticker": "AALI", "status": "open"}]
        conn = object()
        with (
            patch("src.data.ohlcv_repository.fetch_ohlcv_batch", return_value=batch) as fetch,
            patch("config.SWING_TRACK_MIN_SESSIONS", 400),
            patch("src.swing.trend_tracker.track_all", return_value=expected_rows) as track,
            patch.object(etl_swing, "save_swing_trades", return_value=1) as save,
        ):
            result = etl_swing.update_trend_tracker(conn, ["AALI"], trade_date)

        self.assertEqual(result, 1)
        fetch.assert_called_once()
        self.assertEqual(fetch.call_args.kwargs["source"], "neon_staging")
        self.assertEqual(fetch.call_args.kwargs["end_date"], trade_date)
        track.assert_called_once()
        save.assert_called_once_with(conn, expected_rows, trade_date)


if __name__ == "__main__":
    unittest.main()
