"""Explicit provider provenance contract for canonical OHLCV batches.

Unknown source attributes stay unknown; they must not be inferred from schema
comments or normalized silently.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Mapping

import pandas as pd

VolumeUnit = Literal["unknown", "shares", "lots"]
PriceAdjustment = Literal["unknown", "adjusted", "unadjusted"]


@dataclass(frozen=True)
class SourceProvenance:
    source: str
    fetched_at: datetime
    price_adjustment: PriceAdjustment = "unknown"
    volume_unit: VolumeUnit = "unknown"
    volume_unit_evidence: str | None = None
    source_version: str | None = None

    def __post_init__(self) -> None:
        if not self.source or not self.source.strip():
            raise ValueError("source must be a non-empty provider identifier")
        if self.fetched_at.tzinfo is None or self.fetched_at.utcoffset() is None:
            raise ValueError("fetched_at must be timezone-aware")
        if self.price_adjustment not in ("unknown", "adjusted", "unadjusted"):
            raise ValueError("unsupported price_adjustment")
        if self.volume_unit not in ("unknown", "shares", "lots"):
            raise ValueError("unsupported volume_unit")
        if self.volume_unit != "unknown" and not (self.volume_unit_evidence or "").strip():
            raise ValueError("known volume_unit requires explicit evidence")

    @classmethod
    def yahoo_daily(cls, fetched_at: datetime | None = None) -> "SourceProvenance":
        return cls(
            source="yahoo_finance",
            fetched_at=fetched_at or datetime.now(timezone.utc),
            # auto_adjust=False prevents yfinance's automatic OHLC scaling,
            # but Yahoo may still normalize historical splits/rights events.
            # Keep canonical adjustment semantics unknown until reconciled.
            price_adjustment="unknown",
            # Public IDX Stock Summary volumes matched Yahoo history exactly
            # for AADI, AALI and ACES on 2026-11-20 (see validation CSV).
            volume_unit="shares",
            volume_unit_evidence=(
                "IDX public Stock Summary vs Yahoo Finance .JK history; "
                "AADI/AALI/ACES exact volume matches on 2026-11-20; "
                "IDX round lot is 100 shares."
            ),
            source_version="yfinance_auto_adjust_false",
        )

    @classmethod
    def neon_staging_daily(cls, fetched_at: datetime | None = None) -> "SourceProvenance":
        return cls(
            source="neon_staging_daily_ohlcv",
            fetched_at=fetched_at or datetime.now(timezone.utc),
            price_adjustment="unknown",
            volume_unit="unknown",
            source_version="idxscreener_staging_daily_ohlcv_v1",
        )


@dataclass(frozen=True)
class CanonicalOhlcvBatch:
    bars: Mapping[str, pd.DataFrame]
    provenance: SourceProvenance

    def __post_init__(self) -> None:
        if not isinstance(self.bars, Mapping):
            raise TypeError("bars must be a ticker-to-DataFrame mapping")
        normalized_keys = [str(key).upper() for key in self.bars]
        if len(normalized_keys) != len(set(normalized_keys)):
            raise ValueError("ticker keys collide after uppercase normalization")
