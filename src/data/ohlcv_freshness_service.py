"""Read-only orchestration of the OHLCV freshness monitor.

The default fetch path is explicitly Neon STAGING. Tests and offline callers may
inject a fetcher, but it must return the canonical batch with STAGING provenance.
This layer never writes data or infers an exchange calendar/universe.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from src.data.market_data_contract import CanonicalOhlcvBatch
from src.data.ohlcv_freshness import assess_ohlcv_freshness
from src.data.ohlcv_repository import fetch_ohlcv_batch


STAGING_SOURCE = "neon_staging"
STAGING_PROVENANCE = "neon_staging_daily_ohlcv"


def build_staging_freshness_report(
    expected_trade_date,
    approved_tickers: Iterable[str],
    *,
    fetcher: Callable | None = None,
) -> dict:
    """Fetch one bounded STAGING snapshot and assess an approved ticker list.

    `expected_trade_date` must be supplied from an authoritative BEI calendar.
    `approved_tickers` must be the reviewed ordinary-share allowlist; this
    function deliberately has no LQ45 or implicit-universe default.

    The default fetcher calls the shared repository with source="neon_staging"
    and bounds the read through the expected session date. No Yahoo fallback is
    permitted. An injected fetcher is intended for tests/offline verification
    and must return a CanonicalOhlcvBatch carrying STAGING provenance.
    """
    import pandas as pd

    try:
        expected = pd.Timestamp(expected_trade_date)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("expected_trade_date must be a valid date") from exc
    if pd.isna(expected):
        raise ValueError("expected_trade_date must be a valid date")
    expected = expected.date().isoformat()

    tickers = sorted({
        str(ticker).strip().upper()
        for ticker in (approved_tickers or [])
        if str(ticker).strip()
    })
    if not tickers:
        raise ValueError("approved_tickers must contain at least one approved ticker")

    selected_fetcher = fetcher or fetch_ohlcv_batch
    batch = selected_fetcher(
        tickers,
        source=STAGING_SOURCE,
        start_date=None,
        end_date=expected,
    )
    if not isinstance(batch, CanonicalOhlcvBatch):
        raise TypeError("STAGING fetcher must return CanonicalOhlcvBatch")
    if batch.provenance.source != STAGING_PROVENANCE:
        raise ValueError(
            "Freshness monitor accepts Neon STAGING provenance only; "
            f"received {batch.provenance.source!r}."
        )

    report = assess_ohlcv_freshness(
        batch.bars,
        expected_trade_date=expected,
        expected_tickers=tickers,
    )
    report["source"] = batch.provenance.source
    report["source_version"] = batch.provenance.source_version
    report["fetched_at"] = batch.provenance.fetched_at.isoformat()
    report["read_only"] = True
    return report
