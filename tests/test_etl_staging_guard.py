import os
import unittest
from unittest.mock import patch

import etl_pipeline
import etl_swing
from datetime import date


class FakeCursor:
    def __init__(self, database):
        self.database = database

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, _query):
        pass

    def fetchone(self):
        return (self.database,)


class FakeConnection:
    def __init__(self, database):
        self.database = database
        self.closed = False

    def cursor(self):
        return FakeCursor(self.database)

    def close(self):
        self.closed = True


class EtlStagingGuardTests(unittest.TestCase):
    def test_legacy_ticker_only_master_sync_is_blocked_without_sql(self):
        class NoSqlConnection:
            def cursor(self):
                raise AssertionError("legacy sync must not open a database cursor")

        with self.assertRaisesRegex(RuntimeError, "ordinary-share admission gate"):
            etl_pipeline.sync_stocks(NoSqlConnection(), ["BBCA", "TLKM"])

    def test_refuses_without_explicit_staging_target(self):
        with patch.dict(os.environ, {"IDX_ETL_TARGET": "", "STAGING_DATABASE_URL": "postgres://x"}, clear=False):
            with self.assertRaisesRegex(EnvironmentError, "IDX_ETL_TARGET=STAGING"):
                etl_pipeline.get_conn()

    def test_refuses_without_staging_secret_even_if_database_url_exists(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "",
            "DATABASE_URL": "postgres://production",
        }, clear=False):
            with self.assertRaisesRegex(EnvironmentError, "STAGING_DATABASE_URL"):
                etl_pipeline.get_conn()

    def test_admd_pipeline_fails_before_database_connection_without_readonly_reader_secret(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://staging-writer",
            "STAGING_OHLCV_READONLY_DATABASE_URL": "",
        }, clear=True), patch.object(etl_pipeline, "get_conn") as connect:
            result = etl_pipeline.run_pipeline(
                trade_date=date(2026, 12, 17),
                tickers=["AALI"],
            )
        self.assertFalse(result)
        connect.assert_not_called()

    def test_swing_pipeline_fails_before_database_connection_without_readonly_reader_secret(self):
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgresql://staging-writer",
            "STAGING_OHLCV_READONLY_DATABASE_URL": "",
        }, clear=True), patch.object(etl_swing, "get_conn") as connect:
            result = etl_swing.run_swing_pipeline(
                trade_date=date(2026, 12, 17),
                tickers=["AALI"],
            )
        self.assertFalse(result)
        connect.assert_not_called()

    def test_connects_only_when_database_identity_is_neondb(self):
        connection = FakeConnection("neondb")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgres://staging",
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection) as connect:
            result = etl_pipeline.get_conn()
        self.assertIs(result, connection)
        connect.assert_called_once_with("postgres://staging")

    def test_closes_and_refuses_wrong_database_identity(self):
        connection = FakeConnection("production_db")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": "postgres://wrong-target",
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection):
            with self.assertRaisesRegex(EnvironmentError, "database target harus neondb"):
                etl_pipeline.get_conn()
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
