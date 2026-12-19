import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from src.swing.trend_tracker import track_all

from etl_swing import save_swing_trades


class FakeCursor:
    def __init__(self):
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))


class FakeConnection:
    def __init__(self):
        self.cur = FakeCursor()
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1


class TestSwingTradeSnapshot(unittest.TestCase):

    def test_signal_save_rejects_rows_for_unprocessed_tickers(self):
        from etl_swing import save_swing_signals

        conn = FakeConnection()
        frame = pd.DataFrame([{
            "ticker": "BBCA", "signal": "buy", "direction": "long",
            "close": 100.0, "strength": 1.0, "note": "",
            "stop_price": None, "target_price": None,
        }])
        with self.assertRaisesRegex(ValueError, "unprocessed tickers"):
            save_swing_signals(conn, frame, date(2026, 12, 1), ["TLKM"])
        self.assertEqual(conn.cur.executed, [])
        self.assertEqual(conn.commits, 0)

    def test_deletes_only_successfully_processed_tickers(self):
        conn = FakeConnection()
        with patch("etl_swing.execute_values") as insert:
            count = save_swing_trades(conn, [], date(2026, 12, 1), ["BBCA", "TLKM"])

        self.assertEqual(count, 0)
        self.assertEqual(
            conn.cur.executed,
            [("DELETE FROM swing_trades WHERE stock_code = ANY(%s)", (["BBCA", "TLKM"],))],
        )
        insert.assert_not_called()
        self.assertEqual(conn.commits, 1)

    def test_empty_coverage_preserves_entire_snapshot(self):
        conn = FakeConnection()
        with patch("etl_swing.execute_values") as insert:
            count = save_swing_trades(conn, [], date(2026, 12, 1), [])

        self.assertEqual(count, 0)
        self.assertEqual(conn.cur.executed, [])
        insert.assert_not_called()
        self.assertEqual(conn.commits, 0)


    def test_short_history_is_not_marked_as_processed(self):
        import config as cfg

        min_bars = max(cfg.MA_CROSS_SLOW, cfg.MACD_SLOW + cfg.MACD_SIGNAL) + 3
        short = pd.DataFrame({"Close": [100.0] * (min_bars - 1)})
        sufficient = pd.DataFrame({"Close": [100.0] * min_bars})
        with patch("src.swing.trend_tracker.track", return_value={"closed": [], "current": None}) as tracker:
            rows, processed = track_all(
                {"BBCA": short, "TLKM": sufficient}, return_processed=True
            )

        self.assertEqual(rows, [])
        self.assertEqual(processed, ["TLKM"])
        tracker.assert_called_once()

    def test_rejects_rows_for_unprocessed_tickers(self):
        conn = FakeConnection()
        row = {
            "ticker": "BBCA", "status": "open", "entry_date": None,
            "entry_price": None, "exit_date": None, "exit_price": None,
            "last_date": None, "last_price": None, "return_pct": None,
            "days_held": 0, "worst_pct": None, "warning": None,
            "ma_cross_date": None, "macd_cross_date": None,
        }
        with self.assertRaisesRegex(ValueError, "unprocessed tickers"):
            save_swing_trades(conn, [row], date(2026, 12, 1), ["TLKM"])
        self.assertEqual(conn.cur.executed, [])
        self.assertEqual(conn.commits, 0)


if __name__ == "__main__":
    unittest.main()
