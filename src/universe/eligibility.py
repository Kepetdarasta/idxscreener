"""Fail-closed admission gate for the IDX ordinary-share universe.

This module consumes reviewed evidence records. It does not fetch evidence,
infer share classes, or access a database.
"""
from __future__ import annotations

from typing import Any


def is_verified_ordinary_share(record: dict[str, Any]) -> bool:
    """Return True only when both class and current listing status are verified."""
    if not isinstance(record, dict):
        return False
    return (
        record.get("instrument_type") == "ORDINARY_SHARE"
        and record.get("instrument_type_status") == "ORDINARY_SHARE_VERIFIED"
        and record.get("listing_status") == "ACTIVE_LISTED"
        and record.get("listing_status_verified") is True
        and record.get("ordinary_share_verified") is True
    )


def build_verified_ordinary_allowlist(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build deterministic allowlist; reject duplicate codes and fail closed."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    seen: set[str] = set()
    eligible: list[str] = []
    excluded: list[dict[str, str]] = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"record {index} must be an object")
        code = str(record.get("stock_code") or "").strip().upper()
        if not code:
            raise ValueError(f"record {index} is missing stock_code")
        if code in seen:
            raise ValueError(f"duplicate stock_code: {code}")
        seen.add(code)
        if is_verified_ordinary_share(record):
            eligible.append(code)
        else:
            excluded.append({
                "stock_code": code,
                "instrument_type_status": str(record.get("instrument_type_status") or "UNKNOWN"),
                "listing_status": str(record.get("listing_status") or "UNKNOWN"),
            })

    eligible.sort()
    excluded.sort(key=lambda item: item["stock_code"])
    return {
        "candidate_count": len(records),
        "verified_ordinary_share_count": len(eligible),
        "excluded_count": len(excluded),
        "eligible_stock_codes": eligible,
        "excluded": excluded,
        "policy": (
            "Only explicitly verified ordinary/common shares with independently "
            "verified ACTIVE_LISTED status are admitted. All unknown, preferred, "
            "non-share, suspended, delisted, stale, or conflicting records are excluded."
        ),
    }
