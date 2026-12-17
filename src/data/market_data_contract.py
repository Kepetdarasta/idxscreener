"""Explicit provider provenance contract for canonical OHLCV batches.

This module is metadata-only and has no network or database side effects.
Unknown volume units are valid and must never be guessed or silently converted.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Mapping

VolumeUnit = Literal["unknown", "shares", "lots"]
PriceAdjustment = Literal["unknown", "adjusted", "unadjusted"]


@dataclass(frozen=True)
class SourceProvenance:
    """Provenance shared by one fetched provider batch."""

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
        """Current Yahoo adapter policy; volume unit deliberately remains unknown."""
        return cls(
            source="yahoo_finance",
            fetched_at=fetched_at or datetime.now(timezone.utc),
            price_adjustment="adjusted",
            volume_unit="unknown",
            source_version="yfinance",
        )


@dataclass(frozen=True)
class CanonicalOhlcvBatch:
    """Normalized raw bars plus provenance; zero-volume rows remain in bars."""

    bars: Mapping[str, object]
    provenance: SourceProvenance

    def __post_init__(self) -> None:
        if not isinstance(self.bars, Mapping):
            raise TypeError("bars must be a ticker-to-DataFrame mapping")
        normalized_keys = [str(key).upper() for key in self.bars]
        if len(normalized_keys) != len(set(normalized_keys)):
            raise ValueError("ticker keys collide after uppercase normalization")
