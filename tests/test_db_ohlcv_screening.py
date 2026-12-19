from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd

import etl_pipeline


class _Cursor:
    def __init__(self, rows=None, database_name="neondb"):
        self.rows = rows or []
        self.database_name = database_name
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, query, params=None):
        self.query = query
        self.params = params

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return (self.database_name,)


class _Connection:
    def __init__(self, rows=None, database_name="neondb"):
        self.cur = _Cursor(rows, database_name)
        self.closed = False

    def cursor(self):
        return self.cur

    def close(self):
        self.closed = True


def test_load_ohlcv_from_db_reads_only_through_requested_date_and_rebuilds_features():
    ticker = "BBRI"
    end = date(2026, 12, 2)
    rows = []
    for i in range(8):
        day = end - timedelta(days=7 - i)
        close = 3000 + i * 10
        rows.append((ticker, day, close - 5, close + 10, close - 10, close, 100000 + i))

    conn = _Connection(rows)
    result = etl_pipeline.load_ohlcv_from_db(conn, [ticker], end)

    assert list(result) == [ticker]
    frame = result[ticker]
    assert len(frame) == 8
    assert frame.index.max().date() == end
    assert {"return_1d", "change_3d", "change_5d", "vol_avg20", "vol_ratio", "high_5d"} <= set(frame.columns)
    assert "FROM public.daily_ohlcv" in conn.cur.query
    assert "trade_date >= %s" in conn.cur.query
    assert "trade_date <= %s" in conn.cur.query
    assert conn.cur.params == ([ticker], end - timedelta(days=190), end)


def test_load_ohlcv_from_db_empty_tickers_does_not_query():
    class NoQueryConnection:
        def cursor(self):
            raise AssertionError("empty ticker list must not query database")

    assert etl_pipeline.load_ohlcv_from_db(NoQueryConnection(), [], date(2026, 12, 2)) == {}


def test_get_conn_requires_explicit_staging_environment_and_checks_database_name():
    with patch.dict("os.environ", {"DATABASE_URL": "postgresql://prod.invalid/db"}, clear=True):
        try:
            etl_pipeline.get_conn()
        except EnvironmentError as exc:
            assert "STAGING_DATABASE_URL" in str(exc)
        else:
            raise AssertionError("DATABASE_URL must never be used as a fallback")

    conn = _Connection(database_name="neondb")
    with patch.dict(
        "os.environ",
        {
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/neondb",
            "STAGING_DATABASE_NAME": "neondb",
        },
        clear=True,
    ), patch("etl_pipeline.psycopg2.connect", return_value=conn) as connect:
        assert etl_pipeline.get_conn() is conn
        connect.assert_called_once_with("postgresql://staging.invalid/neondb")


def test_get_conn_closes_connection_when_database_name_guard_fails():
    conn = _Connection(database_name="production")
    with patch.dict(
        "os.environ",
        {
            "STAGING_DATABASE_URL": "postgresql://staging.invalid/production",
            "STAGING_DATABASE_NAME": "neondb",
        },
        clear=True,
    ), patch("etl_pipeline.psycopg2.connect", return_value=conn):
        try:
            etl_pipeline.get_conn()
        except RuntimeError as exc:
            assert "berbeda dari STAGING_DATABASE_NAME" in str(exc)
        else:
            raise AssertionError("database-name mismatch must be rejected")
    assert conn.closed



def test_screener_uses_supplied_ohlcv_without_importing_yahoo_fetcher():
    from src.signals import screener

    supplied = {
        "BBRI": pd.DataFrame(
            {"Open": [100, 101, 102, 103, 104], "High": [101, 102, 103, 104, 105],
             "Low": [99, 100, 101, 102, 103], "Close": [100, 101, 102, 103, 104],
             "Volume": [1000, 1100, 1200, 1300, 1400]},
            index=pd.date_range("2026-11-26", periods=5, freq="D"),
        )
    }
    seen = []

    def detector(data):
        seen.append(data)
        return pd.DataFrame()

    with patch.dict(screener.SIGNAL_FUNCS, {
        "Akumulasi": detector,
        "Distribusi": detector,
        "Mark Up": detector,
        "Mark Down": detector,
    }):
        result = screener.run_all(
            tickers=["BBRI"], save_output=False, ohlcv_data=supplied
        )

    assert result.empty
    assert len(seen) == 4
    assert all(data["BBRI"] is supplied["BBRI"] for data in seen)



def test_failed_detector_preserves_existing_screening_rows():
    from src.signals import screener

    class NoWriteConnection:
        def cursor(self):
            raise AssertionError("screening_results must not be modified after detector failure")

    detector_status = {
        "Akumulasi": True,
        "Distribusi": False,
        "Mark Up": True,
        "Mark Down": True,
    }
    with patch.object(
        screener,
        "run_all",
        return_value=(pd.DataFrame(), detector_status),
    ):
        try:
            etl_pipeline.run_screener_and_save(
                NoWriteConnection(),
                ["BBRI", "BBCA"],
                date(2026, 12, 2),
                ohlcv_data={},
            )
        except RuntimeError as exc:
            assert "Distribusi" in str(exc)
            assert "existing screening rows preserved" in str(exc)
        else:
            raise AssertionError("detector failure must abort screening persistence")
