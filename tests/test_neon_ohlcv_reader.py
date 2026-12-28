import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd

from src.data.neon_ohlcv_reader import fetch_neon_staging_ohlcv
from src.data.ohlcv_repository import get_eligible_bars

READONLY_URL = (
    "postgresql://hybrid_preview_ro:test-password@"
    "ep-little-dawn-ao4gpkez-pooler.c-2.ap-southeast-1.aws.neon.tech/neondb"
)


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
        return ("neondb", "hybrid_preview_ro", "on")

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
    def _env(self, **extra):
        values = {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_OHLCV_READONLY_DATABASE_URL": READONLY_URL,
        }
        values.update(extra)
        return patch.dict(os.environ, values, clear=True)

    def test_reads_readonly_staging_and_preserves_zero_volume(self):
        records = [
            ("AALI", pd.Timestamp("2026-12-16").date(), 100, 110, 95, 105, 12),
            ("AALI", pd.Timestamp("2026-12-17").date(), 105, 112, 101, 108, 0),
        ]
        conn = FakeConnection(records)
        fetched_at = datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc)

        with self._env():
            batch = fetch_neon_staging_ohlcv(
                ["aali", "AALI"],
                start_date="2026-12-01",
                end_date="2026-12-17",
                connection_factory=lambda url: conn,
                fetched_at=fetched_at,
            )

        self.assertEqual(conn.session_options, {"readonly": True, "autocommit": False})
        self.assertTrue(conn.closed)
        self.assertEqual(len(conn.queries), 2)
        query, params = conn.queries[1]
        self.assertIn("FROM public.daily_ohlcv", query)
        self.assertIn("stock_code = ANY(%s)", query)
        self.assertNotIn("\\n", query)
        self.assertEqual(params, (["AALI"], "2026-12-01", "2026-12-17"))
        self.assertEqual(len(batch.bars["AALI"]), 2)
        self.assertEqual(int(batch.bars["AALI"].iloc[-1]["Volume"]), 0)
        self.assertEqual(batch.provenance.source, "neon_staging_daily_ohlcv")
        self.assertEqual(batch.provenance.volume_unit, "unknown")
        self.assertEqual(batch.provenance.fetched_at, fetched_at)

    def test_policy_a_is_applied_separately_from_raw_reader(self):
        records = [
            ("AALI", pd.Timestamp("2026-12-16").date(), 100, 110, 95, 105, 12),
            ("AALI", pd.Timestamp("2026-12-17").date(), 105, 112, 101, 108, 0),
        ]
        conn = FakeConnection(records)
        with self._env():
            batch = fetch_neon_staging_ohlcv(["AALI"], connection_factory=lambda url: conn)

        self.assertEqual(len(batch.bars["AALI"]), 2)
        self.assertNotIn("AALI", get_eligible_bars(batch.bars, "2026-12-17"))

    def test_refuses_non_staging_target(self):
        with self._env(IDX_ETL_TARGET="PRODUCTION"):
            with self.assertRaisesRegex(EnvironmentError, "must be STAGING"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("connection must not open"),
                )

    def test_refuses_missing_readonly_url_without_fallback(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://neondb_owner:secret@host/neondb",
            "DATABASE_URL": "postgresql://neondb_owner:secret@host/neondb",
        }, clear=True):
            with self.assertRaisesRegex(EnvironmentError, "STAGING_OHLCV_READONLY_DATABASE_URL"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("connection must not open"),
                )

    def test_refuses_owner_role_before_connecting(self):
        owner_url = (
            "postgresql://neondb_owner:secret@"
            "ep-little-dawn-ao4gpkez.c-2.ap-southeast-1.aws.neon.tech/neondb"
        )
        with self._env(STAGING_OHLCV_READONLY_DATABASE_URL=owner_url):
            with self.assertRaisesRegex(EnvironmentError, "hybrid_preview_ro"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("owner connection must not open"),
                )

    def test_refuses_non_neon_host(self):
        bad_url = "postgresql://hybrid_preview_ro:secret@localhost/neondb"
        with self._env(STAGING_OHLCV_READONLY_DATABASE_URL=bad_url):
            with self.assertRaisesRegex(EnvironmentError, "approved Neon STAGING endpoint"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("non-Neon connection must not open"),
                )

    def test_refuses_unapproved_neon_host_before_connecting(self):
        bad_url = (
            "postgresql://hybrid_preview_ro:secret@"
            "ep-other-project.c-2.ap-southeast-1.aws.neon.tech/neondb"
        )
        with self._env(STAGING_OHLCV_READONLY_DATABASE_URL=bad_url):
            with self.assertRaisesRegex(EnvironmentError, "approved Neon STAGING endpoint"):
                fetch_neon_staging_ohlcv(
                    ["AALI"],
                    connection_factory=lambda url: self.fail("unapproved Neon host must not connect"),
                )

    def test_refuses_unexpected_database_and_closes_connection(self):
        class WrongDatabaseCursor(FakeCursor):
            def fetchone(self):
                return ("production", "hybrid_preview_ro", "on")

        class WrongDatabaseConnection(FakeConnection):
            def cursor(self):
                return WrongDatabaseCursor(self)

        conn = WrongDatabaseConnection([])
        with self._env():
            with self.assertRaisesRegex(EnvironmentError, "expected neondb"):
                fetch_neon_staging_ohlcv(["AALI"], connection_factory=lambda url: conn)
        self.assertTrue(conn.closed)

    def test_refuses_wrong_database_role_and_closes_connection(self):
        class WrongRoleCursor(FakeCursor):
            def fetchone(self):
                return ("neondb", "neondb_owner", "on")

        class WrongRoleConnection(FakeConnection):
            def cursor(self):
                return WrongRoleCursor(self)

        conn = WrongRoleConnection([])
        with self._env():
            with self.assertRaisesRegex(EnvironmentError, "expected role"):
                fetch_neon_staging_ohlcv(["AALI"], connection_factory=lambda url: conn)
        self.assertTrue(conn.closed)

    def test_empty_ticker_list_does_not_connect(self):
        with patch.dict(os.environ, {}, clear=True):
            batch = fetch_neon_staging_ohlcv(
                [],
                connection_factory=lambda url: self.fail("empty request must not connect"),
            )
        self.assertEqual(dict(batch.bars), {})


if __name__ == "__main__":
    unittest.main()
