import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import etl_pipeline
import etl_swing
from datetime import date


STAGING_URL = (
    "postgresql://hybrid_staging_etl:secret@"
    "ep-odd-voice-aoif6u87-pooler.c-2.ap-southeast-1.aws.neon.tech/"
    "neondb?sslmode=require"
)


class FakeCursor:
    def __init__(self, database, user):
        self.database = database
        self.user = user

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, _query):
        pass

    def fetchone(self):
        return (self.database, self.user)


class FakeConnection:
    def __init__(self, database="neondb", user="hybrid_staging_etl", host=None):
        self.database = database
        self.user = user
        self.info = SimpleNamespace(
            host=host or etl_pipeline.STAGING_WRITER_HOST
        )
        self.closed = False

    def cursor(self):
        return FakeCursor(self.database, self.user)

    def close(self):
        self.closed = True


class EtlStagingGuardTests(unittest.TestCase):
    def test_legacy_ticker_only_master_sync_is_blocked_without_sql(self):
        class NoSqlConnection:
            def cursor(self):
                raise AssertionError("legacy sync must not open a database cursor")

        with self.assertRaisesRegex(RuntimeError, "ordinary-share admission gate"):
            etl_pipeline.sync_stocks(NoSqlConnection(), ["BBCA", "TLKM"])


    def test_unverified_yahoo_ohlcv_writer_is_blocked_before_fetch_or_database_sql(self):
        class NoSqlConnection:
            def cursor(self):
                raise AssertionError("blocked OHLCV writer must not open a database cursor")

        with patch("yfinance.download") as download:
            with self.assertRaisesRegex(RuntimeError, "OHLCV WRITE BLOCKED"):
                etl_pipeline.fetch_and_save_ohlcv(
                    NoSqlConnection(), ["BBCA"], date(2026, 12, 23)
                )
            download.assert_not_called()

    def test_refuses_without_explicit_staging_target(self):
        with patch.dict(os.environ, {"IDX_ETL_TARGET": "", "STAGING_DATABASE_URL": STAGING_URL}, clear=False):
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
            "STAGING_DATABASE_URL": STAGING_URL,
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
            "STAGING_DATABASE_URL": STAGING_URL,
            "STAGING_OHLCV_READONLY_DATABASE_URL": "",
        }, clear=True), patch.object(etl_swing, "get_conn") as connect:
            result = etl_swing.run_swing_pipeline(
                trade_date=date(2026, 12, 17),
                tickers=["AALI"],
            )
        self.assertFalse(result)
        connect.assert_not_called()

    def test_connects_only_when_full_staging_identity_matches(self):
        connection = FakeConnection()
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": STAGING_URL,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection) as connect:
            result = etl_pipeline.get_conn()
        self.assertIs(result, connection)
        connect.assert_called_once_with(STAGING_URL)

    def test_refuses_wrong_url_hostname_before_connecting(self):
        wrong_url = STAGING_URL.replace(
            etl_pipeline.STAGING_WRITER_HOST,
            "ep-wandering-glitter-aowqy2fm-pooler.c-2.ap-southeast-1.aws.neon.tech",
        )
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": wrong_url,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect") as connect:
            with self.assertRaisesRegex(EnvironmentError, "hostname bukan endpoint"):
                etl_pipeline.get_conn()
        connect.assert_not_called()

    def test_refuses_wrong_url_username_before_connecting(self):
        wrong_url = STAGING_URL.replace("hybrid_staging_etl:secret@", "hybrid_preview_ro:secret@")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": wrong_url,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect") as connect:
            with self.assertRaisesRegex(EnvironmentError, "username bukan role writer"):
                etl_pipeline.get_conn()
        connect.assert_not_called()

    def test_refuses_wrong_url_database_before_connecting(self):
        wrong_url = STAGING_URL.replace("/neondb?", "/postgres?")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": wrong_url,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect") as connect:
            with self.assertRaisesRegex(EnvironmentError, "database pada URL harus neondb"):
                etl_pipeline.get_conn()
        connect.assert_not_called()

    def test_closes_and_refuses_wrong_connected_database_identity(self):
        connection = FakeConnection(database="production_db")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": STAGING_URL,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection):
            with self.assertRaisesRegex(EnvironmentError, "database target harus neondb"):
                etl_pipeline.get_conn()
        self.assertTrue(connection.closed)

    def test_closes_and_refuses_wrong_connected_user_identity(self):
        connection = FakeConnection(user="hybrid_preview_ro")
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": STAGING_URL,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection):
            with self.assertRaisesRegex(EnvironmentError, "current_user bukan role writer"):
                etl_pipeline.get_conn()
        self.assertTrue(connection.closed)

    def test_closes_and_refuses_wrong_connected_host_identity(self):
        connection = FakeConnection(
            host="ep-wandering-glitter-aowqy2fm-pooler.c-2.ap-southeast-1.aws.neon.tech"
        )
        with patch.dict(os.environ, {
            "IDX_ETL_TARGET": "STAGING",
            "STAGING_DATABASE_URL": STAGING_URL,
        }, clear=False), patch.object(etl_pipeline.psycopg2, "connect", return_value=connection):
            with self.assertRaisesRegex(EnvironmentError, "host koneksi aktif bukan endpoint"):
                etl_pipeline.get_conn()
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
