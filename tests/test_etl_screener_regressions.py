"""Regression tests for the V3 ETL/screener hand-off.

These tests are pure unit tests: they do not connect to PostgreSQL or Yahoo.
"""
from contextlib import contextmanager

import pandas as pd
import pytest

from src.signals import screener


def _empty_detector(_ohlcv):
    return pd.DataFrame()


def test_run_all_reports_success_when_all_detectors_return_no_signal(monkeypatch):
    monkeypatch.setattr(
        screener, "SIGNAL_FUNCS",
        {name: _empty_detector for name in ("Akumulasi", "Distribusi", "Mark Up", "Mark Down")},
    )
    monkeypatch.setattr(
        screener, "SIGNAL_EMOJI",
        {name: "" for name in ("Akumulasi", "Distribusi", "Mark Up", "Mark Down")},
    )

    result, status = screener.run_all(
        tickers=["BBCA"],
        ohlcv_data={"BBCA": pd.DataFrame({"Close": [1, 2, 3, 4, 5]})},
        save_output=False,
        return_detector_status=True,
    )

    assert result.empty
    assert status == {
        "Akumulasi": True,
        "Distribusi": True,
        "Mark Up": True,
        "Mark Down": True,
    }


def test_run_all_reports_detector_exception(monkeypatch):
    def broken(_ohlcv):
        raise RuntimeError("simulated detector failure")

    monkeypatch.setattr(
        screener, "SIGNAL_FUNCS",
        {
            "Akumulasi": broken,
            "Distribusi": _empty_detector,
            "Mark Up": _empty_detector,
            "Mark Down": _empty_detector,
        },
    )
    monkeypatch.setattr(
        screener, "SIGNAL_EMOJI",
        {name: "" for name in ("Akumulasi", "Distribusi", "Mark Up", "Mark Down")},
    )

    result, status = screener.run_all(
        tickers=["BBCA"],
        ohlcv_data={"BBCA": pd.DataFrame({"Close": [1, 2, 3, 4, 5]})},
        save_output=False,
        return_detector_status=True,
    )

    assert result.empty
    assert status["Akumulasi"] is False
    assert all(status[name] for name in ("Distribusi", "Mark Up", "Mark Down"))


class _Cursor:
    def __init__(self):
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params=None):
        self.statements.append((sql, params))

    def fetchone(self):
        return None


class _Connection:
    def __init__(self):
        self.cur = _Cursor()
        self.commits = 0

    @contextmanager
    def cursor(self):
        yield self.cur

    def commit(self):
        self.commits += 1


def test_empty_successful_screening_deletes_stale_date_rows_without_committing(monkeypatch):
    import src.signals.screener as screener_module
    import etl_pipeline

    monkeypatch.setattr(
        screener_module, "run_all",
        lambda **_kwargs: (
            pd.DataFrame(),
            {
                "Akumulasi": True,
                "Distribusi": True,
                "Mark Up": True,
                "Mark Down": True,
            },
        ),
    )
    conn = _Connection()

    result = etl_pipeline.run_screener_and_save(
        conn,
        ["BBCA", "BBRI"],
        pd.Timestamp("2026-12-01").date(),
        ohlcv_data={},
    )

    assert result.empty
    assert len(conn.cur.statements) == 1
    sql, params = conn.cur.statements[0]
    assert "DELETE FROM screening_results" in sql
    assert params == (pd.Timestamp("2026-12-01").date(), ["BBCA", "BBRI"])
    assert conn.commits == 0


def test_failed_detector_preserves_existing_screening_rows(monkeypatch):
    import src.signals.screener as screener_module
    import etl_pipeline

    monkeypatch.setattr(
        screener_module, "run_all",
        lambda **_kwargs: (
            pd.DataFrame(),
            {
                "Akumulasi": False,
                "Distribusi": True,
                "Mark Up": True,
                "Mark Down": True,
            },
        ),
    )
    conn = _Connection()

    with pytest.raises(RuntimeError, match="ADMD detector failure"):
        etl_pipeline.run_screener_and_save(
            conn,
            ["BBCA"],
            pd.Timestamp("2026-12-01").date(),
            ohlcv_data={},
        )

    assert conn.cur.statements == []
    assert conn.commits == 0



def test_phase_history_takes_transaction_scoped_advisory_lock_per_ticker():
    import etl_pipeline

    conn = _Connection()
    signal = next(iter(etl_pipeline.SIGNAL_TO_PHASE))
    frame = pd.DataFrame([{"ticker": "BBRI", "signal": signal, "strength": 1.0, "close": 4200.0}])

    etl_pipeline.update_phase_history(
        conn, frame, pd.Timestamp("2026-12-02").date()
    )

    lock_calls = [
        (sql, params)
        for sql, params in conn.cur.statements
        if "pg_advisory_xact_lock" in sql
    ]
    assert lock_calls == [
        ("SELECT pg_advisory_xact_lock(hashtext(%s))", ("phase_history:BBRI",))
    ]
    assert any("INSERT INTO phase_history" in sql for sql, _ in conn.cur.statements)
    assert conn.commits == 0


def test_phase_history_uses_same_priority_winner_as_screening_results():
    import etl_pipeline

    conn = _Connection()
    # Mark Down has higher phase priority than Distribusi, even though its
    # detector strength is lower. Both paths must persist the same winner.
    frame = pd.DataFrame([
        {"ticker": "ACES", "signal": "Distribusi", "strength": 9.5, "close": 322.0},
        {"ticker": "ACES", "signal": "Mark Down", "strength": 2.0, "close": 322.0},
    ])

    etl_pipeline.update_phase_history(
        conn, frame, pd.Timestamp("2026-10-02").date()
    )

    inserts = [
        params for sql, params in conn.cur.statements
        if "INSERT INTO phase_history" in sql
    ]
    assert inserts == [("ACES", "markdown", pd.Timestamp("2026-10-02").date(), 322.0)]
