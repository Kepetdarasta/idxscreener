"""Build a normalized IDX directory snapshot from captured response pages.

No HTTP requests or database writes are performed here. The caller must supply
captured pages from a verified source.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from src.universe.idx_universe import normalize_directory
from src.universe.pagination import assemble_directory_pages
from src.universe.snapshot import build_directory_snapshot


def build_snapshot_from_directory_pages(
    pages: list[dict[str, Any]],
    *,
    source_url: str,
    retrieved_at: datetime,
) -> dict[str, Any]:
    """Assemble, normalize, and checksum a complete captured directory."""
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    raw_rows = assemble_directory_pages(pages)
    normalized_records = normalize_directory(raw_rows, retrieved_at=retrieved_at)
    return build_directory_snapshot(
        normalized_records,
        source_url=source_url,
        retrieved_at=retrieved_at,
    )
