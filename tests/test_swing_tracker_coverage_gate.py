import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd

import etl_swing
from src.swing import trend_tracker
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

        self.assertIsNone(result)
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

        self.assertIsNone(result)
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

    def test_empty_tracker_result_does_not_clear_existing_table(self):
        trade_date = date(2026, 12, 16)
        batch = make_batch(420, trade_date)
        conn = object()
        with (
            patch("src.data.ohlcv_repository.fetch_ohlcv_batch", return_value=batch),
            patch("config.SWING_TRACK_MIN_SESSIONS", 400),
            patch("src.swing.trend_tracker.track_all", return_value=[]) as track,
            patch.object(etl_swing, "save_swing_trades") as save,
        ):
            with self.assertRaisesRegex(RuntimeError, "menghasilkan 0 baris"):
                etl_swing.update_trend_tracker(conn, ["AALI"], trade_date)

        track.assert_called_once()
        save.assert_not_called()

    def test_track_all_raises_instead_of_skipping_failed_ticker(self):
        frame = pd.DataFrame(
            {"Close": [10.0, 11.0]},
            index=pd.date_range("2026-12-15", periods=2, freq="B"),
        )
        with patch.object(
            trend_tracker,
            "track",
            side_effect=ValueError("bad ticker data"),
        ):
            with self.assertRaisesRegex(RuntimeError, "AALI"):
                trend_tracker.track_all({"AALI": frame})

    def test_tracker_calculation_failure_aborts_full_replacement(self):
        trade_date = date(2026, 12, 16)
        batch = make_batch(420, trade_date)
        conn = object()
        with (
            patch("src.data.ohlcv_repository.fetch_ohlcv_batch", return_value=batch),
            patch("config.SWING_TRACK_MIN_SESSIONS", 400),
            patch(
                "src.swing.trend_tracker.track_all",
                side_effect=RuntimeError("ticker calculation failed"),
            ),
            patch.object(etl_swing, "save_swing_trades") as save,
        ):
            with self.assertRaisesRegex(RuntimeError, "ticker calculation failed"):
                etl_swing.update_trend_tracker(conn, ["AALI"], trade_date)

        save.assert_not_called()

    def test_tracker_gate_skip_records_partial_without_undoing_daily_signals(self):
        trade_date = date(2026, 12, 16)
        conn = MagicMock()
        with (
            patch("src.data.neon_ohlcv_reader.validate_staging_readonly_config"),
            patch.object(etl_swing, "get_conn", return_value=conn),
            patch("src.swing.swing_screener.load_history", return_value={"AALI": object()}),
            patch("src.swing.swing_screener.run_swing", return_value=pd.DataFrame()),
            patch.object(etl_swing, "save_swing_signals", return_value=3) as save_signals,
            patch.object(etl_swing, "update_trend_tracker", return_value=None),
            patch.object(etl_swing, "log_etl_run") as log_run,
        ):
            result = etl_swing.run_swing_pipeline(trade_date, ["AALI"])

        self.assertTrue(result)
        save_signals.assert_called_once()
        self.assertEqual(log_run.call_args.args[3], "partial")
        self.assertIn("tidak diperbarui", log_run.call_args.kwargs["error"])
        conn.close.assert_called_once()

    def test_tracker_exception_records_partial_and_preserves_committed_signals(self):
        trade_date = date(2026, 12, 16)
        conn = MagicMock()
        with (
            patch("src.data.neon_ohlcv_reader.validate_staging_readonly_config"),
            patch.object(etl_swing, "get_conn", return_value=conn),
            patch("src.swing.swing_screener.load_history", return_value={"AALI": object()}),
            patch("src.swing.swing_screener.run_swing", return_value=pd.DataFrame()),
            patch.object(etl_swing, "save_swing_signals", return_value=3) as save_signals,
            patch.object(etl_swing, "update_trend_tracker", side_effect=RuntimeError("tracker fault")),
            patch.object(etl_swing, "log_etl_run") as log_run,
        ):
            result = etl_swing.run_swing_pipeline(trade_date, ["AALI"])

        self.assertTrue(result)
        save_signals.assert_called_once()
        conn.rollback.assert_called_once()
        self.assertEqual(log_run.call_args.args[3], "partial")
        self.assertIn("tracker fault", log_run.call_args.kwargs["error"])
        conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
