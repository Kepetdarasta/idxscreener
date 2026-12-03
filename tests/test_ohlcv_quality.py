import unittest
import sys
from datetime import date
from types import SimpleNamespace

import pandas as pd

from src.data_quality.ohlcv import estimate_traded_value, validate_ohlcv
from etl_pipeline import _save_ohlcv_quality_events
from unittest.mock import patch


class TestOHLCVQuality(unittest.TestCase):
    def test_valid_ohlcv(self):
        self.assertEqual(validate_ohlcv(100, 110, 95, 105, 1000), (True, None))

    def test_reject_invalid_high(self):
        valid, reason = validate_ohlcv(100, 99, 95, 105, 1000)
        self.assertFalse(valid)
        self.assertEqual(reason, "high_below_ohlc")

    def test_reject_negative_volume(self):
        valid, reason = validate_ohlcv(100, 110, 95, 105, -1)
        self.assertFalse(valid)
        self.assertEqual(reason, "invalid_volume")

    def test_non_finite_price_quality_event_has_field_level_context(self):
        import json
        import etl_pipeline

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class Connection:
            def __init__(self):
                self.commits = 0
                self.rollbacks = 0

            def cursor(self):
                return Cursor()

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

        trade_day = date(2026, 12, 2)
        columns = pd.MultiIndex.from_tuples([
            ("PTPP.JK", "Open"), ("PTPP.JK", "High"),
            ("PTPP.JK", "Low"), ("PTPP.JK", "Close"),
            ("PTPP.JK", "Volume"),
        ])
        raw = pd.DataFrame(
            [[float("nan"), float("nan"), float("nan"), float("nan"), float("nan")]],
            index=pd.to_datetime([trade_day]),
            columns=columns,
        )
        conn = Connection()

        with patch.dict(sys.modules, {"yfinance": SimpleNamespace(download=lambda *a, **k: raw)}):
            with patch("etl_pipeline._save_ohlcv_quality_events") as quality_insert:
                saved, rejected, tickers = etl_pipeline.fetch_and_save_ohlcv(
                    conn, ["PTPP"], trade_day
                )

        self.assertEqual((saved, rejected, tickers), (0, 1, []))
        event = quality_insert.call_args.args[1][0]
        self.assertEqual(event[1], "PTPP")
        self.assertEqual(event[5], "non_finite_price")
        details = json.loads(event[6])
        self.assertEqual(details["requested_date"], "2026-12-02")
        self.assertEqual(details["row_date"], "2026-12-02")
        self.assertEqual(
            set(details["values"]),
            {"open", "high", "low", "close", "volume"},
        )
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_market_activity_flags_repeated_flat_zero_volume(self):
        from src.data_quality.ohlcv import classify_market_activity

        history = [
            (161, 161, 161, 161, 0),
            (161, 161, 161, 161, 0),
            (161, 161, 161, 161, 0),
        ]
        self.assertEqual(
            classify_market_activity(history), "POSSIBLE_SUSPENSION"
        )

    def test_market_activity_does_not_flag_flat_zero_volume_with_large_date_gaps(self):
        from src.data_quality.ohlcv import classify_market_activity

        history = [
            (161, 161, 161, 161, 0),
            (161, 161, 161, 161, 0),
            (161, 161, 161, 161, 0),
        ]
        dates = [
            date(2026, 10, 8),
            date(2026, 10, 9),
            date(2026, 11, 23),
        ]
        self.assertEqual(
            classify_market_activity(history, observation_dates=dates),
            "ZERO_VOLUME",
        )

    def test_market_activity_flags_flat_zero_volume_on_recent_dates(self):
        from src.data_quality.ohlcv import classify_market_activity

        history = [(161, 161, 161, 161, 0)] * 3
        dates = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
        self.assertEqual(
            classify_market_activity(history, observation_dates=dates),
            "POSSIBLE_SUSPENSION",
        )

    def test_market_activity_keeps_single_zero_volume_as_warning(self):
        from src.data_quality.ohlcv import classify_market_activity

        self.assertEqual(
            classify_market_activity([(161, 161, 161, 161, 0)]),
            "ZERO_VOLUME",
        )

    def test_market_activity_does_not_flag_changing_zero_volume_prices(self):
        from src.data_quality.ohlcv import classify_market_activity

        history = [
            (161, 162, 160, 161, 0),
            (162, 163, 161, 162, 0),
            (163, 164, 162, 163, 0),
        ]
        self.assertEqual(classify_market_activity(history), "ZERO_VOLUME")

    def test_market_activity_returns_normal_for_positive_volume(self):
        from src.data_quality.ohlcv import classify_market_activity

        history = [
            (161, 162, 160, 161, 0),
            (162, 164, 161, 163, 1200),
        ]
        self.assertEqual(classify_market_activity(history), "NORMAL")

    def test_etl_market_activity_diagnostic_is_read_only_and_flags_flat_zero_volume(self):
        from etl_pipeline import assess_recent_market_activity

        rows = [
            ("PTPP", date(2026, 12, 1), 161, 161, 161, 161, 0),
            ("PTPP", date(2026, 12, 2), 161, 161, 161, 161, 0),
            ("PTPP", date(2026, 12, 3), 161, 161, 161, 161, 0),
            ("BBCA", date(2026, 12, 3), 9000, 9100, 8950, 9050, 1200),
        ]

        class Cursor:
            def __init__(self):
                self.query = None
                self.params = None

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def execute(self, query, params):
                self.query = query
                self.params = params

            def fetchall(self):
                return rows

        class Connection:
            def __init__(self):
                self.cur = Cursor()
                self.commits = 0
                self.rollbacks = 0

            def cursor(self):
                return self.cur

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

        conn = Connection()
        statuses = assess_recent_market_activity(
            conn, ["PTPP", "BBCA"], date(2026, 12, 3)
        )

        self.assertEqual(statuses["PTPP"], "POSSIBLE_SUSPENSION")
        self.assertEqual(statuses["BBCA"], "NORMAL")
        self.assertIn("ROW_NUMBER()", conn.cur.query)
        self.assertEqual(conn.cur.params, (["BBCA", "PTPP"], date(2026, 12, 3)))
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 0)

    def test_etl_market_activity_diagnostic_handles_empty_ticker_list(self):
        from etl_pipeline import assess_recent_market_activity

        class Connection:
            def cursor(self):
                raise AssertionError("No query should run for an empty ticker list")

        self.assertEqual(
            assess_recent_market_activity(Connection(), [], date(2026, 12, 3)),
            {},
        )

    def test_estimated_value_uses_shares(self):
        self.assertEqual(estimate_traded_value(1000, 100), 100000)


    def test_quality_events_are_persisted(self):
        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class Connection:
            def __init__(self):
                self.commits = 0

            def cursor(self):
                return Cursor()

            def commit(self):
                self.commits += 1

        conn = Connection()
        event = ("daily_ohlcv", "BBCA", None, "yahoo_finance",
                 "warning", "no_bar_for_trade_date", "{}")
        with patch("psycopg2.extras.execute_values") as insert:
            _save_ohlcv_quality_events(conn, [event])

        insert.assert_called_once()
        self.assertEqual(insert.call_args.args[2], [event])
        self.assertEqual(conn.commits, 0)  # transaction owner commits after all related writes


    def test_ohlcv_and_quality_events_share_one_transaction(self):
        import etl_pipeline

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class Connection:
            def __init__(self):
                self.commits = 0
                self.rollbacks = 0

            def cursor(self):
                return Cursor()

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

        trade_day = date(2026, 12, 1)
        columns = pd.MultiIndex.from_tuples([
            ("BBCA.JK", "Open"), ("BBCA.JK", "High"),
            ("BBCA.JK", "Low"), ("BBCA.JK", "Close"),
            ("BBCA.JK", "Volume"),
        ])
        raw = pd.DataFrame(
            [[100, 110, 95, 105, 1000]],
            index=pd.to_datetime([trade_day]),
            columns=columns,
        )
        conn = Connection()

        with patch.dict(sys.modules, {"yfinance": SimpleNamespace(download=lambda *a, **k: raw)}):
            with patch("etl_pipeline.execute_values") as ohlcv_insert:
                with patch("psycopg2.extras.execute_values", side_effect=RuntimeError("quality log failed")):
                    with self.assertRaisesRegex(RuntimeError, "quality log failed"):
                        etl_pipeline.fetch_and_save_ohlcv(
                            conn, ["BBCA", "TLKM"], trade_day
                        )

        ohlcv_insert.assert_called_once()
        self.assertEqual(conn.commits, 0)
        self.assertEqual(conn.rollbacks, 1)


    def test_yahoo_ingestion_stores_unavailable_frequency_as_null(self):
        import etl_pipeline

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class Connection:
            def __init__(self):
                self.commits = 0
                self.rollbacks = 0

            def cursor(self):
                return Cursor()

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

        trade_day = date(2026, 12, 1)
        columns = pd.MultiIndex.from_tuples([
            ("BBCA.JK", "Open"), ("BBCA.JK", "High"),
            ("BBCA.JK", "Low"), ("BBCA.JK", "Close"),
            ("BBCA.JK", "Volume"),
        ])
        raw = pd.DataFrame(
            [[100, 110, 95, 105, 1000]],
            index=pd.to_datetime([trade_day]),
            columns=columns,
        )
        conn = Connection()

        with patch.dict(sys.modules, {"yfinance": SimpleNamespace(download=lambda *a, **k: raw)}):
            with patch("etl_pipeline.execute_values") as insert:
                saved, rejected, tickers = etl_pipeline.fetch_and_save_ohlcv(
                    conn, ["BBCA"], trade_day
                )

        self.assertEqual((saved, rejected, tickers), (1, 0, ["BBCA"]))
        self.assertIsNone(insert.call_args.args[2][0][8])
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_reject_invalid_estimate_inputs(self):
        with self.assertRaises(ValueError):
            estimate_traded_value(0, 100)


if __name__ == "__main__":
    unittest.main()
