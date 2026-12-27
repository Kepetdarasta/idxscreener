"""Read-only OHLCV adapter for the explicitly selected Neon STAGING branch.

This adapter never writes, migrates, or falls back to DATABASE_URL /
STAGING_DATABASE_URL. Strategy reads use a dedicated login role and connection.
Raw bars (including zero-volume bars) are returned; Policy A is a separate view.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Callable, Iterable
from urllib.parse import unquote, urlsplit

import pandas as pd

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance
from src.data.ohlcv_repository import normalize_bars

READONLY_ENV = "STAGING_OHLCV_READONLY_DATABASE_URL"
READONLY_ROLE = "hybrid_preview_ro"
READONLY_HOSTS = {
    "ep-little-dawn-ao4gpkez.c-2.ap-southeast-1.aws.neon.tech",
    "ep-little-dawn-ao4gpkez-pooler.c-2.ap-southeast-1.aws.neon.tech",
    "ep-odd-voice-aoif6u87-pooler.c-2.ap-southeast-1.aws.neon.tech",
}


def _validate_readonly_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise EnvironmentError(f"{READONLY_ENV} must use postgres:// or postgresql://")
    hostname = (parsed.hostname or "").lower()
    if hostname not in READONLY_HOSTS:
        raise EnvironmentError(
            "Refusing OHLCV read: host is not an approved Neon STAGING endpoint."
        )
    database = unquote(parsed.path.lstrip("/"))
    if database != "neondb":
        raise EnvironmentError("Refusing OHLCV read: database must be neondb.")
    role = unquote(parsed.username or "")
    if role != READONLY_ROLE:
        raise EnvironmentError(
            f"Refusing OHLCV read: URL must authenticate as {READONLY_ROLE}, got {role or 'no role'}."
        )
    if not parsed.password:
        raise EnvironmentError(f"{READONLY_ENV} is missing a password.")


def validate_staging_readonly_config() -> str:
    """Validate the dedicated read-only STAGING URL without opening a connection."""
    target = os.getenv("IDX_ETL_TARGET", "").strip().upper()
    if target != "STAGING":
        raise EnvironmentError(
            "Neon OHLCV reader blocked: IDX_ETL_TARGET must be STAGING."
        )

    url = os.getenv(READONLY_ENV)
    if not url:
        raise EnvironmentError(
            f"Neon OHLCV reader blocked: {READONLY_ENV} is missing; "
            "DATABASE_URL and STAGING_DATABASE_URL are never fallbacks."
        )
    _validate_readonly_url(url)
    return url


def _connect_staging(connection_factory: Callable | None = None):
    url = validate_staging_readonly_config()

    if connection_factory is None:
        import psycopg2
        connection_factory = psycopg2.connect

    conn = connection_factory(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_database(), current_user, "
                "current_setting('transaction_read_only')"
            )
            row = cur.fetchone()
        database_name, role_name, read_only = row if row else (None, None, None)
        if database_name != "neondb":
            raise EnvironmentError(
                f"Neon OHLCV reader blocked: expected neondb, found {database_name!r}."
            )
        if role_name != READONLY_ROLE:
            raise EnvironmentError(
                f"Neon OHLCV reader blocked: expected role {READONLY_ROLE}, found {role_name!r}."
            )
        if read_only != "on":
            raise EnvironmentError("Neon OHLCV reader blocked: transaction is not read-only.")
        return conn
    except Exception:
        conn.close()
        raise


def fetch_neon_staging_ohlcv(
    tickers: Iterable[str],
    *,
    start_date=None,
    end_date=None,
    connection_factory: Callable | None = None,
    fetched_at: datetime | None = None,
) -> CanonicalOhlcvBatch:
    """Read persisted daily_ohlcv from Neon STAGING. Date bounds are inclusive."""
    codes = sorted({str(t).strip().upper() for t in (tickers or []) if str(t).strip()})
    provenance = SourceProvenance.neon_staging_daily(fetched_at=fetched_at)
    if not codes:
        return CanonicalOhlcvBatch(bars={}, provenance=provenance)

    conn = _connect_staging(connection_factory)
    try:
        with conn.cursor() as cur:
            query = [
                "SELECT stock_code, trade_date, open_price, high_price,",
                "       low_price, close_price, volume",
                "FROM public.daily_ohlcv",
                "WHERE stock_code = ANY(%s)",
            ]
            params: list[object] = [codes]
            if start_date is not None:
                query.append("AND trade_date >= %s")
                params.append(start_date)
            if end_date is not None:
                query.append("AND trade_date <= %s")
                params.append(end_date)
            query.append("ORDER BY stock_code, trade_date")
            cur.execute("\n".join(query), tuple(params))
            records = cur.fetchall()
    finally:
        conn.close()

    grouped: dict[str, list[tuple]] = {}
    for code, trade_date, open_price, high_price, low_price, close_price, volume in records:
        grouped.setdefault(str(code).upper(), []).append(
            (trade_date, open_price, high_price, low_price, close_price, volume)
        )

    raw: dict[str, pd.DataFrame] = {}
    for code, values in grouped.items():
        frame = pd.DataFrame(
            values,
            columns=["Date", "Open", "High", "Low", "Close", "Volume"],
        ).set_index("Date")
        raw[code] = frame

    return CanonicalOhlcvBatch(bars=normalize_bars(raw), provenance=provenance)
