"""Read-only OHLCV adapter for the explicitly selected Neon STAGING database.

This adapter never writes, migrates, or falls back to DATABASE_URL. It returns
raw persisted bars; Policy A eligibility is applied by the shared repository.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Callable, Iterable

import pandas as pd

from src.data.market_data_contract import CanonicalOhlcvBatch, SourceProvenance
from src.data.ohlcv_repository import normalize_bars


def _connect_staging(connection_factory: Callable | None = None):
    target = os.getenv("IDX_ETL_TARGET", "").strip().upper()
    if target != "STAGING":
        raise EnvironmentError(
            "Neon OHLCV reader diblokir: IDX_ETL_TARGET harus STAGING."
        )

    url = os.getenv("STAGING_DATABASE_URL")
    if not url:
        raise EnvironmentError(
            "Neon OHLCV reader diblokir: STAGING_DATABASE_URL tidak ditemukan; "
            "DATABASE_URL tidak digunakan sebagai fallback."
        )

    if connection_factory is None:
        import psycopg2
        connection_factory = psycopg2.connect

    conn = connection_factory(url)
    try:
        # Apply read-only mode before the first statement starts a transaction.
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            row = cur.fetchone()
        database_name = row[0] if row else None
        if database_name != "neondb":
            raise EnvironmentError(
                "Neon OHLCV reader diblokir: database STAGING harus neondb, "
                f"ditemukan {database_name!r}."
            )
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
    """Read persisted OHLCV bars from Neon STAGING with explicit provenance.

    Dates are inclusive. Zero-volume rows are retained. The returned bars are
    normalized but not filtered for indicator or screening eligibility.
    """
    codes = sorted({str(t).strip().upper() for t in (tickers or []) if str(t).strip()})
    if not codes:
        return CanonicalOhlcvBatch(
            bars={},
            provenance=SourceProvenance(
                source="neon_staging_daily_ohlcv",
                fetched_at=fetched_at or datetime.now(timezone.utc),
                price_adjustment="unknown",
                volume_unit="lots",
                volume_unit_evidence=(
                    "STAGING daily_ohlcv.volume schema comment: volume stored in lots "
                    "(1 lot = 100 shares); this describes stored schema, not upstream source."
                ),
                source_version="staging-schema-audit-20261216",
            ),
        )

    conn = _connect_staging(connection_factory)
    try:
        with conn.cursor() as cur:
            query = [
                "SELECT stock_code, trade_date, open_price, high_price,",
                "       low_price, close_price, volume",
                "FROM daily_ohlcv",
                "WHERE stock_code = ANY(%s)",
            ]
            params = [codes]
            if start_date is not None:
                query.append("AND trade_date >= %s")
                params.append(start_date)
            if end_date is not None:
                query.append("AND trade_date <= %s")
                params.append(end_date)
            query.append("ORDER BY stock_code, trade_date")
            cur.execute("\\n".join(query), tuple(params))
            records = cur.fetchall()
    finally:
        conn.close()

    grouped: dict[str, list[tuple]] = {}
    for code, trade_date, open_price, high_price, low_price, close_price, volume in records:
        grouped.setdefault(str(code).upper(), []).append(
            (trade_date, open_price, high_price, low_price, close_price, volume)
        )

    raw = {}
    for code, values in grouped.items():
        frame = pd.DataFrame(
            values,
            columns=["Date", "Open", "High", "Low", "Close", "Volume"],
        ).set_index("Date")
        raw[code] = frame

    bars = normalize_bars(raw)
    provenance = SourceProvenance(
        source="neon_staging_daily_ohlcv",
        fetched_at=fetched_at or datetime.now(timezone.utc),
        price_adjustment="unknown",
        volume_unit="lots",
        volume_unit_evidence=(
            "STAGING daily_ohlcv.volume schema comment: volume stored in lots "
            "(1 lot = 100 shares); this describes stored schema, not upstream source."
        ),
        source_version="staging-schema-audit-20261216",
    )
    return CanonicalOhlcvBatch(bars=bars, provenance=provenance)
