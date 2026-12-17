import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd

from src.data.neon_ohlcv_reader import fetch_neon_staging_ohlcv
from src.data.ohlcv_repository import get_eligible_bars


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.last_query = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        self.last_query = query
        self.connection.queries.append((query, params))

    def fetchone(self):
        return ("neondb",)

    def fetchall(self):
        return self.connection.records


class FakeConnection:
    def __init__(self, records):
        self.records = records
        self.queries = []
        self.session_options = None
        self.closed = False

    def set_session(self, **kwargs):
        self.session_options = kwargs

    def cursor(self):
        return FakeCursor(self)

    def close(self):
        self.closed = True


class NeonStagingOhlcvReaderTests(unittest.TestCase):
    def test_reads_staging_only_in_read_only_mode_and_preserves_zero_volume(self):
        records = [
            ("AALI", pd.Timestamp("2026-12-16").date(), 100, 110, 95, 105, 12),
            ("AALI", pd.Timestamp("2026-12-17").date(), 105, 112, 101, 108, 0),
        ]
        conn = FakeConnection(records)
        fetched_at = datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)

        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/neondb",
        }, clear=True):
            batch = fetch_neon_staging_ohlcv(
                ["aali", "AALI"],
                start_date="2026-12-01",
                end_date="2026-12-17",
                connection_factory=lambda url: conn,
                fetched_at=fetched_at,
            )

        self.assertEqual(conn.session_options, {"readonly": True, "autocommit": False})
        self.assertTrue(conn.closed)
        self.assertEqual(len(conn.queries), 2)  # database identity + OHLCV SELECT
        self.assertIn("FROM daily_ohlcv", conn.queries[1][0])
        self.assertIn("stock_code = ANY(%s)", conn.queries[1][0])
        self.assertEqual(conn.queries[1][1], (["AALI"], "2026-12-01", "2026-12-01", "2026-12-17", "2026-12-17"))
        self.assertEqual(len(batch.bars["AALI"]), 2)
        self.assertEqual(int(batch.bars["AALI"].iloc[-1]["Volume"]), 0)
        self.assertEqual(batch.provenance.source, "neon_staging_daily_ohlcv")
        self.assertEqual(batch.provenance.price_adjustment, "unknown")
        self.assertEqual(batch.provenance.volume_unit, "lots")
        self.assertEqual(batch.provenance.fetched_at, fetched_at)

    def test_policy_a_is_applied_separately_from_raw_reader(self):
        records = [
            ("AALI", pd.Timestamp("2026-12-16").date(), 100, 110, 95, 105, 12),
            ("AALI", pd.Timestamp("2026-12-17").date(), 105, 112, 101, 108, 0),
        ]
        conn = FakeConnection(records)
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/neondb",
        }, clear=True):
            batch = fetch_neon_staging_ohlcv(["AALI"], connection_factory=lambda url: conn)

        self.assertEqual(len(batch.bars["AALI"]), 2)  # raw history retained
        self.assertNotIn("AALI", get_eligible_bars(batch.bars, "2026-12-17"))

    def test_refuses_non_staging_target(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "PRODUCTION",
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/neondb",
        }, clear=True):
            with self.assertRaisesRegex(EnvironmentError, "harus STAGING"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("connection must not be opened"),
                )

    def test_refuses_missing_staging_url_without_database_url_fallback(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "DATABASE_URL": "postgresql://production.invalid/prod",
        }, clear=True):
            with self.assertRaisesRegex(EnvironmentError, "STAGING_DATABASE_URL"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("connection must not be opened"),
                )

    def test_refuses_unexpected_database_and_closes_connection(self):
        class WrongDatabaseCursor(FakeCursor):
            def fetchone(self):
                return ("production",)

        class WrongDatabaseConnection(FakeConnection):
            def cursor(self):
                return WrongDatabaseCursor(self)

        conn = WrongDatabaseConnection([])
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/neondb",
        }, clear=True):
            with self.assertRaisesRegex(EnvironmentError, "harus neondb"):
                fetch_neon_staging_ohlcv(["AALI"], connection_factory=lambda url: conn)
        self.assertTrue(conn.closed)

    def test_empty_ticker_list_does_not_open_database_connection(self):
        with patch.dict(os.environ, {}, clear=True):
            batch = fetch_neon_staging_ohlcv(
                [],
                connection_factory=lambda url: self.fail("empty request must not connect"),
            )
        self.assertEqual(dict(batch.bars), {})


if __name__ == "__main__":
    unittest.main()
