"""Fail-closed assembly of paginated IDX directory responses.

The caller supplies captured response pages. This module performs no HTTP
requests and makes no assumptions about the live IDX endpoint.
"""
from __future__ import annotations

from typing import Any

from src.universe.idx_universe import extract_directory_rows


def assemble_directory_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join a complete, ordered set of DataTables-style response pages."""
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages must be a non-empty list")

    combined: list[dict[str, Any]] = []
    expected_start = 0
    expected_total: int | None = None
    expected_filtered: int | None = None
    seen_codes: set[str] = set()

    for page_number, payload in enumerate(pages, start=1):
        if not isinstance(payload, dict):
            raise ValueError(f"page {page_number} must be an object")
        if "start" not in payload or "recordsTotal" not in payload:
            raise ValueError(f"page {page_number} is missing start or recordsTotal")
        try:
            start = int(payload["start"])
            total = int(payload["recordsTotal"])
            filtered = int(payload.get("recordsFiltered", total))
        except (TypeError, ValueError):
            raise ValueError(f"page {page_number} has invalid pagination metadata") from None

        if start != expected_start:
            raise ValueError(
                f"page {page_number} is not contiguous: expected start "
                f"{expected_start}, received {start}"
            )
        if expected_total is None:
            expected_total = total
            expected_filtered = filtered
        elif total != expected_total or filtered != expected_filtered:
            raise ValueError(f"page {page_number} pagination totals changed during retrieval")

        rows = extract_directory_rows(payload)
        for row in rows:
            code = row.get("KodeEmiten") or row.get("kodeEmiten") or row.get("Kode") or row.get("kode") or row.get("code") or row.get("ticker")
            if code is None or not str(code).strip():
                raise ValueError(f"page {page_number} contains a row without issuer code")
            normalized_code = str(code).strip().upper()
            if normalized_code in seen_codes:
                raise ValueError(f"duplicate issuer code across pages: {normalized_code}")
            seen_codes.add(normalized_code)

        combined.extend(rows)
        expected_start += len(rows)

    if expected_filtered is None or len(combined) != expected_filtered:
        raise ValueError(
            f"incomplete directory retrieval: expected {expected_filtered}, received {len(combined)}"
        )
    if expected_total is not None and expected_filtered > expected_total:
        raise ValueError("recordsFiltered cannot exceed recordsTotal")
    return combined
